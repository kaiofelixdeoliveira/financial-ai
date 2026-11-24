"""Unit tests for MessageHandler (Story 3.8)."""
from __future__ import annotations

import asyncio
import json
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

from financial_ai.application.credit_analysis_agent import AnalysisRecommendation
from financial_ai.domain.entities.analysis import AnalysisStatus
from financial_ai.worker.message_handler import MessageHandler


def _make_message(analysis_id=None, proposal_id=None, receipt_handle="rh-1"):
    aid = str(analysis_id or uuid4())
    pid = str(proposal_id or uuid4())
    return {
        "MessageId": "msg-1",
        "ReceiptHandle": receipt_handle,
        "Body": json.dumps({"analysisId": aid, "proposalId": pid, "correlationId": str(uuid4())}),
    }


class HandlerFixture:
    """Wraps a MessageHandler with its mocks and an active SqlAlchemyCreditPolicyRepository patch."""

    def __init__(self, *, claimed, proposal, policy, agent_raises, agent_recommendation, semaphore):
        session_ctx = MagicMock()

        @asynccontextmanager
        async def _session_ctx():
            yield session_ctx

        self.session_factory = MagicMock(side_effect=lambda: _session_ctx())

        self.analysis_repo = MagicMock()
        self.analysis_repo.claim_for_processing = AsyncMock(return_value=claimed)
        self.analysis_repo.update_status = AsyncMock()

        self.proposal_repo = MagicMock()
        self.proposal_repo.get_by_id = AsyncMock(return_value=proposal)

        self.policy_repo = MagicMock()
        self.policy_repo.get_active = AsyncMock(return_value=policy)

        self.agent = MagicMock()
        if agent_raises is not None:
            self.agent.run = AsyncMock(side_effect=agent_raises)
        else:
            rec = agent_recommendation or AnalysisRecommendation(
                recommendation_text="advisory only", tool_calls_count=3
            )
            self.agent.run = AsyncMock(return_value=rec)

        self.agent_factory = MagicMock(return_value=self.agent)
        sem = semaphore or asyncio.Semaphore(5)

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
            semaphore=sem,
        )

    def stop(self):
        self._patcher.stop()


def make_fixture(**kwargs) -> HandlerFixture:
    defaults = dict(
        claimed=True,
        proposal=MagicMock(),
        policy=MagicMock(),
        agent_raises=None,
        agent_recommendation=None,
        semaphore=None,
    )
    defaults.update(kwargs)
    return HandlerFixture(**defaults)


class TestMessageHandlerParsing:
    async def test_discards_malformed_json_without_raising(self):
        """Bad JSON body → returns normally so caller deletes the message."""
        f = make_fixture(claimed=False)
        try:
            bad_msg = {"MessageId": "x", "ReceiptHandle": "rh", "Body": "not-json"}
            await f.handler.handle(bad_msg)
        finally:
            f.stop()

        f.analysis_repo.claim_for_processing.assert_not_called()

    async def test_discards_missing_field_without_raising(self):
        """Body missing analysisId → returns normally."""
        f = make_fixture(claimed=False)
        try:
            bad_msg = {"MessageId": "x", "ReceiptHandle": "rh", "Body": '{"proposalId": "not-a-uuid"}'}
            await f.handler.handle(bad_msg)
        finally:
            f.stop()

        f.analysis_repo.claim_for_processing.assert_not_called()


class TestMessageHandlerIdempotency:
    async def test_skips_when_claim_fails(self):
        """Duplicate message: claim returns False → agent not called."""
        f = make_fixture(claimed=False)
        try:
            await f.handler.handle(_make_message())
        finally:
            f.stop()

        f.analysis_repo.claim_for_processing.assert_called_once()
        f.agent_factory.assert_not_called()
        f.analysis_repo.update_status.assert_not_called()

    async def test_returns_normally_when_skipped(self):
        """Non-claimed message returns without raising."""
        f = make_fixture(claimed=False)
        try:
            await f.handler.handle(_make_message())
        finally:
            f.stop()


class TestMessageHandlerSuccess:
    async def test_calls_agent_and_sets_completed(self):
        """Happy path: proposal + policy found, agent runs, status = COMPLETED."""
        f = make_fixture()
        try:
            await f.handler.handle(_make_message())
        finally:
            f.stop()

        f.agent.run.assert_awaited_once()
        f.analysis_repo.update_status.assert_awaited_once()
        _, _, status = f.analysis_repo.update_status.call_args.args
        assert status == AnalysisStatus.COMPLETED

    async def test_semaphore_limits_concurrency(self):
        """At most 5 concurrent agent.run() calls via the shared semaphore."""
        semaphore = asyncio.Semaphore(5)
        messages = [_make_message() for _ in range(7)]

        concurrent_peak = 0
        current = 0

        async def counting_run(*_args, **_kwargs):
            nonlocal concurrent_peak, current
            current += 1
            concurrent_peak = max(concurrent_peak, current)
            await asyncio.sleep(0)
            current -= 1
            return AnalysisRecommendation(recommendation_text="ok", tool_calls_count=1)

        f = make_fixture(semaphore=semaphore)
        # Override agent to use counting run
        f.agent.run = counting_run
        try:
            await asyncio.gather(*[f.handler.handle(m) for m in messages])
        finally:
            f.stop()

        assert concurrent_peak <= 5


class TestMessageHandlerFailureModes:
    async def test_missing_proposal_sets_failed(self):
        """No proposal row → analysis marked FAILED."""
        f = make_fixture(proposal=None)
        try:
            await f.handler.handle(_make_message())
        finally:
            f.stop()

        _, _, status = f.analysis_repo.update_status.call_args.args
        assert status == AnalysisStatus.FAILED

    async def test_missing_policy_sets_failed(self):
        """No active policy → analysis marked FAILED."""
        f = make_fixture(policy=None)
        try:
            await f.handler.handle(_make_message())
        finally:
            f.stop()

        _, _, status = f.analysis_repo.update_status.call_args.args
        assert status == AnalysisStatus.FAILED

    async def test_agent_exception_sets_failed(self):
        """Agent raises → analysis marked FAILED, no re-raise."""
        f = make_fixture(agent_raises=RuntimeError("bedrock timeout"))
        try:
            await f.handler.handle(_make_message())
        finally:
            f.stop()

        _, _, status = f.analysis_repo.update_status.call_args.args
        assert status == AnalysisStatus.FAILED

    async def test_db_commit_always_called_after_claim(self):
        """update_status is always called after a successful claim."""
        f = make_fixture(policy=None)
        try:
            await f.handler.handle(_make_message())
        finally:
            f.stop()

        f.analysis_repo.update_status.assert_awaited_once()
