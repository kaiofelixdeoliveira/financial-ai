from typing import Any, Optional
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request

from financial_ai.api.schemas.history_response import ExecutionHistoryResponse
from financial_ai.application.ports.history_query_repository import (
    AbstractHistoryQueryRepository,
)
from financial_ai.application.use_cases.query_history import QueryHistoryUseCase
from financial_ai.infrastructure.repositories.history_query_repository import (
    SqlAlchemyHistoryQueryRepository,
)

router = APIRouter(tags=["history"])


class _SessionAwareHistoryRepo(AbstractHistoryQueryRepository):
    def __init__(self, session_factory: Any) -> None:
        self._session_factory = session_factory

    async def get_history(self, proposal_id: UUID, limit: int) -> Optional[dict]:
        async with self._session_factory() as session:
            return await SqlAlchemyHistoryQueryRepository(session).get_history(proposal_id, limit)


@router.get(
    "/proposals/{proposal_id}/history",
    response_model=ExecutionHistoryResponse,
    status_code=200,
)
async def get_execution_history(
    proposal_id: UUID,
    request: Request,
    limit: int = Query(default=50, ge=1, le=200),
) -> ExecutionHistoryResponse:
    session_factory = request.app.state.session_factory
    use_case = QueryHistoryUseCase(_SessionAwareHistoryRepo(session_factory))
    result = await use_case.execute(proposal_id, limit)
    if result is None:
        raise HTTPException(
            status_code=404,
            detail={
                "error": {
                    "code": "PROPOSAL_NOT_FOUND",
                    "message": f"Proposal {proposal_id} not found",
                    "trace_id": "",
                }
            },
        )
    return result
