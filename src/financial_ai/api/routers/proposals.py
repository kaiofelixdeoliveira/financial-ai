from typing import Any
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import ValidationError

from financial_ai.api.schemas.proposal import CreateProposalRequest
from financial_ai.application.ports.credit_proposal_repository import (
    AbstractCreditProposalRepository,
)
from financial_ai.application.query_proposal import (
    ProposalNotFoundError,
    QueryProposalUseCase,
)
from financial_ai.application.register_proposal import RegisterProposalUseCase
from financial_ai.domain.entities.proposal import CreditProposal
from financial_ai.infrastructure.repositories.credit_proposal_repository import (
    CreditProposalRepository,
)

router = APIRouter(prefix="/proposals", tags=["proposals"])


class _SessionAwareProposalRepo(AbstractCreditProposalRepository):
    """Bridges the session-based CreditProposalRepository to the port interface."""

    def __init__(self, session_factory: Any, inner: CreditProposalRepository) -> None:
        self._session_factory = session_factory
        self._inner = inner

    async def get_by_id(self, proposal_id: UUID) -> CreditProposal | None:
        async with self._session_factory() as session:
            return await self._inner.get_by_id(session, proposal_id)


@router.post("", status_code=201)
async def register_proposal(body: CreateProposalRequest, request: Request):
    session_factory = request.app.state.session_factory
    use_case = RegisterProposalUseCase(CreditProposalRepository(), session_factory)
    try:
        proposal_id, _correlation_id = await use_case.execute(body.model_dump())
    except ValidationError as exc:
        return JSONResponse(
            status_code=422,
            content={"error": {"code": "VALIDATION_ERROR", "message": str(exc), "trace_id": ""}},
        )
    return JSONResponse(
        status_code=201,
        content={"proposal_id": str(proposal_id)},
    )


@router.get("/{proposal_id}")
async def get_proposal(proposal_id: UUID, request: Request) -> JSONResponse:
    session_factory = request.app.state.session_factory
    repo = _SessionAwareProposalRepo(session_factory, CreditProposalRepository())
    use_case = QueryProposalUseCase(repo)
    try:
        proposal = await use_case.execute(proposal_id)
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
    return JSONResponse(content=_serialize_proposal(proposal))


def _serialize_proposal(proposal: CreditProposal) -> dict:
    return {
        "proposal_id": str(proposal.proposal_id),
        "status": proposal.status.value,
        "net_monthly_income": str(proposal.net_monthly_income),
        "monthly_subsistence_expenses": str(proposal.monthly_subsistence_expenses),
        "current_monthly_debt_commitment": str(proposal.current_monthly_debt_commitment),
        "requested_amount": str(proposal.requested_amount),
        "monthly_interest_rate": str(proposal.monthly_interest_rate),
        "num_installments": proposal.num_installments,
        "employment_tenure_months": proposal.employment_tenure_months,
    }
