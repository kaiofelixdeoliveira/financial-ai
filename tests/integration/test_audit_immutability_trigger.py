"""Integration tests for audit_event immutability trigger (Story 4.3).

Requires Docker. Uses testcontainers to spin up a real PostgreSQL 16 instance.
Tests are skipped automatically when Docker is unavailable or not running.
"""
from __future__ import annotations

import asyncio
import os

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from financial_ai.infrastructure.database import build_engine

try:
    from testcontainers.community.postgres import PostgresContainer
    import docker

    docker.from_env()
    _docker_available = True
except Exception:
    _docker_available = False

pytestmark = pytest.mark.skipif(
    not _docker_available, reason="Docker not available or not running"
)


@pytest.fixture(scope="module")
def postgres_url_with_migrations():
    with PostgresContainer("postgres:16") as pg:
        url = pg.get_connection_url(driver="asyncpg")
        from alembic import command
        from alembic.config import Config

        alembic_cfg = Config("alembic.ini")
        old_url = os.environ.get("DATABASE_URL")
        try:
            os.environ["DATABASE_URL"] = url
            asyncio.run(asyncio.to_thread(command.upgrade, alembic_cfg, "head"))
        finally:
            if old_url is None:
                os.environ.pop("DATABASE_URL", None)
            else:
                os.environ["DATABASE_URL"] = old_url
        yield url


@pytest.fixture(scope="module")
def engine(postgres_url_with_migrations):
    eng = build_engine(postgres_url_with_migrations)
    yield eng
    asyncio.run(eng.dispose())


@pytest.mark.asyncio
async def test_insert_audit_event_succeeds(engine: AsyncEngine):
    """INSERT on audit_event must succeed — trigger only blocks UPDATE and DELETE."""
    from uuid import uuid4
    from datetime import datetime, timezone

    event_id = uuid4()
    analysis_id = uuid4()
    now = datetime.now(timezone.utc)

    async with engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO audit_event (event_id, analysis_id, event_type, created_at) "
                "VALUES (:event_id, :analysis_id, :event_type, :created_at)"
            ),
            {
                "event_id": event_id,
                "analysis_id": analysis_id,
                "event_type": "ANALYSIS_COMPLETED",
                "created_at": now,
            },
        )
        # Verify the row was inserted
        result = await conn.execute(
            text("SELECT event_id FROM audit_event WHERE event_id = :event_id"),
            {"event_id": event_id},
        )
        assert result.scalar_one() == event_id


@pytest.mark.asyncio
async def test_update_audit_event_raises_trigger_exception(engine: AsyncEngine):
    """UPDATE on audit_event must raise the immutability trigger exception."""
    from uuid import uuid4
    from datetime import datetime, timezone
    import sqlalchemy.exc

    event_id = uuid4()
    analysis_id = uuid4()
    now = datetime.now(timezone.utc)

    # Insert the row first
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO audit_event (event_id, analysis_id, event_type, created_at) "
                "VALUES (:event_id, :analysis_id, :event_type, :created_at)"
            ),
            {
                "event_id": event_id,
                "analysis_id": analysis_id,
                "event_type": "ANALYSIS_STARTED",
                "created_at": now,
            },
        )

    # Attempt UPDATE — must be rejected by the trigger
    with pytest.raises(sqlalchemy.exc.DBAPIError) as exc_info:
        async with engine.begin() as conn:
            await conn.execute(
                text(
                    "UPDATE audit_event SET event_type = 'TAMPERED' "
                    "WHERE event_id = :event_id"
                ),
                {"event_id": event_id},
            )

    assert "immutable" in str(exc_info.value).lower()


@pytest.mark.asyncio
async def test_delete_audit_event_raises_trigger_exception(engine: AsyncEngine):
    """DELETE on audit_event must raise the immutability trigger exception."""
    from uuid import uuid4
    from datetime import datetime, timezone
    import sqlalchemy.exc

    event_id = uuid4()
    analysis_id = uuid4()
    now = datetime.now(timezone.utc)

    # Insert the row first
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO audit_event (event_id, analysis_id, event_type, created_at) "
                "VALUES (:event_id, :analysis_id, :event_type, :created_at)"
            ),
            {
                "event_id": event_id,
                "analysis_id": analysis_id,
                "event_type": "ANALYSIS_STARTED",
                "created_at": now,
            },
        )

    # Attempt DELETE — must be rejected by the trigger
    with pytest.raises(sqlalchemy.exc.DBAPIError) as exc_info:
        async with engine.begin() as conn:
            await conn.execute(
                text("DELETE FROM audit_event WHERE event_id = :event_id"),
                {"event_id": event_id},
            )

    assert "immutable" in str(exc_info.value).lower()
