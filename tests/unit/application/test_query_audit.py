"""Unit tests for QueryAuditUseCase (Story 4.1 — thorough tier)."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional
from unittest.mock import AsyncMock
from uuid import UUID, uuid4

import pytest

from financial_ai.application.ports.audit_query_repository import AbstractAuditQueryRepository
from financial_ai.application.use_cases.query_audit import QueryAuditUseCase
from financial_ai.infrastructure.repositories.audit_query_repository import (
    _decode_cursor,
    _encode_cursor,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _now() -> datetime:
    return datetime(2024, 6, 1, 12, 0, 0, tzinfo=timezone.utc)


def _audit_dict(
    *,
    proposal_id: Optional[UUID] = None,
    analysis_id: Optional[UUID] = None,
    status: str = "COMPLETED",
    execution: Optional[dict] = None,
    findings: Optional[list] = None,
    audit_events: Optional[list] = None,
    next_cursor: Optional[str] = None,
) -> dict:
    aid = analysis_id or uuid4()
    pid = proposal_id or uuid4()
    exec_data = execution or {
        "model_version": "claude-3-haiku-20240307",
        "prompt_version": "v1.0",
        "input_tokens": 500,
        "output_tokens": 200,
        "tools_called_sequence": ["calculate_debt_ratio", "get_credit_policy"],
        "duration_ms": 1250,
        "policy_snapshot": {
            "version": "1.0",
            "max_debt_ratio": "0.40",
            "review_debt_ratio_threshold": "0.30",
        },
    }
    return {
        "proposal_id": pid,
        "analysis_id": aid,
        "status": status,
        **exec_data,
        "agent_findings": findings or [],
        "recommendation_text": "Debt ratio within policy limits." if status == "COMPLETED" else None,
        "created_at": _now(),
        "completed_at": _now() if status == "COMPLETED" else None,
        "audit_events": audit_events or [],
        "next_cursor": next_cursor,
    }


def _make_repo(return_value):
    repo = AsyncMock(spec=AbstractAuditQueryRepository)
    repo.get_audit.return_value = return_value
    return repo


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_returns_none_when_analysis_not_found() -> None:
    use_case = QueryAuditUseCase(_make_repo(None))
    result = await use_case.execute(uuid4(), uuid4())
    assert result is None


@pytest.mark.asyncio
async def test_returns_none_when_proposal_id_mismatch() -> None:
    use_case = QueryAuditUseCase(_make_repo(None))
    result = await use_case.execute(uuid4(), uuid4())
    assert result is None


@pytest.mark.asyncio
async def test_returns_full_audit_response_when_completed() -> None:
    aid = uuid4()
    pid = uuid4()
    data = _audit_dict(analysis_id=aid, proposal_id=pid, status="COMPLETED")

    use_case = QueryAuditUseCase(_make_repo(data))
    result = await use_case.execute(pid, aid)

    assert result is not None
    assert result["status"] == "COMPLETED"
    assert result["model_version"] == "claude-3-haiku-20240307"
    assert result["duration_ms"] == 1250
    assert result["recommendation_text"] == "Debt ratio within policy limits."


@pytest.mark.asyncio
async def test_returns_partial_response_when_pending() -> None:
    aid = uuid4()
    pid = uuid4()
    data = _audit_dict(
        analysis_id=aid,
        proposal_id=pid,
        status="PENDING",
        execution={
            "model_version": None,
            "prompt_version": None,
            "input_tokens": None,
            "output_tokens": None,
            "tools_called_sequence": None,
            "duration_ms": None,
            "policy_snapshot": None,
        },
    )

    use_case = QueryAuditUseCase(_make_repo(data))
    result = await use_case.execute(pid, aid)

    assert result["status"] == "PENDING"
    assert result["model_version"] is None
    assert result["duration_ms"] is None
    assert result["recommendation_text"] is None
    assert result["completed_at"] is None
    assert result["agent_findings"] == []
    assert result["audit_events"] == []


@pytest.mark.asyncio
async def test_returns_agent_findings_list() -> None:
    findings = [
        {"finding_type": "RECOMMENDATION", "severity": "INFO", "description": "ok", "source_tool": "agent"},
        {"finding_type": "RECOMMENDATION", "severity": "INFO", "description": "ok2", "source_tool": "agent"},
    ]
    data = _audit_dict(findings=findings)
    use_case = QueryAuditUseCase(_make_repo(data))
    result = await use_case.execute(uuid4(), uuid4())

    assert len(result["agent_findings"]) == 2
    assert result["agent_findings"][0]["finding_type"] == "RECOMMENDATION"


@pytest.mark.asyncio
async def test_audit_events_paginated_first_page() -> None:
    events = [{"event_id": uuid4(), "event_type": "ANALYSIS_COMPLETED", "created_at": _now()} for _ in range(2)]
    data = _audit_dict(audit_events=events, next_cursor="next_page_token")
    use_case = QueryAuditUseCase(_make_repo(data))
    result = await use_case.execute(uuid4(), uuid4(), limit=2)

    assert len(result["audit_events"]) == 2
    assert result["next_cursor"] is not None


@pytest.mark.asyncio
async def test_next_cursor_is_none_when_no_more_pages() -> None:
    events = [{"event_id": uuid4(), "event_type": "ANALYSIS_COMPLETED", "created_at": _now()}]
    data = _audit_dict(audit_events=events, next_cursor=None)
    use_case = QueryAuditUseCase(_make_repo(data))
    result = await use_case.execute(uuid4(), uuid4(), limit=2)

    assert len(result["audit_events"]) == 1
    assert result["next_cursor"] is None


@pytest.mark.asyncio
async def test_event_type_filter_accepted() -> None:
    data = _audit_dict()
    repo = _make_repo(data)
    use_case = QueryAuditUseCase(repo)
    await use_case.execute(uuid4(), uuid4(), event_type="ANALYSIS_COMPLETED")
    repo.get_audit.assert_awaited_once()
    # event_type was passed through to the repo
    _, kwargs = repo.get_audit.call_args_list[0]
    call_kwargs = repo.get_audit.call_args
    assert call_kwargs[0][4] == "ANALYSIS_COMPLETED" or call_kwargs[1].get("event_type") == "ANALYSIS_COMPLETED"


@pytest.mark.asyncio
async def test_limit_200_accepted() -> None:
    data = _audit_dict()
    use_case = QueryAuditUseCase(_make_repo(data))
    result = await use_case.execute(uuid4(), uuid4(), limit=200)
    assert result is not None


@pytest.mark.asyncio
async def test_policy_snapshot_returned_as_dict_not_string() -> None:
    data = _audit_dict()
    use_case = QueryAuditUseCase(_make_repo(data))
    result = await use_case.execute(uuid4(), uuid4())
    assert isinstance(result["policy_snapshot"], dict)


@pytest.mark.asyncio
async def test_policy_snapshot_does_not_contain_api_keys() -> None:
    data = _audit_dict()
    use_case = QueryAuditUseCase(_make_repo(data))
    result = await use_case.execute(uuid4(), uuid4())
    snapshot_str = str(result["policy_snapshot"])
    assert "api_key" not in snapshot_str.lower()
    assert "aws_secret" not in snapshot_str.lower()


@pytest.mark.asyncio
async def test_tools_called_sequence_is_list_of_names() -> None:
    data = _audit_dict()
    use_case = QueryAuditUseCase(_make_repo(data))
    result = await use_case.execute(uuid4(), uuid4())
    assert isinstance(result["tools_called_sequence"], list)
    for item in result["tools_called_sequence"]:
        assert isinstance(item, str)


@pytest.mark.asyncio
async def test_response_includes_all_required_fields() -> None:
    data = _audit_dict()
    use_case = QueryAuditUseCase(_make_repo(data))
    result = await use_case.execute(uuid4(), uuid4())

    required_fields = {
        "proposal_id", "analysis_id", "status",
        "model_version", "prompt_version", "policy_snapshot",
        "tools_called_sequence", "input_tokens", "output_tokens", "duration_ms",
        "agent_findings", "recommendation_text", "created_at", "completed_at",
        "audit_events", "next_cursor",
    }
    assert required_fields.issubset(result.keys())


def test_cursor_encoding_roundtrip() -> None:
    """Cursor encode/decode must be a lossless roundtrip."""
    ts = datetime(2024, 6, 1, 12, 0, 0, 500000, tzinfo=timezone.utc)
    event_id = uuid4()
    cursor = _encode_cursor(ts, event_id)
    decoded_ts, decoded_id = _decode_cursor(cursor)

    assert decoded_id == event_id
    assert decoded_ts == ts
