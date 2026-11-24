from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from financial_ai.domain.entities.human_review import (
    HumanReview,
    ReviewDecision,
    ReviewerRole,
)
from financial_ai.infrastructure.models.human_review_model import HumanReviewModel


class HumanReviewRepository:
    async def save(self, session: AsyncSession, review: HumanReview) -> HumanReview:
        row = HumanReviewModel(
            review_id=review.review_id,
            proposal_id=review.proposal_id,
            analysis_id=review.analysis_id,
            reviewer_id=review.reviewer_id,
            reviewer_role=review.reviewer_role.value,
            decision=review.decision.value,
            justification=review.justification,
            created_at=review.created_at,
        )
        session.add(row)
        await session.flush()
        return review

    async def find_by_proposal_id(
        self, session: AsyncSession, proposal_id: UUID
    ) -> list[HumanReview]:
        result = await session.execute(
            select(HumanReviewModel)
            .where(HumanReviewModel.proposal_id == proposal_id)
            .order_by(HumanReviewModel.created_at.asc())
        )
        rows = result.scalars().all()
        return [self._to_domain(row) for row in rows]

    @staticmethod
    def _to_domain(row: HumanReviewModel) -> HumanReview:
        return HumanReview(
            review_id=row.review_id,
            proposal_id=row.proposal_id,
            analysis_id=row.analysis_id,
            reviewer_id=row.reviewer_id,
            reviewer_role=ReviewerRole(row.reviewer_role),
            decision=ReviewDecision(row.decision),
            justification=row.justification,
            created_at=row.created_at,
        )
