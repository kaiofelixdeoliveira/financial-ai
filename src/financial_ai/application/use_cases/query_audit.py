"""Query full audit trail for a credit analysis (Story 4.1)."""
from __future__ import annotations

from typing import Optional
from uuid import UUID

from financial_ai.application.ports.audit_query_repository import (
    AbstractAuditQueryRepository,
)


class QueryAuditUseCase:
    def __init__(self, repository: AbstractAuditQueryRepository) -> None:
        self._repository = repository

    async def execute(
        self,
        proposal_id: UUID,
        analysis_id: UUID,
        limit: int = 50,
        cursor: Optional[str] = None,
        event_type: Optional[str] = None,
    ) -> Optional[dict]:
        return await self._repository.get_audit(
            proposal_id, analysis_id, limit, cursor, event_type
        )
