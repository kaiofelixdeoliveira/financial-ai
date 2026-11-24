"""Integration tests for the async database engine and Alembic baseline migration.

Requires Docker. Uses testcontainers to spin up a real PostgreSQL 16 instance.
Tests are skipped automatically when Docker is unavailable or not running.
"""
import os

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from financial_ai.infrastructure.database import build_engine, build_session_factory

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
def postgres_url():
    with PostgresContainer("postgres:16") as pg:
        yield pg.get_connection_url(driver="asyncpg")


@pytest.mark.asyncio
async def test_engine_connects(postgres_url):
    engine = build_engine(postgres_url)
    try:
        async with engine.connect() as conn:
            result = await conn.execute(text("SELECT 1"))
            assert result.scalar() == 1
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_alembic_baseline_migration(postgres_url):
    """Alembic upgrade head on an empty DB creates alembic_version with one row."""
    import asyncio

    from alembic import command
    from alembic.config import Config

    alembic_cfg = Config("alembic.ini")
    old_url = os.environ.get("DATABASE_URL")
    try:
        os.environ["DATABASE_URL"] = postgres_url
        # Run synchronous Alembic command in a thread — env.py calls asyncio.run()
        # which cannot be called from within a running event loop.
        await asyncio.to_thread(command.upgrade, alembic_cfg, "head")
    finally:
        if old_url is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = old_url

    engine = build_engine(postgres_url)
    try:
        async with engine.connect() as conn:
            result = await conn.execute(
                text("SELECT version_num FROM alembic_version")
            )
            rows = result.fetchall()
            assert len(rows) == 1
            assert rows[0][0] == "a1b2c3d4e5f6"

            # No business tables created — only alembic_version
            tables = await conn.execute(
                text(
                    "SELECT tablename FROM pg_tables "
                    "WHERE schemaname = 'public' AND tablename != 'alembic_version'"
                )
            )
            assert tables.fetchall() == []
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_session_factory_executes_query(postgres_url):
    engine = build_engine(postgres_url)
    session_factory = build_session_factory(engine)
    try:
        async with session_factory() as session:
            assert isinstance(session, AsyncSession)
            result = await session.execute(text("SELECT 1"))
            assert result.scalar() == 1
    finally:
        await engine.dispose()
