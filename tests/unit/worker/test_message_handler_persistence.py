"""Unit tests for MessageHandler result persistence wiring (Story 3.9)."""
from __future__ import annotations

import asyncio
import json
from contextlib import asynccontextmanager
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

from financial_ai.application.credit_analysis_agent import AnalysisRecommendation
from financial_ai.domain.entities.analysis import AnalysisStatus
from financial_ai.domain.entities.credit_policy import CreditPolicy
from financial_ai.domain.exceptions import ImmutabilityViolationError
from financial_ai.worker.message_handler import MessageHandler


def _make_message(analysis_id=None, proposal_id=None):
    aid = str(analysis_id or uuid4())
    pid = str(proposal_id or uuid4())
    return {
        "MessageId": "msg-1",
        "ReceiptHandle": "rh-1",
        "Body": json.dumps({"analysisId": aid, "proposalId": pid, "correlationId": str(uuid4())}),
    }


def _make_policy() -> CreditPolicy:
    return CreditPolicy(
        version="v1",
        max_debt_ratio=Decimal("0.40"),
        review_debt_ratio_threshold=Decimal("0.30"),
    )


class FixtureWithResultRepo:
    """MessageHandler fixture with result_repo injected."""

    def __init__(
        self,
        *,
        claimed=True,
        proposal=None,
        policy=None,
        agent_raises=None,
        persist_returns=True,
    ):
        session_ctx = MagicMock()

        @asynccontextmanager
        async def _session_ctx():
            yield session_ctx

        self.session_factory = MagicMock(side_effect=lambda: _session_ctx())

        self.analysis_repo = MagicMock()
        self.analysis_repo.claim_for_processing = AsyncMock(return_value=claimed)
        self.analysis_repo.update_status = AsyncMock()

        self.proposal_repo = MagicMock()
        self.proposal_repo.get_by_id = AsyncMock(return_value=proposal or MagicMock())

        self.policy_repo = MagicMock()
        actual_policy = policy if policy is not None else _make_policy()
        self.policy_repo.get_active = AsyncMock(return_value=actual_policy)

        self.agent = MagicMock()
        if agent_raises:
            self.agent.run = AsyncMock(side_effect=agent_raises)
        else:
            rec = AnalysisRecommendation(recommendation_text="advisory", tool_calls_count=2)
            self.agent.run = AsyncMock(return_value=rec)

        self.agent_factory = MagicMock(return_value=self.agent)

        self.result_repo = MagicMock()
        if persist_returns is False:
            self.result_repo.persist_result = AsyncMock(
                side_effect=ImmutabilityViolationError("write-once guard rejected")
            )
        else:
            self.result_repo.persist_result = AsyncMock(return_value=None)

        self._patcher = patch(
            "financial_ai.worker.message_handler.SqlAlchemyCreditPolicyRepository",
            return_value=self.policy_repo,
        )
        self._patcher.start()

        self.handler = MessageHandler(
            session_factory=self.session_factory,
            analysis_repo=self.analysis_repo,
            proposal_repo=self.proposal_repo,
            agent_factory=self.agent_factory,
            semaphore=asyncio.Semaphore(5),
            result_repo=self.result_repo,
        )

    def stop(self):
        self._patcher.stop()


class TestSuccessPathWithResultRepo:
    async def test_persist_result_called_on_success(self):
        """When agent succeeds and result_repo is injected, persist_result is called."""
        f = FixtureWithResultRepo()
        try:
            await f.handler.handle(_make_message())
        finally:
            f.stop()

        f.result_repo.persist_result.assert_awaited_once()

    async def test_update_status_not_called_on_success(self):
        """When result_repo is injected and agent succeeds, update_status is NOT called."""
        f = FixtureWithResultRepo()
        try:
            await f.handler.handle(_make_message())
        finally:
            f.stop()

        f.analysis_repo.update_status.assert_not_called()

    async def test_persist_result_receives_correct_ids(self):
        """persist_result is called with the correct analysis_id and proposal_id."""
        aid = uuid4()
        pid = uuid4()
        f = FixtureWithResultRepo()
        try:
            await f.handler.handle(_make_message(analysis_id=aid, proposal_id=pid))
        finally:
            f.stop()

        _, call_aid, call_pid, *_ = f.result_repo.persist_result.call_args.args
        assert call_aid == aid
        assert call_pid == pid


class TestPersistResultImmutabilityGuard:
    async def test_persist_result_immutability_violation_does_not_propagate(self):
        """When persist_result raises ImmutabilityViolationError (write-once guard rejected),
        handle() catches it, logs a warning, and does NOT call update_status.
        The SQS message is still deleted by the caller — the analysis was already COMPLETED."""
        f = FixtureWithResultRepo(persist_returns=False)
        try:
            await f.handler.handle(_make_message())
        finally:
            f.stop()

        f.result_repo.persist_result.assert_awaited_once()
        f.analysis_repo.update_status.assert_not_called()


class TestFailedPathWithResultRepo:
    async def test_agent_exception_calls_update_status_failed(self):
        """Agent raises → update_status(FAILED) is called; persist_result is not."""
        f = FixtureWithResultRepo(agent_raises=RuntimeError("bedrock timeout"))
        try:
            await f.handler.handle(_make_message())
        finally:
            f.stop()

        f.result_repo.persist_result.assert_not_called()
        f.analysis_repo.update_status.assert_awaited_once()
        _, _, status = f.analysis_repo.update_status.call_args.args
        assert status == AnalysisStatus.FAILED

    async def test_missing_proposal_calls_update_status_failed(self):
        """No proposal → FAILED; persist_result NOT called."""
        f = FixtureWithResultRepo(proposal=None)
        f.proposal_repo.get_by_id = AsyncMock(return_value=None)
        try:
            await f.handler.handle(_make_message())
        finally:
            f.stop()

        f.result_repo.persist_result.assert_not_called()
        _, _, status = f.analysis_repo.update_status.call_args.args
        assert status == AnalysisStatus.FAILED

    async def test_missing_policy_calls_update_status_failed(self):
        """No active policy → FAILED; persist_result NOT called."""
        f = FixtureWithResultRepo()
        f.policy_repo.get_active = AsyncMock(return_value=None)
        try:
            await f.handler.handle(_make_message())
        finally:
            f.stop()

        f.result_repo.persist_result.assert_not_called()
        _, _, status = f.analysis_repo.update_status.call_args.args
        assert status == AnalysisStatus.FAILED


class TestBackwardCompatNoResultRepo:
    """When result_repo=None (default), behavior is identical to Story 3.8."""

    def _make_handler(self, *, agent_raises=None):
        session_ctx = MagicMock()

        @asynccontextmanager
        async def _session_ctx():
            yield session_ctx

        analysis_repo = MagicMock()
        analysis_repo.claim_for_processing = AsyncMock(return_value=True)
        analysis_repo.update_status = AsyncMock()

        proposal_repo = MagicMock()
        proposal_repo.get_by_id = AsyncMock(return_value=MagicMock())

        policy_repo = MagicMock()
        policy_repo.get_active = AsyncMock(return_value=_make_policy())

        agent = MagicMock()
        if agent_raises:
            agent.run = AsyncMock(side_effect=agent_raises)
        else:
            agent.run = AsyncMock(
                return_value=AnalysisRecommendation(recommendation_text="ok", tool_calls_count=1)
            )

        patcher = patch(
            "financial_ai.worker.message_handler.SqlAlchemyCreditPolicyRepository",
            return_value=policy_repo,
        )
        patcher.start()

        handler = MessageHandler(
            session_factory=MagicMock(side_effect=lambda: _session_ctx()),
            analysis_repo=analysis_repo,
            proposal_repo=proposal_repo,
            agent_factory=MagicMock(return_value=agent),
            semaphore=asyncio.Semaphore(5),
            # result_repo intentionally omitted → defaults to None
        )
        return handler, analysis_repo, patcher

    async def test_update_status_completed_when_no_result_repo(self):
        """result_repo=None → update_status(COMPLETED) on success (backward compat)."""
        handler, analysis_repo, patcher = self._make_handler()
        try:
            await handler.handle(_make_message())
        finally:
            patcher.stop()

        analysis_repo.update_status.assert_awaited_once()
        _, _, status = analysis_repo.update_status.call_args.args
        assert status == AnalysisStatus.COMPLETED

    async def test_update_status_failed_when_no_result_repo_and_agent_raises(self):
        """result_repo=None, agent raises → update_status(FAILED) (backward compat)."""
        handler, analysis_repo, patcher = self._make_handler(
            agent_raises=RuntimeError("timeout")
        )
        try:
            await handler.handle(_make_message())
        finally:
            patcher.stop()

        _, _, status = analysis_repo.update_status.call_args.args
        assert status == AnalysisStatus.FAILED
