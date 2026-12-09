"""Analysis result persistence: 5-table atomic transaction (Story 3.9)."""
from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID, uuid4

from sqlalchemy import text, update
from sqlalchemy.ext.asyncio import AsyncSession

from financial_ai.application.credit_analysis_agent import AnalysisRecommendation
from financial_ai.domain.entities.credit_policy import CreditPolicy
from financial_ai.domain.exceptions import ImmutabilityViolationError
from financial_ai.infrastructure.models.credit_proposal_model import CreditProposalModel
from financial_ai.infrastructure.persistence.models.agent_execution import (
    AgentExecutionModel,
)
from financial_ai.infrastructure.persistence.models.agent_finding import (
    AgentFindingModel,
)
from financial_ai.infrastructure.persistence.models.audit_event import AuditEventModel


class AnalysisResultRepository:
    """Persists the full analysis result in one atomic 5-table transaction.

    Transaction order (all-or-nothing):
    1. credit_analysis  — UPDATE status=COMPLETED, write result columns (write-once)
    2. agent_execution  — INSERT execution metadata
    3. agent_finding    — INSERT one finding per analysis
    4. audit_event      — INSERT ANALYSIS_COMPLETED audit record
    5. credit_proposal  — UPDATE status=ANALYSIS_COMPLETED

    Returns True when written, False when the write-once guard rejected the update
    (credit_analysis was not in PROCESSING state).
    """

    async def persist_result(
        self,
        session: AsyncSession,
        analysis_id: UUID,
        proposal_id: UUID,
        recommendation: AnalysisRecommendation,
        policy: CreditPolicy,
        duration_ms: int,
        decision_outcome: str | None = None,
    ) -> bool:
        """Execute the 5-table transaction within the caller's active session.begin()."""
        now = datetime.now(timezone.utc)

        # 1. Write-once UPDATE on credit_analysis (only if status = 'PROCESSING')
        result = await session.execute(
            text(
                """
                UPDATE credit_analysis
                SET status              = :status,
                    updated_at          = :updated_at,
                    recommendation_text = :recommendation_text,
                    completed_at        = :completed_at,
                    decision_outcome    = :decision_outcome
                WHERE analysis_id = :analysis_id
                  AND status = 'PROCESSING'
                RETURNING analysis_id
                """
            ),
            {
                "status": "COMPLETED",
                "updated_at": now,
                "recommendation_text": recommendation.recommendation_text,
                "completed_at": now,
                "decision_outcome": decision_outcome,
                "analysis_id": analysis_id,
            },
        )
        row_id = result.scalar_one_or_none()
        if row_id is None:
            # The analysis was not in PROCESSING state — could be a duplicate or already COMPLETED.
            # Raise ImmutabilityViolationError to surface unexpected write attempts on COMPLETED rows.
            raise ImmutabilityViolationError(
                f"Cannot write result for analysis {analysis_id}: "
                "row is not in PROCESSING state (already COMPLETED or not found)"
            )

        # 2. INSERT agent_execution
        policy_snapshot = policy.model_dump(mode="json")
        session.add(
            AgentExecutionModel(
                execution_id=uuid4(),
                analysis_id=analysis_id,
                model_version=None,
                prompt_version=None,
                input_tokens=None,
                output_tokens=None,
                tools_called_sequence=[],
                duration_ms=duration_ms,
                policy_snapshot=policy_snapshot,
                created_at=now,
            )
        )

        # 3. INSERT agent_finding (one advisory finding per analysis)
        session.add(
            AgentFindingModel(
                finding_id=uuid4(),
                analysis_id=analysis_id,
                finding_type="RECOMMENDATION",
                severity="INFO",
                description=recommendation.recommendation_text,
                source_tool="credit_analysis_agent",
                created_at=now,
            )
        )

        # 4. INSERT audit_event (append-only; no update or delete)
        session.add(
            AuditEventModel(
                event_id=uuid4(),
                analysis_id=analysis_id,
                event_type="ANALYSIS_COMPLETED",
                created_at=now,
            )
        )

        # 5. UPDATE credit_proposal status (RETURNING to detect 0-row update)
        proposal_result = await session.execute(
            update(CreditProposalModel)
            .where(CreditProposalModel.proposal_id == proposal_id)
            .values(status="ANALYSIS_COMPLETED")
            .returning(CreditProposalModel.proposal_id)
        )
        if proposal_result.scalar_one_or_none() is None:
            raise LookupError(f"credit_proposal not found: {proposal_id}")

        return True
