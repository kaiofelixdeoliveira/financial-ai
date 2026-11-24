from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from financial_ai.api.routers.health import router


def _make_test_app(engine=None) -> FastAPI:
    test_app = FastAPI()
    test_app.include_router(router)
    if engine is not None:
        test_app.state.engine = engine
    return test_app


def _mock_engine(*, fail: bool = False) -> MagicMock:
    conn = AsyncMock()
    engine = MagicMock()
    cm = MagicMock()
    if fail:
        cm.__aenter__ = AsyncMock(side_effect=Exception("connection refused"))
    else:
        cm.__aenter__ = AsyncMock(return_value=conn)
    cm.__aexit__ = AsyncMock(return_value=False)
    engine.connect.return_value = cm
    return engine


class TestLiveness:
    async def test_returns_200_with_ok_status(self):
        app = _make_test_app()
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.get("/health/live")
        assert resp.status_code == 200
        assert resp.json() == {"status": "ok"}

    async def test_does_not_require_engine_in_state(self):
        app = _make_test_app()  # no engine set
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.get("/health/live")
        assert resp.status_code == 200


class TestReadiness:
    async def test_returns_200_when_db_healthy(self):
        app = _make_test_app(engine=_mock_engine())
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.get("/health/ready")
        assert resp.status_code == 200
        assert resp.json() == {"status": "ok"}

    async def test_returns_503_when_db_unavailable(self):
        app = _make_test_app(engine=_mock_engine(fail=True))
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.get("/health/ready")
        assert resp.status_code == 503

    async def test_503_has_error_shape(self):
        app = _make_test_app(engine=_mock_engine(fail=True))
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.get("/health/ready")
        body = resp.json()
        assert "error" in body
        assert body["error"]["code"] == "DB_UNAVAILABLE"
        assert "message" in body["error"]
        assert "trace_id" in body["error"]

    async def test_executes_select_1(self):
        engine = _mock_engine()
        app = _make_test_app(engine=engine)
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            await client.get("/health/ready")
        conn = engine.connect.return_value.__aenter__.return_value
        conn.execute.assert_awaited_once()
        call_arg = conn.execute.call_args[0][0]
        assert "SELECT 1" in str(call_arg).upper()
