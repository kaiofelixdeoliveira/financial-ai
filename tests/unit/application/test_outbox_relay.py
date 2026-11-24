"""Unit tests for OutboxRelay application service."""
import asyncio
import json
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from financial_ai.application.outbox_relay import OutboxRelay
from financial_ai.domain.entities import OutboxEvent


def _make_event(**kwargs) -> OutboxEvent:
    defaults = dict(
        analysis_id=uuid4(),
        proposal_id=uuid4(),
        correlation_id=uuid4(),
    )
    defaults.update(kwargs)
    return OutboxEvent(**defaults)


def _make_relay(events: list, sqs_client=None, fail_sqs=False) -> tuple:
    """Build a relay with mocked repo and optional sqs client."""
    if sqs_client is None:
        sqs_client = MagicMock()
        if fail_sqs:
            sqs_client.send_message.side_effect = Exception("SQS unavailable")
        else:
            sqs_client.send_message.return_value = {"MessageId": "msg-1"}

    repo = AsyncMock()
    repo.fetch_pending = AsyncMock(return_value=events)
    repo.mark_published = AsyncMock()
    repo.mark_failed = AsyncMock()

    session = AsyncMock()
    session.__aenter__ = AsyncMock(return_value=session)
    session.__aexit__ = AsyncMock(return_value=False)
    session.begin = MagicMock()
    session.begin.return_value.__aenter__ = AsyncMock(return_value=None)
    session.begin.return_value.__aexit__ = AsyncMock(return_value=False)

    session_factory = MagicMock()
    session_factory.return_value.__aenter__ = AsyncMock(return_value=session)
    session_factory.return_value.__aexit__ = AsyncMock(return_value=False)

    relay = OutboxRelay(
        session_factory=session_factory,
        repo_factory=lambda _session: repo,
        sqs_client=sqs_client,
        queue_url="https://sqs.test/queue",
        poll_interval=0.01,
    )
    return relay, repo, sqs_client


class TestOutboxRelayPublish:
    async def test_publishes_pending_event_to_sqs(self):
        event = _make_event()
        relay, repo, sqs_client = _make_relay([event])

        await relay._process_batch()

        sqs_client.send_message.assert_called_once()
        call_kwargs = sqs_client.send_message.call_args
        assert call_kwargs.kwargs["QueueUrl"] == "https://sqs.test/queue"
        body = json.loads(call_kwargs.kwargs["MessageBody"])
        assert body["analysisId"] == str(event.analysis_id)
        assert body["proposalId"] == str(event.proposal_id)
        assert body["correlationId"] == str(event.correlation_id)

    async def test_marks_published_after_sqs_success(self):
        event = _make_event()
        relay, repo, _ = _make_relay([event])

        await relay._process_batch()

        repo.mark_published.assert_called_once()
        args = repo.mark_published.call_args
        assert args.args[0] == event.event_id
        assert isinstance(args.args[1], datetime)

    async def test_marks_failed_when_sqs_raises(self):
        event = _make_event()
        relay, repo, _ = _make_relay([event], fail_sqs=True)

        await relay._process_batch()

        repo.mark_published.assert_not_called()
        repo.mark_failed.assert_called_once()
        args = repo.mark_failed.call_args
        assert args.args[0] == event.event_id
        assert "SQS unavailable" in args.args[1]

    async def test_returns_count_of_processed_events(self):
        events = [_make_event(), _make_event(), _make_event()]
        relay, _, _ = _make_relay(events)

        count = await relay._process_batch()

        assert count == 3

    async def test_returns_zero_when_no_pending_events(self):
        relay, _, _ = _make_relay([])

        count = await relay._process_batch()

        assert count == 0

    async def test_processes_multiple_events_in_one_batch(self):
        events = [_make_event(), _make_event()]
        relay, repo, sqs_client = _make_relay(events)

        await relay._process_batch()

        assert sqs_client.send_message.call_count == 2
        assert repo.mark_published.call_count == 2

    async def test_one_failure_does_not_stop_other_events(self):
        sqs_client = MagicMock()
        events = [_make_event(), _make_event()]
        # First call fails, second succeeds
        sqs_client.send_message.side_effect = [
            Exception("fail"),
            {"MessageId": "ok"},
        ]

        relay, repo, _ = _make_relay(events, sqs_client=sqs_client)

        await relay._process_batch()

        assert repo.mark_failed.call_count == 1
        assert repo.mark_published.call_count == 1


class TestOutboxRelayRunLoop:
    async def test_exits_immediately_when_shutdown_set(self):
        relay, _, _ = _make_relay([])
        shutdown = asyncio.Event()
        shutdown.set()

        await asyncio.wait_for(relay.run(shutdown), timeout=1.0)

    async def test_sleeps_when_no_events_then_exits(self):
        batch_calls = 0

        async def fake_batch():
            nonlocal batch_calls
            batch_calls += 1
            return 0

        relay, _, _ = _make_relay([])
        shutdown = asyncio.Event()

        original_run = relay.run

        async def run_with_stop(ev):
            task = asyncio.create_task(original_run(ev))
            await asyncio.sleep(0.05)
            ev.set()
            await task

        relay._process_batch = fake_batch
        await asyncio.wait_for(run_with_stop(shutdown), timeout=2.0)
        assert batch_calls >= 1

    async def test_continues_loop_after_batch_exception(self):
        call_count = 0
        shutdown = asyncio.Event()
        relay, _, _ = _make_relay([])

        async def fake_batch():
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                raise RuntimeError("DB error")
            shutdown.set()
            return 0

        relay._process_batch = fake_batch
        await asyncio.wait_for(relay.run(shutdown), timeout=2.0)
        assert call_count == 2


class TestSqsPayload:
    def test_payload_contains_camel_case_ids(self):
        sqs_client = MagicMock()
        relay, _, _ = _make_relay([], sqs_client=sqs_client)
        event = _make_event()

        relay._send_to_sqs(event)

        body = json.loads(sqs_client.send_message.call_args.kwargs["MessageBody"])
        assert set(body.keys()) == {"analysisId", "proposalId", "correlationId"}
        assert body["analysisId"] == str(event.analysis_id)
        assert body["proposalId"] == str(event.proposal_id)
        assert body["correlationId"] == str(event.correlation_id)

    def test_payload_uses_string_uuids(self):
        sqs_client = MagicMock()
        relay, _, _ = _make_relay([], sqs_client=sqs_client)
        event = _make_event()

        relay._send_to_sqs(event)

        body = json.loads(sqs_client.send_message.call_args.kwargs["MessageBody"])
        # All values must be serializable UUID strings, not UUID objects
        for key, value in body.items():
            assert isinstance(value, str), f"{key} should be a str"
