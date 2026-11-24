from datetime import datetime, timezone
from typing import Optional
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from financial_ai.domain.entities.analysis import AnalysisStatus, CreditAnalysis
from financial_ai.infrastructure.models.credit_analysis_model import CreditAnalysisModel


class CreditAnalysisRepository:
    async def get_by_id(
        self, session: AsyncSession, analysis_id: UUID
    ) -> CreditAnalysis | None:
        result = await session.execute(
            select(CreditAnalysisModel).where(CreditAnalysisModel.analysis_id == analysis_id)
        )
        row = result.scalar_one_or_none()
        if row is None:
            return None
        return CreditAnalysis(
            analysis_id=row.analysis_id,
            proposal_id=row.proposal_id,
            status=AnalysisStatus(row.status),
            created_at=row.created_at,
            updated_at=row.updated_at,
        )

    async def save(self, session: AsyncSession, analysis: CreditAnalysis) -> CreditAnalysis:
        row = CreditAnalysisModel(
            analysis_id=analysis.analysis_id,
            proposal_id=analysis.proposal_id,
            status=analysis.status.value,
            created_at=analysis.created_at,
            updated_at=analysis.updated_at,
        )
        session.add(row)
        await session.flush()
        return analysis

    async def claim_for_processing(
        self, session: AsyncSession, analysis_id: UUID
    ) -> bool:
        """Atomically transition PENDING → PROCESSING. Returns True if claimed."""
        stmt = (
            update(CreditAnalysisModel)
            .where(
                CreditAnalysisModel.analysis_id == analysis_id,
                CreditAnalysisModel.status == AnalysisStatus.PENDING.value,
            )
            .values(
                status=AnalysisStatus.PROCESSING.value,
                updated_at=datetime.now(timezone.utc),
            )
            .returning(CreditAnalysisModel.analysis_id)
        )
        result = await session.execute(stmt)
        return result.scalar_one_or_none() is not None

    async def update_status(
        self,
        session: AsyncSession,
        analysis_id: UUID,
        status: AnalysisStatus,
        last_error: Optional[str] = None,
    ) -> None:
        """Update the status of an existing analysis row, optionally recording a failure reason."""
        values: dict = {"status": status.value, "updated_at": datetime.now(timezone.utc)}
        if last_error is not None:
            values["last_error"] = last_error
        stmt = (
            update(CreditAnalysisModel)
            .where(CreditAnalysisModel.analysis_id == analysis_id)
            .values(**values)
        )
        await session.execute(stmt)
