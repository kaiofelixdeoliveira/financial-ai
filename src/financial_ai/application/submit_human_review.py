from typing import Any
from uuid import UUID

from financial_ai.domain.entities.analysis import AnalysisStatus
from financial_ai.domain.entities.human_review import (
    HumanReview,
    ReviewDecision,
    ReviewerRole,
)


class ProposalNotFoundError(Exception):
    pass


class AnalysisNotFoundError(Exception):
    pass


class AnalysisProposalMismatchError(Exception):
    pass


class AnalysisNotCompletedError(Exception):
    pass


class SubmitHumanReviewUseCase:
    def __init__(
        self,
        session_factory: Any,
        proposal_repo: Any,
        analysis_repo: Any,
        review_repo: Any,
    ) -> None:
        self._session_factory = session_factory
        self._proposal_repo = proposal_repo
        self._analysis_repo = analysis_repo
        self._review_repo = review_repo

    async def execute(
        self,
        *,
        proposal_id: UUID,
        analysis_id: UUID,
        reviewer_id: str,
        reviewer_role: ReviewerRole,
        decision: ReviewDecision,
        justification: str,
    ) -> HumanReview:
        async with self._session_factory() as session:
            async with session.begin():
                proposal = await self._proposal_repo.get_by_id(session, proposal_id)
                if proposal is None:
                    raise ProposalNotFoundError(f"Proposal {proposal_id} not found")

                analysis = await self._analysis_repo.get_by_id(session, analysis_id)
                if analysis is None:
                    raise AnalysisNotFoundError(f"Analysis {analysis_id} not found")

                if analysis.proposal_id != proposal_id:
                    raise AnalysisProposalMismatchError(
                        "The analysis does not belong to this proposal"
                    )

                if analysis.status != AnalysisStatus.COMPLETED:
                    raise AnalysisNotCompletedError(
                        f"Analysis is not completed (status: {analysis.status})"
                    )

                review = HumanReview(
                    proposal_id=proposal_id,
                    analysis_id=analysis_id,
                    reviewer_id=reviewer_id,
                    reviewer_role=reviewer_role,
                    decision=decision,
                    justification=justification,
                )
                return await self._review_repo.save(session, review)
