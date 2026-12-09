"""Query credit analysis result by proposal_id (Story 3.10)."""
from __future__ import annotations

from typing import Optional
from uuid import UUID

from financial_ai.application.ports.analysis_query_repository import (
    AbstractAnalysisQueryRepository,
)


class QueryAnalysisUseCase:
    def __init__(self, repository: AbstractAnalysisQueryRepository) -> None:
        self._repository = repository

    async def execute(self, proposal_id: UUID) -> Optional[dict]:
        return await self._repository.get_by_proposal_id(proposal_id)
