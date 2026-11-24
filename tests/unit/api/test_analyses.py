from unittest.mock import AsyncMock, MagicMock
from uuid import UUID, uuid4

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from fastapi import Request
from fastapi.exceptions import HTTPException, RequestValidationError
from fastapi.responses import JSONResponse

from financial_ai.api.routers.analyses import router
from financial_ai.application.query_proposal import ProposalNotFoundError
from financial_ai.application.request_analysis import AnalysisAlreadyRequestedError


def _make_test_app() -> FastAPI:
    test_app = FastAPI()
    test_app.include_router(router)
    test_app.state.session_factory = MagicMock()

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


class TestRequestAnalysisEndpoint:
    async def test_returns_202_on_success(self):
        analysis_id = uuid4()
        app = _make_test_app()

        with MagicMock() as mock_uc_class:
            mock_instance = MagicMock()
            mock_instance.execute = AsyncMock(return_value=analysis_id)
            mock_uc_class.return_value = mock_instance

            import financial_ai.api.routers.analyses as mod
            original = mod.RequestAnalysisUseCase
            mod.RequestAnalysisUseCase = mock_uc_class

            try:
                async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                    resp = await client.post(f"/proposals/{uuid4()}/analyses")
            finally:
                mod.RequestAnalysisUseCase = original

        assert resp.status_code == 202

    async def test_returns_analysis_id_on_success(self):
        analysis_id = uuid4()
        app = _make_test_app()

        import financial_ai.api.routers.analyses as mod
        original = mod.RequestAnalysisUseCase
        mock_uc_class = MagicMock()
        mock_instance = MagicMock()
        mock_instance.execute = AsyncMock(return_value=analysis_id)
        mock_uc_class.return_value = mock_instance
        mod.RequestAnalysisUseCase = mock_uc_class

        try:
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(f"/proposals/{uuid4()}/analyses")
        finally:
            mod.RequestAnalysisUseCase = original

        body = resp.json()
        assert "analysis_id" in body
        assert body["analysis_id"] == str(analysis_id)

    async def test_analysis_id_is_valid_uuid(self):
        analysis_id = uuid4()
        app = _make_test_app()

        import financial_ai.api.routers.analyses as mod
        original = mod.RequestAnalysisUseCase
        mock_uc_class = MagicMock()
        mock_instance = MagicMock()
        mock_instance.execute = AsyncMock(return_value=analysis_id)
        mock_uc_class.return_value = mock_instance
        mod.RequestAnalysisUseCase = mock_uc_class

        try:
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(f"/proposals/{uuid4()}/analyses")
        finally:
            mod.RequestAnalysisUseCase = original

        UUID(resp.json()["analysis_id"])  # raises if not valid UUID

    async def test_returns_404_when_proposal_not_found(self):
        app = _make_test_app()
        proposal_id = uuid4()

        import financial_ai.api.routers.analyses as mod
        original = mod.RequestAnalysisUseCase
        mock_uc_class = MagicMock()
        mock_instance = MagicMock()
        mock_instance.execute = AsyncMock(
            side_effect=ProposalNotFoundError(f"Proposal {proposal_id} not found")
        )
        mock_uc_class.return_value = mock_instance
        mod.RequestAnalysisUseCase = mock_uc_class

        try:
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(f"/proposals/{proposal_id}/analyses")
        finally:
            mod.RequestAnalysisUseCase = original

        assert resp.status_code == 404

    async def test_404_has_error_shape(self):
        app = _make_test_app()
        proposal_id = uuid4()

        import financial_ai.api.routers.analyses as mod
        original = mod.RequestAnalysisUseCase
        mock_uc_class = MagicMock()
        mock_instance = MagicMock()
        mock_instance.execute = AsyncMock(
            side_effect=ProposalNotFoundError("not found")
        )
        mock_uc_class.return_value = mock_instance
        mod.RequestAnalysisUseCase = mock_uc_class

        try:
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(f"/proposals/{proposal_id}/analyses")
        finally:
            mod.RequestAnalysisUseCase = original

        body = resp.json()
        assert "error" in body
        assert body["error"]["code"] == "PROPOSAL_NOT_FOUND"
        assert "message" in body["error"]
        assert "trace_id" in body["error"]

    async def test_returns_409_when_analysis_already_requested(self):
        app = _make_test_app()
        proposal_id = uuid4()

        import financial_ai.api.routers.analyses as mod
        original = mod.RequestAnalysisUseCase
        mock_uc_class = MagicMock()
        mock_instance = MagicMock()
        mock_instance.execute = AsyncMock(
            side_effect=AnalysisAlreadyRequestedError("already requested")
        )
        mock_uc_class.return_value = mock_instance
        mod.RequestAnalysisUseCase = mock_uc_class

        try:
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(f"/proposals/{proposal_id}/analyses")
        finally:
            mod.RequestAnalysisUseCase = original

        assert resp.status_code == 409

    async def test_409_has_error_shape(self):
        app = _make_test_app()
        proposal_id = uuid4()

        import financial_ai.api.routers.analyses as mod
        original = mod.RequestAnalysisUseCase
        mock_uc_class = MagicMock()
        mock_instance = MagicMock()
        mock_instance.execute = AsyncMock(
            side_effect=AnalysisAlreadyRequestedError("already requested")
        )
        mock_uc_class.return_value = mock_instance
        mod.RequestAnalysisUseCase = mock_uc_class

        try:
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(f"/proposals/{proposal_id}/analyses")
        finally:
            mod.RequestAnalysisUseCase = original

        body = resp.json()
        assert "error" in body
        assert body["error"]["code"] == "ANALYSIS_ALREADY_REQUESTED"
        assert "message" in body["error"]
        assert "trace_id" in body["error"]

    async def test_invalid_proposal_id_returns_422(self):
        app = _make_test_app()

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.post("/proposals/not-a-uuid/analyses")

        assert resp.status_code == 422
