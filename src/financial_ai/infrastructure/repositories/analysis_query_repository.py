"""Infrastructure implementation: query analysis result with agent_findings join."""
from __future__ import annotations

from typing import Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from financial_ai.application.ports.analysis_query_repository import (
    AbstractAnalysisQueryRepository,
)
from financial_ai.infrastructure.models.credit_analysis_model import CreditAnalysisModel
from financial_ai.infrastructure.persistence.models.agent_finding import (
    AgentFindingModel,
)


class SqlAlchemyAnalysisQueryRepository(AbstractAnalysisQueryRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_proposal_id(self, proposal_id: UUID) -> Optional[dict]:
        result = await self._session.execute(
            select(CreditAnalysisModel).where(CreditAnalysisModel.proposal_id == proposal_id)
        )
        analysis = result.scalar_one_or_none()
        if analysis is None:
            return None

        findings_result = await self._session.execute(
            select(AgentFindingModel).where(AgentFindingModel.analysis_id == analysis.analysis_id)
        )
        findings = findings_result.scalars().all()

        return {
            "analysis_id": analysis.analysis_id,
            "status": analysis.status,
            "recommendation_text": analysis.recommendation_text,
            "completed_at": analysis.completed_at,
            "created_at": analysis.created_at,
            "agent_findings": [
                {
                    "finding_type": f.finding_type,
                    "severity": f.severity,
                    "description": f.description,
                    "source_tool": f.source_tool,
                }
                for f in findings
            ],
        }
