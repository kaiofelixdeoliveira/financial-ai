import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from financial_ai.api.middleware.auth import ApiKeyMiddleware

_TEST_KEY = "test-api-key-secret"


def _make_test_app() -> FastAPI:
    test_app = FastAPI()
    test_app.state.api_key = _TEST_KEY
    test_app.add_middleware(ApiKeyMiddleware)

    @test_app.get("/health/live")
    async def live():
        return {"status": "ok"}

    @test_app.get("/health/ready")
    async def ready():
        return {"status": "ok"}

    @test_app.get("/api/resource")
    async def resource():
        return {"data": "secret"}

    return test_app


@pytest.fixture
def app():
    return _make_test_app()


class TestExemptPaths:
    async def test_health_live_no_key_required(self, app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.get("/health/live")
        assert resp.status_code == 200

    async def test_health_ready_no_key_required(self, app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.get("/health/ready")
        assert resp.status_code == 200

    async def test_health_live_ignores_key_when_present(self, app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.get("/health/live", headers={"X-API-Key": "anything"})
        assert resp.status_code == 200


class TestProtectedPaths:
    async def test_missing_key_returns_401(self, app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.get("/api/resource")
        assert resp.status_code == 401

    async def test_wrong_key_returns_401(self, app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.get("/api/resource", headers={"X-API-Key": "wrong-key"})
        assert resp.status_code == 401

    async def test_empty_key_returns_401(self, app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.get("/api/resource", headers={"X-API-Key": ""})
        assert resp.status_code == 401

    async def test_correct_key_returns_200(self, app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.get("/api/resource", headers={"X-API-Key": _TEST_KEY})
        assert resp.status_code == 200


class TestUnauthorizedResponseShape:
    async def test_401_body_has_error_code(self, app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.get("/api/resource")
        body = resp.json()
        assert body["error"]["code"] == "UNAUTHORIZED"

    async def test_401_body_has_message(self, app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.get("/api/resource")
        body = resp.json()
        assert "message" in body["error"]
        assert body["error"]["message"]

    async def test_401_body_has_trace_id(self, app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.get("/api/resource")
        body = resp.json()
        assert "trace_id" in body["error"]
