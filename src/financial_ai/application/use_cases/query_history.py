from typing import Optional
from uuid import UUID

from financial_ai.application.ports.history_query_repository import (
    AbstractHistoryQueryRepository,
)


class QueryHistoryUseCase:
    def __init__(self, repository: AbstractHistoryQueryRepository) -> None:
        self._repository = repository

    async def execute(self, proposal_id: UUID, limit: int = 50) -> Optional[dict]:
        return await self._repository.get_history(proposal_id, limit)
