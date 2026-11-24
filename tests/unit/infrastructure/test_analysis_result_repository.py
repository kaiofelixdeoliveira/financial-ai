"""Unit tests for AnalysisResultRepository (Story 3.9)."""
from __future__ import annotations

from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, call, patch
from uuid import uuid4

import pytest

from financial_ai.application.credit_analysis_agent import AnalysisRecommendation
from financial_ai.domain.entities.credit_policy import CreditPolicy
from financial_ai.domain.exceptions import ImmutabilityViolationError
from financial_ai.infrastructure.persistence.models.agent_execution import AgentExecutionModel
from financial_ai.infrastructure.persistence.models.agent_finding import AgentFindingModel
from financial_ai.infrastructure.persistence.models.audit_event import AuditEventModel
from financial_ai.infrastructure.persistence.repositories.analysis_result_repository import (
    AnalysisResultRepository,
)


def _make_policy() -> CreditPolicy:
    return CreditPolicy(
        version="v1",
        max_debt_ratio=Decimal("0.40"),
        review_debt_ratio_threshold=Decimal("0.30"),
    )


def _make_recommendation(text: str = "advisory only") -> AnalysisRecommendation:
    return AnalysisRecommendation(recommendation_text=text, tool_calls_count=3)


def _make_session(scalar_value=uuid4()):
    """Return a mock AsyncSession whose execute() returns scalar_value on the first call."""
    session = MagicMock()

    write_once_result = MagicMock()
    write_once_result.scalar_one_or_none.return_value = scalar_value

    proposal_update_result = MagicMock()
    proposal_update_result.scalar_one_or_none.return_value = uuid4()  # proposal found

    session.execute = AsyncMock(side_effect=[write_once_result, proposal_update_result])
    session.add = MagicMock()
    return session


class TestPersistResultHappyPath:
    async def test_returns_true_when_processing_row_found(self):
        analysis_id = uuid4()
        proposal_id = uuid4()
        repo = AnalysisResultRepository()
        session = _make_session(scalar_value=analysis_id)

        result = await repo.persist_result(
            session, analysis_id, proposal_id, _make_recommendation(), _make_policy(), 123
        )

        assert result is True

    async def test_all_three_models_added(self):
        analysis_id = uuid4()
        proposal_id = uuid4()
        repo = AnalysisResultRepository()
        session = _make_session(scalar_value=analysis_id)

        await repo.persist_result(
            session, analysis_id, proposal_id, _make_recommendation(), _make_policy(), 50
        )

        added_types = [type(c.args[0]) for c in session.add.call_args_list]
        assert AgentExecutionModel in added_types
        assert AgentFindingModel in added_types
        assert AuditEventModel in added_types

    async def test_execute_called_twice(self):
        """session.execute called once for the write-once UPDATE and once for proposal UPDATE."""
        analysis_id = uuid4()
        proposal_id = uuid4()
        repo = AnalysisResultRepository()
        session = _make_session(scalar_value=analysis_id)

        await repo.persist_result(
            session, analysis_id, proposal_id, _make_recommendation(), _make_policy(), 10
        )

        assert session.execute.await_count == 2

    async def test_duration_ms_stored_in_agent_execution(self):
        analysis_id = uuid4()
        proposal_id = uuid4()
        repo = AnalysisResultRepository()
        session = _make_session(scalar_value=analysis_id)

        await repo.persist_result(
            session, analysis_id, proposal_id, _make_recommendation(), _make_policy(), 999
        )

        exec_call = next(
            c for c in session.add.call_args_list if isinstance(c.args[0], AgentExecutionModel)
        )
        assert exec_call.args[0].duration_ms == 999

    async def test_agent_execution_stores_policy_snapshot(self):
        analysis_id = uuid4()
        proposal_id = uuid4()
        policy = _make_policy()
        repo = AnalysisResultRepository()
        session = _make_session(scalar_value=analysis_id)

        await repo.persist_result(
            session, analysis_id, proposal_id, _make_recommendation(), policy, 1
        )

        exec_call = next(
            c for c in session.add.call_args_list if isinstance(c.args[0], AgentExecutionModel)
        )
        snapshot = exec_call.args[0].policy_snapshot
        assert snapshot["version"] == "v1"


class TestPersistResultWriteOnceGuard:
    async def test_raises_immutability_error_when_no_processing_row(self):
        """Raises ImmutabilityViolationError when credit_analysis is not in PROCESSING state."""
        analysis_id = uuid4()
        proposal_id = uuid4()
        repo = AnalysisResultRepository()
        session = _make_session(scalar_value=None)

        with pytest.raises(ImmutabilityViolationError):
            await repo.persist_result(
                session, analysis_id, proposal_id, _make_recommendation(), _make_policy(), 0
            )

    async def test_no_adds_when_write_once_guard_rejects(self):
        """No session.add calls when guard rejects (raises before add)."""
        analysis_id = uuid4()
        proposal_id = uuid4()
        repo = AnalysisResultRepository()
        session = _make_session(scalar_value=None)

        with pytest.raises(ImmutabilityViolationError):
            await repo.persist_result(
                session, analysis_id, proposal_id, _make_recommendation(), _make_policy(), 0
            )

        session.add.assert_not_called()

    async def test_no_second_execute_when_write_once_guard_rejects(self):
        """Proposal UPDATE execute is NOT called when guard rejects."""
        analysis_id = uuid4()
        proposal_id = uuid4()
        repo = AnalysisResultRepository()
        session = _make_session(scalar_value=None)

        with pytest.raises(ImmutabilityViolationError):
            await repo.persist_result(
                session, analysis_id, proposal_id, _make_recommendation(), _make_policy(), 0
            )

        # Only the write-once UPDATE was executed; proposal UPDATE was skipped
        assert session.execute.await_count == 1


class TestProposalNotFound:
    async def test_raises_lookup_error_when_proposal_missing(self):
        """LookupError raised when credit_proposal UPDATE affects 0 rows."""
        analysis_id = uuid4()
        proposal_id = uuid4()
        repo = AnalysisResultRepository()

        session = MagicMock()
        write_once_result = MagicMock()
        write_once_result.scalar_one_or_none.return_value = analysis_id  # guard passes
        proposal_missing_result = MagicMock()
        proposal_missing_result.scalar_one_or_none.return_value = None  # 0-row UPDATE
        session.execute = AsyncMock(side_effect=[write_once_result, proposal_missing_result])
        session.add = MagicMock()

        with pytest.raises(LookupError, match="credit_proposal not found"):
            await repo.persist_result(
                session, analysis_id, proposal_id, _make_recommendation(), _make_policy(), 10
            )


class TestAgentFindingData:
    async def test_finding_type_recommendation_severity_info(self):
        analysis_id = uuid4()
        proposal_id = uuid4()
        repo = AnalysisResultRepository()
        session = _make_session(scalar_value=analysis_id)

        await repo.persist_result(
            session,
            analysis_id,
            proposal_id,
            _make_recommendation("agent says this proposal looks risky"),
            _make_policy(),
            5,
        )

        finding_call = next(
            c for c in session.add.call_args_list if isinstance(c.args[0], AgentFindingModel)
        )
        finding = finding_call.args[0]
        assert finding.finding_type == "RECOMMENDATION"
        assert finding.severity == "INFO"
        assert finding.description == "agent says this proposal looks risky"
        assert finding.source_tool == "credit_analysis_agent"

    async def test_audit_event_type_analysis_completed(self):
        analysis_id = uuid4()
        proposal_id = uuid4()
        repo = AnalysisResultRepository()
        session = _make_session(scalar_value=analysis_id)

        await repo.persist_result(
            session, analysis_id, proposal_id, _make_recommendation(), _make_policy(), 1
        )

        audit_call = next(
            c for c in session.add.call_args_list if isinstance(c.args[0], AuditEventModel)
        )
        audit = audit_call.args[0]
        assert audit.event_type == "ANALYSIS_COMPLETED"
        assert audit.analysis_id == analysis_id
