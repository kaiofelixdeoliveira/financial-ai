"""Unit tests for GET /proposals/{proposal_id}/reviews."""
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
from fastapi import FastAPI, Request
from fastapi.exceptions import HTTPException, RequestValidationError
from fastapi.responses import JSONResponse
from httpx import ASGITransport, AsyncClient

from financial_ai.api.middleware.auth import ApiKeyMiddleware
from financial_ai.api.routers.reviews import router
from financial_ai.application.query_proposal import ProposalNotFoundError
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


def _make_review(**kwargs) -> HumanReview:
    defaults = dict(
        proposal_id=uuid4(),
        analysis_id=uuid4(),
        reviewer_id="analyst-001",
        reviewer_role=ReviewerRole.ANALYST,
        decision=ReviewDecision.APPROVED,
        justification="Debt ratio within policy limits for this application.",
    )
    defaults.update(kwargs)
    return HumanReview(**defaults)


async def test_list_reviews_returns_200_with_empty_list():
    proposal_id = uuid4()
    mock_use_case = AsyncMock()
    mock_use_case.execute.return_value = []

    app = _make_test_app()
    with patch("financial_ai.api.routers.reviews.QueryReviewsUseCase", return_value=mock_use_case):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.get(
                f"/proposals/{proposal_id}/reviews",
                headers={"X-API-Key": _API_KEY},
            )

    assert resp.status_code == 200
    body = resp.json()
    assert body["reviews"] == []


async def test_list_reviews_returns_200_with_reviews():
    proposal_id = uuid4()
    review = _make_review(proposal_id=proposal_id)
    mock_use_case = AsyncMock()
    mock_use_case.execute.return_value = [review]

    app = _make_test_app()
    with patch("financial_ai.api.routers.reviews.QueryReviewsUseCase", return_value=mock_use_case):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.get(
                f"/proposals/{proposal_id}/reviews",
                headers={"X-API-Key": _API_KEY},
            )

    assert resp.status_code == 200
    body = resp.json()
    assert len(body["reviews"]) == 1
    r = body["reviews"][0]
    assert r["review_id"] == str(review.review_id)
    assert r["proposal_id"] == str(proposal_id)
    assert r["analysis_id"] == str(review.analysis_id)
    assert r["reviewer_id"] == "analyst-001"
    assert r["reviewer_role"] == "ANALYST"
    assert r["decision"] == "APPROVED"
    assert "justification" in r
    assert "created_at" in r


async def test_list_reviews_returns_404_when_proposal_not_found():
    proposal_id = uuid4()
    mock_use_case = AsyncMock()
    mock_use_case.execute.side_effect = ProposalNotFoundError(str(proposal_id))

    app = _make_test_app()
    with patch("financial_ai.api.routers.reviews.QueryReviewsUseCase", return_value=mock_use_case):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.get(
                f"/proposals/{proposal_id}/reviews",
                headers={"X-API-Key": _API_KEY},
            )

    assert resp.status_code == 404
    body = resp.json()
    assert body["error"]["code"] == "PROPOSAL_NOT_FOUND"
    assert "trace_id" in body["error"]


async def test_list_reviews_returns_401_without_api_key():
    app = _make_test_app()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.get(f"/proposals/{uuid4()}/reviews")

    assert resp.status_code == 401
    body = resp.json()
    assert body["error"]["code"] == "UNAUTHORIZED"


async def test_list_reviews_returns_401_with_wrong_api_key():
    app = _make_test_app()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.get(
            f"/proposals/{uuid4()}/reviews",
            headers={"X-API-Key": "wrong-key"},
        )

    assert resp.status_code == 401
    body = resp.json()
    assert body["error"]["code"] == "UNAUTHORIZED"


async def test_list_reviews_returns_422_for_invalid_uuid():
    app = _make_test_app()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.get(
            "/proposals/not-a-uuid/reviews",
            headers={"X-API-Key": _API_KEY},
        )

    assert resp.status_code == 422
    body = resp.json()
    assert body["error"]["code"] == "VALIDATION_ERROR"


async def test_list_reviews_returns_multiple_reviews():
    proposal_id = uuid4()
    review1 = _make_review(proposal_id=proposal_id, reviewer_id="analyst-001")
    review2 = _make_review(
        proposal_id=proposal_id,
        reviewer_id="manager-001",
        reviewer_role=ReviewerRole.MANAGER,
        decision=ReviewDecision.ESCALATED,
        justification="Escalated due to borderline debt ratio in this case.",
    )
    mock_use_case = AsyncMock()
    mock_use_case.execute.return_value = [review1, review2]

    app = _make_test_app()
    with patch("financial_ai.api.routers.reviews.QueryReviewsUseCase", return_value=mock_use_case):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.get(
                f"/proposals/{proposal_id}/reviews",
                headers={"X-API-Key": _API_KEY},
            )

    assert resp.status_code == 200
    body = resp.json()
    assert len(body["reviews"]) == 2
    assert body["reviews"][0]["reviewer_id"] == "analyst-001"
    assert body["reviews"][1]["reviewer_id"] == "manager-001"
    assert body["reviews"][1]["decision"] == "ESCALATED"
