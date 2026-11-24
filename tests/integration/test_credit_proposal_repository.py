"""Integration tests for CreditProposalRepository against a real PostgreSQL instance.

Requires Docker. Uses testcontainers to spin up a real PostgreSQL 16 instance.
Tests are skipped automatically when Docker is unavailable or not running.
"""
import asyncio
import os
from decimal import Decimal
from uuid import uuid4

import pytest
import pytest_asyncio

from financial_ai.domain.entities.proposal import CreditProposal, ProposalStatus
from financial_ai.infrastructure.database import build_engine, build_session_factory
from financial_ai.infrastructure.repositories.credit_proposal_repository import (
    CreditProposalRepository,
)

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


def _make_proposal(**kwargs) -> CreditProposal:
    defaults = dict(
        net_monthly_income=Decimal("5000.00"),
        monthly_subsistence_expenses=Decimal("1000.00"),
        current_monthly_debt_commitment=Decimal("500.00"),
        requested_amount=Decimal("20000.00"),
        monthly_interest_rate=Decimal("0.0150"),
        num_installments=24,
        employment_tenure_months=36,
    )
    defaults.update(kwargs)
    return CreditProposal(**defaults)


@pytest.fixture(scope="module")
def postgres_url():
    with PostgresContainer("postgres:16") as pg:
        yield pg.get_connection_url(driver="asyncpg")


@pytest.fixture(scope="module", autouse=True)
def run_migrations(postgres_url):
    from alembic import command
    from alembic.config import Config

    alembic_cfg = Config("alembic.ini")
    old_url = os.environ.get("DATABASE_URL")
    try:
        os.environ["DATABASE_URL"] = postgres_url
        asyncio.get_event_loop().run_until_complete(
            asyncio.to_thread(command.upgrade, alembic_cfg, "head")
        )
    finally:
        if old_url is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = old_url


@pytest.fixture
def engine(postgres_url):
    eng = build_engine(postgres_url)
    yield eng
    asyncio.get_event_loop().run_until_complete(eng.dispose())


@pytest.fixture
def session_factory(engine):
    return build_session_factory(engine)


@pytest.mark.asyncio
async def test_save_and_get_by_id_roundtrip(session_factory):
    repo = CreditProposalRepository()
    proposal = _make_proposal()

    async with session_factory() as session:
        async with session.begin():
            saved = await repo.save(session, proposal)

    async with session_factory() as session:
        found = await repo.get_by_id(session, proposal.proposal_id)

    assert found is not None
    assert found.proposal_id == proposal.proposal_id
    assert found.status == ProposalStatus.PENDING
    assert found.net_monthly_income == Decimal("5000.00")
    assert found.requested_amount == Decimal("20000.00")
    assert found.monthly_interest_rate == Decimal("0.0150")
    assert found.num_installments == 24
    assert found.employment_tenure_months == 36


@pytest.mark.asyncio
async def test_get_by_id_returns_none_for_missing(session_factory):
    repo = CreditProposalRepository()
    async with session_factory() as session:
        result = await repo.get_by_id(session, uuid4())
    assert result is None


@pytest.mark.asyncio
async def test_save_updates_existing_row(session_factory):
    repo = CreditProposalRepository()
    proposal = _make_proposal()

    async with session_factory() as session:
        async with session.begin():
            await repo.save(session, proposal)

    # Pydantic frozen model: construct new instance with same id but different status
    updated = CreditProposal(
        proposal_id=proposal.proposal_id,
        status=ProposalStatus.ANALYSIS_REQUESTED,
        net_monthly_income=proposal.net_monthly_income,
        monthly_subsistence_expenses=proposal.monthly_subsistence_expenses,
        current_monthly_debt_commitment=proposal.current_monthly_debt_commitment,
        requested_amount=proposal.requested_amount,
        monthly_interest_rate=proposal.monthly_interest_rate,
        num_installments=proposal.num_installments,
        employment_tenure_months=proposal.employment_tenure_months,
    )

    async with session_factory() as session:
        async with session.begin():
            await repo.save(session, updated)

    async with session_factory() as session:
        found = await repo.get_by_id(session, proposal.proposal_id)

    assert found is not None
    assert found.status == ProposalStatus.ANALYSIS_REQUESTED


@pytest.mark.asyncio
async def test_save_preserves_decimal_precision(session_factory):
    repo = CreditProposalRepository()
    proposal = _make_proposal(
        net_monthly_income=Decimal("9999.9999"),
        monthly_interest_rate=Decimal("0.0001"),
    )

    async with session_factory() as session:
        async with session.begin():
            await repo.save(session, proposal)

    async with session_factory() as session:
        found = await repo.get_by_id(session, proposal.proposal_id)

    assert found is not None
    assert found.net_monthly_income == Decimal("9999.9999")
    assert found.monthly_interest_rate == Decimal("0.0001")
