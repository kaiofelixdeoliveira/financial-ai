"""Unit tests for POST /proposals/{proposal_id}/reviews."""
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
from fastapi import FastAPI, Request
from fastapi.exceptions import HTTPException, RequestValidationError
from fastapi.responses import JSONResponse
from httpx import ASGITransport, AsyncClient

from financial_ai.api.middleware.auth import ApiKeyMiddleware
from financial_ai.api.routers.reviews import router
from financial_ai.application.submit_human_review import (
    AnalysisNotCompletedError,
    AnalysisNotFoundError,
    AnalysisProposalMismatchError,
    ProposalNotFoundError,
)
from financial_ai.domain.entities.human_review import HumanReview, ReviewDecision, ReviewerRole

_API_KEY = "test-api-key"


def _make_test_app() -> FastAPI:
    test_app = FastAPI()
    test_app.state.api_key = _API_KEY
    test_app.state.session_factory = MagicMock()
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


def _make_review(proposal_id=None, analysis_id=None) -> HumanReview:
    return HumanReview(
        proposal_id=proposal_id or uuid4(),
        analysis_id=analysis_id or uuid4(),
        reviewer_id="analyst-001",
        reviewer_role=ReviewerRole.ANALYST,
        decision=ReviewDecision.APPROVED,
        justification="Debt ratio within policy limits for this application.",
    )


def _valid_body(analysis_id=None) -> dict:
    return {
        "analysis_id": str(analysis_id or uuid4()),
        "reviewer_id": "analyst-001",
        "reviewer_role": "ANALYST",
        "decision": "APPROVED",
        "justification": "Debt ratio within policy limits for this application.",
    }


async def test_submit_review_returns_201_on_success():
    proposal_id = uuid4()
    analysis_id = uuid4()
    review = _make_review(proposal_id=proposal_id, analysis_id=analysis_id)
    mock_use_case = AsyncMock()
    mock_use_case.execute.return_value = review

    app = _make_test_app()
    with patch("financial_ai.api.routers.reviews.SubmitHumanReviewUseCase", return_value=mock_use_case):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.post(
                f"/proposals/{proposal_id}/reviews",
                json=_valid_body(analysis_id),
                headers={"X-API-Key": _API_KEY},
            )

    assert resp.status_code == 201
    body = resp.json()
    assert body["review_id"] == str(review.review_id)
    assert body["proposal_id"] == str(proposal_id)
    assert body["analysis_id"] == str(analysis_id)
    assert body["reviewer_role"] == "ANALYST"
    assert body["decision"] == "APPROVED"
    assert "created_at" in body
    assert "reviewer_id" not in body


async def test_submit_review_returns_404_when_proposal_not_found():
    proposal_id = uuid4()
    mock_use_case = AsyncMock()
    mock_use_case.execute.side_effect = ProposalNotFoundError(str(proposal_id))

    app = _make_test_app()
    with patch("financial_ai.api.routers.reviews.SubmitHumanReviewUseCase", return_value=mock_use_case):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.post(
                f"/proposals/{proposal_id}/reviews",
                json=_valid_body(),
                headers={"X-API-Key": _API_KEY},
            )

    assert resp.status_code == 404
    body = resp.json()
    assert body["error"]["code"] == "PROPOSAL_NOT_FOUND"
    assert "trace_id" in body["error"]


async def test_submit_review_returns_404_when_analysis_not_found():
    proposal_id = uuid4()
    mock_use_case = AsyncMock()
    mock_use_case.execute.side_effect = AnalysisNotFoundError("not found")

    app = _make_test_app()
    with patch("financial_ai.api.routers.reviews.SubmitHumanReviewUseCase", return_value=mock_use_case):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.post(
                f"/proposals/{proposal_id}/reviews",
                json=_valid_body(),
                headers={"X-API-Key": _API_KEY},
            )

    assert resp.status_code == 404
    body = resp.json()
    assert body["error"]["code"] == "PROPOSAL_NOT_FOUND"


async def test_submit_review_returns_409_when_analysis_not_completed():
    proposal_id = uuid4()
    mock_use_case = AsyncMock()
    mock_use_case.execute.side_effect = AnalysisNotCompletedError("Analysis is not completed (status: PENDING)")

    app = _make_test_app()
    with patch("financial_ai.api.routers.reviews.SubmitHumanReviewUseCase", return_value=mock_use_case):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.post(
                f"/proposals/{proposal_id}/reviews",
                json=_valid_body(),
                headers={"X-API-Key": _API_KEY},
            )

    assert resp.status_code == 409
    body = resp.json()
    assert body["error"]["code"] == "ANALYSIS_NOT_COMPLETED"
    assert "trace_id" in body["error"]


async def test_submit_review_returns_422_when_analysis_proposal_mismatch():
    proposal_id = uuid4()
    mock_use_case = AsyncMock()
    mock_use_case.execute.side_effect = AnalysisProposalMismatchError("does not belong")

    app = _make_test_app()
    with patch("financial_ai.api.routers.reviews.SubmitHumanReviewUseCase", return_value=mock_use_case):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.post(
                f"/proposals/{proposal_id}/reviews",
                json=_valid_body(),
                headers={"X-API-Key": _API_KEY},
            )

    assert resp.status_code == 422
    body = resp.json()
    assert body["error"]["code"] == "ANALYSIS_PROPOSAL_MISMATCH"


async def test_submit_review_returns_422_when_missing_required_fields():
    proposal_id = uuid4()
    app = _make_test_app()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post(
            f"/proposals/{proposal_id}/reviews",
            json={"reviewer_id": "analyst-001"},
            headers={"X-API-Key": _API_KEY},
        )

    assert resp.status_code == 422
    body = resp.json()
    assert body["error"]["code"] == "VALIDATION_ERROR"


async def test_submit_review_returns_422_for_invalid_reviewer_role():
    proposal_id = uuid4()
    app = _make_test_app()
    body_data = _valid_body()
    body_data["reviewer_role"] = "INVALID_ROLE"
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post(
            f"/proposals/{proposal_id}/reviews",
            json=body_data,
            headers={"X-API-Key": _API_KEY},
        )

    assert resp.status_code == 422
    body = resp.json()
    assert body["error"]["code"] == "VALIDATION_ERROR"


async def test_submit_review_returns_422_for_invalid_decision():
    proposal_id = uuid4()
    app = _make_test_app()
    body_data = _valid_body()
    body_data["decision"] = "APPROVE"  # wrong — should be APPROVED
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post(
            f"/proposals/{proposal_id}/reviews",
            json=body_data,
            headers={"X-API-Key": _API_KEY},
        )

    assert resp.status_code == 422
    body = resp.json()
    assert body["error"]["code"] == "VALIDATION_ERROR"


async def test_submit_review_returns_401_without_api_key():
    app = _make_test_app()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post(
            f"/proposals/{uuid4()}/reviews",
            json=_valid_body(),
        )

    assert resp.status_code == 401
    body = resp.json()
    assert body["error"]["code"] == "UNAUTHORIZED"


async def test_submit_review_returns_422_for_invalid_uuid_path():
    app = _make_test_app()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post(
            "/proposals/not-a-uuid/reviews",
            json=_valid_body(),
            headers={"X-API-Key": _API_KEY},
        )

    assert resp.status_code == 422
    body = resp.json()
    assert body["error"]["code"] == "VALIDATION_ERROR"


async def test_submit_review_response_does_not_include_reviewer_id():
    """Security: reviewer_id must not appear in the 201 response."""
    proposal_id = uuid4()
    analysis_id = uuid4()
    review = _make_review(proposal_id=proposal_id, analysis_id=analysis_id)
    mock_use_case = AsyncMock()
    mock_use_case.execute.return_value = review

    app = _make_test_app()
    with patch("financial_ai.api.routers.reviews.SubmitHumanReviewUseCase", return_value=mock_use_case):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.post(
                f"/proposals/{proposal_id}/reviews",
                json=_valid_body(analysis_id),
                headers={"X-API-Key": _API_KEY},
            )

    assert resp.status_code == 201
    assert "reviewer_id" not in resp.json()
