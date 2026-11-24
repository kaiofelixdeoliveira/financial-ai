from typing import Any
from uuid import UUID

from financial_ai.application.query_proposal import ProposalNotFoundError
from financial_ai.domain.entities.analysis import CreditAnalysis, OutboxEvent


class AnalysisAlreadyRequestedError(Exception):
    pass


class RequestAnalysisUseCase:
    def __init__(
        self,
        proposal_repo: Any,
        analysis_repo: Any,
        outbox_repo_factory: Any,
        session_factory: Any,
    ) -> None:
        self._proposal_repo = proposal_repo
        self._analysis_repo = analysis_repo
        self._outbox_repo_factory = outbox_repo_factory
        self._session_factory = session_factory

    async def execute(self, proposal_id: UUID) -> UUID:
        async with self._session_factory() as session:
            async with session.begin():
                proposal = await self._proposal_repo.get_by_id(session, proposal_id)
                if proposal is None:
                    raise ProposalNotFoundError(
                        f"Proposal {proposal_id} not found"
                    )

                correlation_id = await self._proposal_repo.claim_for_analysis(
                    session, proposal_id
                )
                if correlation_id is None:
                    raise AnalysisAlreadyRequestedError(
                        f"Analysis already requested for proposal {proposal_id}"
                    )

                analysis = CreditAnalysis(proposal_id=proposal_id)
                await self._analysis_repo.save(session, analysis)

                event = OutboxEvent(
                    analysis_id=analysis.analysis_id,
                    proposal_id=proposal_id,
                    correlation_id=correlation_id,
                )
                outbox_repo = self._outbox_repo_factory(session)
                await outbox_repo.save(event)

                return analysis.analysis_id
