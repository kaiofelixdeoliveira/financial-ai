"""Infrastructure implementation: proposal execution history query (Story 4.2)."""
from __future__ import annotations

from typing import Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from financial_ai.application.ports.history_query_repository import (
    AbstractHistoryQueryRepository,
)
from financial_ai.infrastructure.models.credit_analysis_model import CreditAnalysisModel
from financial_ai.infrastructure.models.credit_proposal_model import CreditProposalModel


class SqlAlchemyHistoryQueryRepository(AbstractHistoryQueryRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_history(self, proposal_id: UUID, limit: int) -> Optional[dict]:
        # Verify proposal exists
        proposal_result = await self._session.execute(
            select(CreditProposalModel.correlation_id).where(
                CreditProposalModel.proposal_id == proposal_id
            )
        )
        proposal_row = proposal_result.one_or_none()
        if proposal_row is None:
            return None

        correlation_id = proposal_row[0]

        # Fetch all analyses for this proposal, ordered by created_at ASC
        analyses_result = await self._session.execute(
            select(CreditAnalysisModel)
            .where(CreditAnalysisModel.proposal_id == proposal_id)
            .order_by(CreditAnalysisModel.created_at.asc())
            .limit(limit)
        )
        rows = analyses_result.scalars().all()

        analyses = [
            {
                "analysis_id": row.analysis_id,
                "attempt_number": idx + 1,
                "is_reprocessing": idx > 0,
                "status": row.status,
                "decision_outcome": row.decision_outcome,
                "last_error": row.last_error,
                "correlation_id": correlation_id,
                "created_at": row.created_at,
                "completed_at": row.completed_at,
            }
            for idx, row in enumerate(rows)
        ]

        return {"analyses": analyses, "total": len(analyses)}
