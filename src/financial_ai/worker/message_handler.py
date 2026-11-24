"""SQS message handler with idempotency guard (Story 3.8) and result persistence (Story 3.9)."""
from __future__ import annotations

import asyncio
import json
import logging
import time
from typing import Any, Callable
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from financial_ai.application.credit_analysis_agent import (
    AnalysisRecommendation,
    CreditAnalysisAgent,
)
from financial_ai.domain.entities.analysis import AnalysisStatus
from financial_ai.domain.entities.credit_policy import CreditPolicy
from financial_ai.domain.exceptions import ImmutabilityViolationError
from financial_ai.domain.services.decision_engine import DecisionEngine
from financial_ai.infrastructure.persistence.repositories.analysis_result_repository import (
    AnalysisResultRepository,
)
from financial_ai.infrastructure.repositories.credit_analysis_repository import (
    CreditAnalysisRepository,
)
from financial_ai.infrastructure.repositories.credit_policy_repository import (
    SqlAlchemyCreditPolicyRepository,
)
from financial_ai.infrastructure.repositories.credit_proposal_repository import (
    CreditProposalRepository,
)

logger = logging.getLogger(__name__)

AgentFactory = Callable[[CreditPolicy], CreditAnalysisAgent]


class MessageHandler:
    """Processes credit-analysis SQS messages with an idempotency guard.

    Flow per message:
    1. Parse body → analysis_id, proposal_id
    2. Claim PENDING → PROCESSING (idempotency guard; skip if not claimable)
    3. Load proposal and active credit policy
    4. Run CreditAnalysisAgent under a Semaphore(5) concurrency cap
    5. Persist full result atomically (5-table transaction) or fall back to update_status
    Caller deletes the SQS message after this returns normally.
    """

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        analysis_repo: CreditAnalysisRepository,
        proposal_repo: CreditProposalRepository,
        agent_factory: AgentFactory,
        semaphore: asyncio.Semaphore | None = None,
        result_repo: AnalysisResultRepository | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._analysis_repo = analysis_repo
        self._proposal_repo = proposal_repo
        self._agent_factory = agent_factory
        self._semaphore: asyncio.Semaphore = semaphore or asyncio.Semaphore(5)
        self._result_repo = result_repo

    async def handle(self, message: dict[str, Any]) -> None:
        """Process one SQS message.

        Commits the final analysis status to DB before returning (AD-15).
        Raises on unrecoverable DB errors so the caller does not delete the message.
        """
        try:
            body: dict[str, Any] = json.loads(message["Body"])
            analysis_id = UUID(body["analysisId"])
            proposal_id = UUID(body["proposalId"])
        except (KeyError, ValueError) as exc:
            logger.error(
                "Unparseable message body; discarding: %s",
                exc,
                extra={"message_id": message.get("MessageId")},
            )
            return

        async with self._session_factory() as session:
            async with session.begin():
                claimed = await self._analysis_repo.claim_for_processing(
                    session, analysis_id
                )

        if not claimed:
            logger.info(
                "Analysis not claimable; skipping duplicate SQS message",
                extra={"analysis_id": str(analysis_id)},
            )
            return

        final_status = AnalysisStatus.COMPLETED
        recommendation: AnalysisRecommendation | None = None
        policy: CreditPolicy | None = None
        duration_ms = 0
        decision_outcome: str | None = None
        last_error: str | None = None

        try:
            async with self._session_factory() as session:
                proposal = await self._proposal_repo.get_by_id(session, proposal_id)
                policy_repo = SqlAlchemyCreditPolicyRepository(session)
                policy = await policy_repo.get_active()

            if proposal is None:
                last_error = f"Proposal {proposal_id} not found"
                logger.error(
                    "Proposal not found; marking analysis FAILED",
                    extra={"proposal_id": str(proposal_id), "analysis_id": str(analysis_id)},
                )
                final_status = AnalysisStatus.FAILED
            elif policy is None:
                last_error = "No active credit policy"
                logger.error(
                    "No active credit policy; marking analysis FAILED",
                    extra={"analysis_id": str(analysis_id)},
                )
                final_status = AnalysisStatus.FAILED
            else:
                # Capture deterministic decision outcome for audit persistence (Story 4.2)
                try:
                    preliminary = DecisionEngine().evaluate(
                        principal=proposal.requested_amount,
                        monthly_rate=proposal.monthly_interest_rate,
                        installment_count=proposal.num_installments,
                        monthly_income=proposal.net_monthly_income,
                        policy=policy,
                    )
                    decision_outcome = preliminary.signal.value
                except Exception as de_exc:
                    logger.warning(
                        "DecisionEngine evaluation failed; decision_outcome will be null: %s",
                        de_exc,
                        extra={"analysis_id": str(analysis_id)},
                    )

                agent = self._agent_factory(policy)
                _agent_start = time.monotonic()
                async with self._semaphore:
                    recommendation = await agent.run(proposal)
                duration_ms = int((time.monotonic() - _agent_start) * 1000)
                logger.info(
                    "Agent recommendation complete",
                    extra={
                        "analysis_id": str(analysis_id),
                        "tool_calls_count": recommendation.tool_calls_count,
                        "duration_ms": duration_ms,
                    },
                )

        except Exception as exc:
            last_error = str(exc)
            logger.error(
                "Agent execution failed: %s",
                exc,
                extra={"analysis_id": str(analysis_id)},
                exc_info=True,
            )
            final_status = AnalysisStatus.FAILED

        # Commit result to DB (must happen before SQS delete — AD-15).
        async with self._session_factory() as session:
            async with session.begin():
                if (
                    final_status == AnalysisStatus.COMPLETED
                    and self._result_repo is not None
                ):
                    try:
                        await self._result_repo.persist_result(
                            session,
                            analysis_id,
                            proposal_id,
                            recommendation,  # type: ignore[arg-type]  # always set when COMPLETED
                            policy,  # type: ignore[arg-type]  # always set when COMPLETED
                            duration_ms,
                            decision_outcome=decision_outcome,
                        )
                    except ImmutabilityViolationError:
                        logger.warning(
                            "persist_result rejected write-once guard; analysis not in PROCESSING",
                            extra={"analysis_id": str(analysis_id)},
                        )
                else:
                    await self._analysis_repo.update_status(
                        session, analysis_id, final_status, last_error=last_error
                    )
