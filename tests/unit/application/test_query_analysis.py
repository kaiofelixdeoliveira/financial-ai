"""Unit tests for QueryAnalysisUseCase (Story 3.10)."""
from datetime import datetime, timezone
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from financial_ai.application.ports.analysis_query_repository import AbstractAnalysisQueryRepository
from financial_ai.application.use_cases.query_analysis import QueryAnalysisUseCase


def _analysis_dict(
    *,
    proposal_id=None,
    status="COMPLETED",
    recommendation_text="Applicant has acceptable debt ratio.",
    completed_at=None,
    agent_findings=None,
    explicit_completed_at=...,
):
    if explicit_completed_at is ...:
        resolved_completed_at = completed_at if status != "COMPLETED" else (completed_at or datetime(2024, 1, 1, tzinfo=timezone.utc))
    else:
        resolved_completed_at = explicit_completed_at
    return {
        "analysis_id": uuid4(),
        "status": status,
        "recommendation_text": recommendation_text,
        "completed_at": resolved_completed_at,
        "created_at": datetime(2024, 1, 1, tzinfo=timezone.utc),
        "agent_findings": agent_findings or [],
    }


def _make_repo(return_value):
    repo = AsyncMock(spec=AbstractAnalysisQueryRepository)
    repo.get_by_proposal_id.return_value = return_value
    return repo


@pytest.mark.asyncio
async def test_returns_none_when_analysis_not_found():
    use_case = QueryAnalysisUseCase(_make_repo(None))
    result = await use_case.execute(uuid4())
    assert result is None


@pytest.mark.asyncio
async def test_returns_dict_with_pending_status_and_null_recommendation():
    proposal_id = uuid4()
    data = _analysis_dict(
        proposal_id=proposal_id,
        status="PENDING",
        recommendation_text=None,
        explicit_completed_at=None,
        agent_findings=[],
    )
    use_case = QueryAnalysisUseCase(_make_repo(data))
    result = await use_case.execute(proposal_id)

    assert result is not None
    assert result["status"] == "PENDING"
    assert result["recommendation_text"] is None
    assert result["completed_at"] is None
    assert result["agent_findings"] == []


@pytest.mark.asyncio
async def test_returns_dict_with_completed_status_and_recommendation():
    proposal_id = uuid4()
    data = _analysis_dict(proposal_id=proposal_id, status="COMPLETED")
    use_case = QueryAnalysisUseCase(_make_repo(data))
    result = await use_case.execute(proposal_id)

    assert result["status"] == "COMPLETED"
    assert result["recommendation_text"] == "Applicant has acceptable debt ratio."
    assert result["completed_at"] is not None


@pytest.mark.asyncio
async def test_returns_empty_agent_findings_when_none():
    data = _analysis_dict(agent_findings=[])
    use_case = QueryAnalysisUseCase(_make_repo(data))
    result = await use_case.execute(uuid4())
    assert result["agent_findings"] == []


@pytest.mark.asyncio
async def test_returns_agent_findings_when_present():
    findings = [{"finding_type": "RECOMMENDATION", "severity": "INFO", "description": "ok", "source_tool": "agent"}]
    data = _analysis_dict(agent_findings=findings)
    use_case = QueryAnalysisUseCase(_make_repo(data))
    result = await use_case.execute(uuid4())

    assert len(result["agent_findings"]) == 1
    assert result["agent_findings"][0]["finding_type"] == "RECOMMENDATION"
    assert result["agent_findings"][0]["severity"] == "INFO"
    assert result["agent_findings"][0]["source_tool"] == "agent"


@pytest.mark.asyncio
async def test_analysis_id_is_in_response():
    data = _analysis_dict()
    aid = data["analysis_id"]
    use_case = QueryAnalysisUseCase(_make_repo(data))
    result = await use_case.execute(uuid4())
    assert result["analysis_id"] == aid


@pytest.mark.asyncio
async def test_created_at_is_in_response():
    data = _analysis_dict()
    use_case = QueryAnalysisUseCase(_make_repo(data))
    result = await use_case.execute(uuid4())
    assert result["created_at"] == data["created_at"]


@pytest.mark.asyncio
async def test_multiple_findings_returned():
    findings = [
        {"finding_type": "RECOMMENDATION", "severity": "INFO", "description": f"d{i}", "source_tool": "agent"}
        for i in range(3)
    ]
    data = _analysis_dict(agent_findings=findings)
    use_case = QueryAnalysisUseCase(_make_repo(data))
    result = await use_case.execute(uuid4())
    assert len(result["agent_findings"]) == 3
