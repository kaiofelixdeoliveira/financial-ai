from typing import Any, Optional
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request

from financial_ai.api.schemas.audit_response import AuditResponse
from financial_ai.application.ports.audit_query_repository import (
    AbstractAuditQueryRepository,
)
from financial_ai.application.use_cases.query_audit import QueryAuditUseCase
from financial_ai.infrastructure.repositories.audit_query_repository import (
    SqlAlchemyAuditQueryRepository,
)

router = APIRouter(tags=["audit"])


class _SessionAwareAuditRepo(AbstractAuditQueryRepository):
    def __init__(self, session_factory: Any) -> None:
        self._session_factory = session_factory

    async def get_audit(
        self,
        proposal_id: UUID,
        analysis_id: UUID,
        limit: int,
        cursor: Optional[str],
        event_type: Optional[str],
    ) -> Optional[dict]:
        async with self._session_factory() as session:
            return await SqlAlchemyAuditQueryRepository(session).get_audit(
                proposal_id, analysis_id, limit, cursor, event_type
            )


@router.get(
    "/proposals/{proposal_id}/analyses/{analysis_id}/audit",
    response_model=AuditResponse,
    status_code=200,
)
async def get_audit_trail(
    proposal_id: UUID,
    analysis_id: UUID,
    request: Request,
    limit: int = Query(default=50, ge=1, le=200),
    cursor: Optional[str] = Query(default=None),
    event_type: Optional[str] = Query(default=None),
) -> AuditResponse:
    session_factory = request.app.state.session_factory
    use_case = QueryAuditUseCase(_SessionAwareAuditRepo(session_factory))
    result = await use_case.execute(proposal_id, analysis_id, limit, cursor, event_type)
    if result is None:
        raise HTTPException(
            status_code=404,
            detail={
                "error": {
                    "code": "ANALYSIS_NOT_FOUND",
                    "message": f"No analysis {analysis_id} found for proposal {proposal_id}",
                    "trace_id": "",
                }
            },
        )
    return result
