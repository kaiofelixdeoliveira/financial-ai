from typing import Any, Optional
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse

from financial_ai.api.schemas.analysis_response import AnalysisResponse
from financial_ai.application.ports.analysis_query_repository import (
    AbstractAnalysisQueryRepository,
)
from financial_ai.application.query_proposal import ProposalNotFoundError
from financial_ai.application.request_analysis import (
    AnalysisAlreadyRequestedError,
    RequestAnalysisUseCase,
)
from financial_ai.application.use_cases.query_analysis import QueryAnalysisUseCase
from financial_ai.infrastructure.persistence.repositories.outbox_repository import (
    SqlAlchemyOutboxRepository,
)
from financial_ai.infrastructure.repositories.analysis_query_repository import (
    SqlAlchemyAnalysisQueryRepository,
)
from financial_ai.infrastructure.repositories.credit_analysis_repository import (
    CreditAnalysisRepository,
)
from financial_ai.infrastructure.repositories.credit_proposal_repository import (
    CreditProposalRepository,
)

router = APIRouter(tags=["analyses"])


class _SessionAwareAnalysisRepo(AbstractAnalysisQueryRepository):
    def __init__(self, session_factory: Any) -> None:
        self._session_factory = session_factory

    async def get_by_proposal_id(self, proposal_id: UUID) -> Optional[dict]:
        async with self._session_factory() as session:
            return await SqlAlchemyAnalysisQueryRepository(session).get_by_proposal_id(proposal_id)


@router.post("/proposals/{proposal_id}/analyses", status_code=202)
async def request_analysis(proposal_id: UUID, request: Request) -> JSONResponse:
    session_factory = request.app.state.session_factory
    use_case = RequestAnalysisUseCase(
        CreditProposalRepository(),
        CreditAnalysisRepository(),
        SqlAlchemyOutboxRepository,
        session_factory,
    )
    try:
        analysis_id = await use_case.execute(proposal_id)
    except ProposalNotFoundError:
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
    except AnalysisAlreadyRequestedError:
        raise HTTPException(
            status_code=409,
            detail={
                "error": {
                    "code": "ANALYSIS_ALREADY_REQUESTED",
                    "message": f"Analysis already requested for proposal {proposal_id}",
                    "trace_id": "",
                }
            },
        )
    return JSONResponse(
        status_code=202,
        content={"analysis_id": str(analysis_id)},
    )


@router.get("/proposals/{proposal_id}/analyses", response_model=AnalysisResponse, status_code=200)
async def get_analysis(proposal_id: UUID, request: Request) -> AnalysisResponse:
    session_factory = request.app.state.session_factory
    use_case = QueryAnalysisUseCase(_SessionAwareAnalysisRepo(session_factory))
    result = await use_case.execute(proposal_id)
    if result is None:
        raise HTTPException(
            status_code=404,
            detail={
                "error": {
                    "code": "ANALYSIS_NOT_FOUND",
                    "message": f"No analysis found for proposal {proposal_id}",
                    "trace_id": "",
                }
            },
        )
    return result
