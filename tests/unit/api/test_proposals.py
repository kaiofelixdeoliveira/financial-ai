from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import UUID, uuid4

import pytest
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.requests import Request
from fastapi.responses import JSONResponse
from httpx import ASGITransport, AsyncClient

from financial_ai.api.routers.proposals import router


_VALID_BODY = {
    "net_monthly_income": "5000.00",
    "monthly_subsistence_expenses": "1000.00",
    "current_monthly_debt_commitment": "500.00",
    "requested_amount": "10000.00",
    "monthly_interest_rate": "0.05",
    "num_installments": 12,
    "employment_tenure_months": 24,
}


def _make_test_app() -> FastAPI:
    test_app = FastAPI()
    test_app.include_router(router)
    test_app.state.session_factory = MagicMock()

    @test_app.exception_handler(RequestValidationError)
    async def validation_handler(req: Request, exc: RequestValidationError) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={"error": {"code": "VALIDATION_ERROR", "message": str(exc), "trace_id": ""}},
        )

    return test_app


class TestRegisterProposalEndpoint:
    async def test_valid_request_returns_201(self):
        proposal_id = uuid4()
        app = _make_test_app()

        with patch(
            "financial_ai.api.routers.proposals.RegisterProposalUseCase"
        ) as MockUC:
            mock_instance = MockUC.return_value
            mock_instance.execute = AsyncMock(return_value=(proposal_id, uuid4()))

            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post("/proposals", json=_VALID_BODY)

        assert resp.status_code == 201

    async def test_valid_request_returns_proposal_id(self):
        proposal_id = uuid4()
        app = _make_test_app()

        with patch(
            "financial_ai.api.routers.proposals.RegisterProposalUseCase"
        ) as MockUC:
            mock_instance = MockUC.return_value
            mock_instance.execute = AsyncMock(return_value=(proposal_id, uuid4()))

            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post("/proposals", json=_VALID_BODY)

        body = resp.json()
        assert "proposal_id" in body
        assert body["proposal_id"] == str(proposal_id)

    async def test_proposal_id_is_valid_uuid(self):
        proposal_id = uuid4()
        app = _make_test_app()

        with patch(
            "financial_ai.api.routers.proposals.RegisterProposalUseCase"
        ) as MockUC:
            mock_instance = MockUC.return_value
            mock_instance.execute = AsyncMock(return_value=(proposal_id, uuid4()))

            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post("/proposals", json=_VALID_BODY)

        body = resp.json()
        UUID(body["proposal_id"])  # raises if not valid

    async def test_missing_required_field_returns_422(self):
        app = _make_test_app()
        body = {k: v for k, v in _VALID_BODY.items() if k != "requested_amount"}

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.post("/proposals", json=body)

        assert resp.status_code == 422

    async def test_missing_field_error_has_error_shape(self):
        app = _make_test_app()
        body = {k: v for k, v in _VALID_BODY.items() if k != "net_monthly_income"}

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.post("/proposals", json=body)

        body_resp = resp.json()
        assert "error" in body_resp
        assert "code" in body_resp["error"]
        assert "message" in body_resp["error"]
        assert "trace_id" in body_resp["error"]

    async def test_domain_validation_error_returns_422(self):
        from pydantic import ValidationError as PydanticValidationError

        app = _make_test_app()

        with patch(
            "financial_ai.api.routers.proposals.RegisterProposalUseCase"
        ) as MockUC:
            mock_instance = MockUC.return_value
            # Simulate domain entity rejecting negative income
            from financial_ai.domain.entities.proposal import CreditProposal
            try:
                CreditProposal(
                    net_monthly_income=Decimal("-1"),
                    monthly_subsistence_expenses=Decimal("100"),
                    current_monthly_debt_commitment=Decimal("0"),
                    requested_amount=Decimal("1000"),
                    monthly_interest_rate=Decimal("0.05"),
                    num_installments=12,
                    employment_tenure_months=0,
                )
            except PydanticValidationError as exc:
                domain_exc = exc
            mock_instance.execute = AsyncMock(side_effect=domain_exc)

            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post("/proposals", json=_VALID_BODY)

        assert resp.status_code == 422

    async def test_domain_error_has_error_shape(self):
        from pydantic import ValidationError as PydanticValidationError

        app = _make_test_app()

        with patch(
            "financial_ai.api.routers.proposals.RegisterProposalUseCase"
        ) as MockUC:
            mock_instance = MockUC.return_value
            from financial_ai.domain.entities.proposal import CreditProposal
            try:
                CreditProposal(
                    net_monthly_income=Decimal("-1"),
                    monthly_subsistence_expenses=Decimal("100"),
                    current_monthly_debt_commitment=Decimal("0"),
                    requested_amount=Decimal("1000"),
                    monthly_interest_rate=Decimal("0.05"),
                    num_installments=12,
                    employment_tenure_months=0,
                )
            except PydanticValidationError as exc:
                domain_exc = exc
            mock_instance.execute = AsyncMock(side_effect=domain_exc)

            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post("/proposals", json=_VALID_BODY)

        body = resp.json()
        assert "error" in body
        assert body["error"]["code"] == "VALIDATION_ERROR"
        assert "message" in body["error"]
        assert "trace_id" in body["error"]

    async def test_use_case_receives_body_fields(self):
        proposal_id = uuid4()
        app = _make_test_app()

        with patch(
            "financial_ai.api.routers.proposals.RegisterProposalUseCase"
        ) as MockUC:
            mock_instance = MockUC.return_value
            mock_instance.execute = AsyncMock(return_value=(proposal_id, uuid4()))

            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                await client.post("/proposals", json=_VALID_BODY)

            call_args = mock_instance.execute.call_args
            data = call_args[0][0]

        assert data["num_installments"] == 12
        assert data["employment_tenure_months"] == 24
