"""Unit tests for GET /proposals/{proposal_id}."""
from decimal import Decimal
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
from fastapi import FastAPI, Request
from fastapi.exceptions import HTTPException, RequestValidationError
from fastapi.responses import JSONResponse
from httpx import ASGITransport, AsyncClient

from financial_ai.api.middleware.auth import ApiKeyMiddleware
from financial_ai.api.routers.proposals import router
from financial_ai.application.query_proposal import ProposalNotFoundError
from financial_ai.domain.entities.proposal import CreditProposal, ProposalStatus

_API_KEY = "test-api-key"


def _make_test_app() -> FastAPI:
    test_app = FastAPI()
    test_app.state.api_key = _API_KEY
    test_app.state.session_factory = AsyncMock()
    test_app.add_middleware(ApiKeyMiddleware)
    test_app.include_router(router)

    @test_app.exception_handler(HTTPException)
    async def http_exc_handler(request: Request, exc: HTTPException) -> JSONResponse:
        detail = exc.detail
        if isinstance(detail, dict) and "error" in detail:
            content = detail
        else:
            content = {"error": {"code": "HTTP_ERROR", "message": str(detail), "trace_id": ""}}
        return JSONResponse(status_code=exc.status_code, content=content)

    @test_app.exception_handler(RequestValidationError)
    async def validation_exc_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={"error": {"code": "VALIDATION_ERROR", "message": str(exc), "trace_id": ""}},
        )

    return test_app


def _make_proposal(**kwargs) -> CreditProposal:
    defaults = dict(
        net_monthly_income=Decimal("5000.0000"),
        monthly_subsistence_expenses=Decimal("1000.0000"),
        current_monthly_debt_commitment=Decimal("500.0000"),
        requested_amount=Decimal("10000.0000"),
        monthly_interest_rate=Decimal("0.0150"),
        num_installments=12,
        employment_tenure_months=24,
    )
    defaults.update(kwargs)
    return CreditProposal(**defaults)


async def test_get_proposal_returns_200_with_proposal():
    proposal = _make_proposal()
    mock_use_case = AsyncMock()
    mock_use_case.execute.return_value = proposal

    app = _make_test_app()
    with patch("financial_ai.api.routers.proposals.QueryProposalUseCase", return_value=mock_use_case):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.get(
                f"/proposals/{proposal.proposal_id}",
                headers={"X-API-Key": _API_KEY},
            )

    assert resp.status_code == 200
    data = resp.json()
    assert data["proposal_id"] == str(proposal.proposal_id)
    assert data["status"] == ProposalStatus.PENDING.value
    assert data["num_installments"] == 12
    assert data["net_monthly_income"] == "5000.0000"
    assert data["monthly_interest_rate"] == "0.0150"


async def test_get_proposal_returns_404_when_not_found():
    proposal_id = uuid4()
    mock_use_case = AsyncMock()
    mock_use_case.execute.side_effect = ProposalNotFoundError(str(proposal_id))

    app = _make_test_app()
    with patch("financial_ai.api.routers.proposals.QueryProposalUseCase", return_value=mock_use_case):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.get(
                f"/proposals/{proposal_id}",
                headers={"X-API-Key": _API_KEY},
            )

    assert resp.status_code == 404
    body = resp.json()
    assert body["error"]["code"] == "PROPOSAL_NOT_FOUND"
    assert "trace_id" in body["error"]


async def test_get_proposal_returns_401_without_api_key():
    app = _make_test_app()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.get(f"/proposals/{uuid4()}")

    assert resp.status_code == 401
    body = resp.json()
    assert body["error"]["code"] == "UNAUTHORIZED"


async def test_get_proposal_returns_401_with_wrong_api_key():
    app = _make_test_app()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.get(
            f"/proposals/{uuid4()}",
            headers={"X-API-Key": "wrong-key"},
        )

    assert resp.status_code == 401
    body = resp.json()
    assert body["error"]["code"] == "UNAUTHORIZED"


async def test_get_proposal_returns_422_for_invalid_uuid():
    app = _make_test_app()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.get(
            "/proposals/not-a-uuid",
            headers={"X-API-Key": _API_KEY},
        )

    assert resp.status_code == 422
    body = resp.json()
    assert body["error"]["code"] == "VALIDATION_ERROR"
