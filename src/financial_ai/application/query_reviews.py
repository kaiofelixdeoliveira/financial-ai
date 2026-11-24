from typing import Any
from uuid import UUID

from financial_ai.application.query_proposal import ProposalNotFoundError
from financial_ai.domain.entities.human_review import HumanReview


class QueryReviewsUseCase:
    def __init__(
        self,
        proposal_repo: Any,
        review_repo: Any,
        session_factory: Any,
    ) -> None:
        self._proposal_repo = proposal_repo
        self._review_repo = review_repo
        self._session_factory = session_factory

    async def execute(self, proposal_id: UUID) -> list[HumanReview]:
        async with self._session_factory() as session:
            proposal = await self._proposal_repo.get_by_id(session, proposal_id)
            if proposal is None:
                raise ProposalNotFoundError(f"Proposal {proposal_id} not found")
            return await self._review_repo.find_by_proposal_id(session, proposal_id)
