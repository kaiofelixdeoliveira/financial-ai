"""Unit tests for QueryHistoryUseCase (Story 4.2)."""
from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from financial_ai.application.ports.history_query_repository import AbstractHistoryQueryRepository
from financial_ai.application.use_cases.query_history import QueryHistoryUseCase


def _now() -> datetime:
    return datetime(2024, 6, 1, 12, 0, 0, tzinfo=timezone.utc)


def _entry(
    *,
    attempt_number: int = 1,
    status: str = "COMPLETED",
    decision_outcome: str | None = "ELIGIBLE",
    last_error: str | None = None,
    correlation_id=None,
):
    return {
        "analysis_id": uuid4(),
        "attempt_number": attempt_number,
        "is_reprocessing": attempt_number > 1,
        "status": status,
        "decision_outcome": decision_outcome,
        "last_error": last_error,
        "correlation_id": correlation_id or uuid4(),
        "created_at": _now(),
        "completed_at": _now() if status == "COMPLETED" else None,
    }


def _make_repo(return_value):
    repo = AsyncMock(spec=AbstractHistoryQueryRepository)
    repo.get_history.return_value = return_value
    return repo


@pytest.mark.asyncio
async def test_returns_none_when_proposal_not_found():
    use_case = QueryHistoryUseCase(_make_repo(None))
    result = await use_case.execute(uuid4())
    assert result is None


@pytest.mark.asyncio
async def test_returns_empty_list_when_no_analyses():
    use_case = QueryHistoryUseCase(_make_repo({"analyses": [], "total": 0}))
    result = await use_case.execute(uuid4())
    assert result is not None
    assert result["analyses"] == []
    assert result["total"] == 0


@pytest.mark.asyncio
async def test_returns_single_completed_analysis():
    entry = _entry()
    use_case = QueryHistoryUseCase(_make_repo({"analyses": [entry], "total": 1}))
    result = await use_case.execute(uuid4())
    assert result["total"] == 1
    assert len(result["analyses"]) == 1
    assert result["analyses"][0]["attempt_number"] == 1
    assert result["analyses"][0]["is_reprocessing"] is False


@pytest.mark.asyncio
async def test_attempt_number_increments_for_retries():
    entries = [
        _entry(attempt_number=1, status="FAILED", decision_outcome=None, last_error="timeout"),
        _entry(attempt_number=2, status="COMPLETED"),
    ]
    use_case = QueryHistoryUseCase(_make_repo({"analyses": entries, "total": 2}))
    result = await use_case.execute(uuid4())
    assert result["analyses"][0]["attempt_number"] == 1
    assert result["analyses"][0]["is_reprocessing"] is False
    assert result["analyses"][1]["attempt_number"] == 2
    assert result["analyses"][1]["is_reprocessing"] is True


@pytest.mark.asyncio
async def test_decision_outcome_present_on_completed():
    entry = _entry(decision_outcome="NOT_ELIGIBLE")
    use_case = QueryHistoryUseCase(_make_repo({"analyses": [entry], "total": 1}))
    result = await use_case.execute(uuid4())
    assert result["analyses"][0]["decision_outcome"] == "NOT_ELIGIBLE"


@pytest.mark.asyncio
async def test_last_error_present_on_failed():
    entry = _entry(status="FAILED", decision_outcome=None, last_error="Proposal not found")
    use_case = QueryHistoryUseCase(_make_repo({"analyses": [entry], "total": 1}))
    result = await use_case.execute(uuid4())
    assert result["analyses"][0]["last_error"] == "Proposal not found"
    assert result["analyses"][0]["decision_outcome"] is None


@pytest.mark.asyncio
async def test_correlation_id_present_on_all_entries():
    corr_id = uuid4()
    entries = [
        _entry(attempt_number=1, status="FAILED", decision_outcome=None, correlation_id=corr_id),
        _entry(attempt_number=2, status="COMPLETED", correlation_id=corr_id),
    ]
    use_case = QueryHistoryUseCase(_make_repo({"analyses": entries, "total": 2}))
    result = await use_case.execute(uuid4())
    for entry in result["analyses"]:
        assert entry["correlation_id"] == corr_id


@pytest.mark.asyncio
async def test_limit_parameter_forwarded_to_repo():
    repo = _make_repo({"analyses": [], "total": 0})
    use_case = QueryHistoryUseCase(repo)
    await use_case.execute(uuid4(), limit=100)
    repo.get_history.assert_awaited_once()
    args = repo.get_history.call_args
    assert args[0][1] == 100 or args[1].get("limit") == 100
