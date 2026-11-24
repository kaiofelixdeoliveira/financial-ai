import asyncio
import logging
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from financial_ai.worker.main import _delete_message, _poll_once, _process_message, _run_loop


async def _fake_to_thread(fn, *args, **kwargs):
    return fn(*args, **kwargs)


class TestPollOnce:
    async def test_returns_messages(self):
        sqs = MagicMock()
        sqs.receive_message.return_value = {
            "Messages": [{"MessageId": "m1", "Body": "hello"}]
        }

        with patch("asyncio.to_thread", _fake_to_thread):
            result = await _poll_once(sqs, "https://sqs.test/queue")

        assert result == [{"MessageId": "m1", "Body": "hello"}]
        sqs.receive_message.assert_called_once_with(
            QueueUrl="https://sqs.test/queue",
            MaxNumberOfMessages=10,
            WaitTimeSeconds=20,
        )

    async def test_returns_empty_when_no_messages(self):
        sqs = MagicMock()
        sqs.receive_message.return_value = {}

        with patch("asyncio.to_thread", _fake_to_thread):
            result = await _poll_once(sqs, "https://sqs.test/queue")

        assert result == []


class TestDeleteMessage:
    async def test_calls_sqs_delete(self):
        sqs = MagicMock()
        sqs.delete_message.return_value = {}

        with patch("asyncio.to_thread", _fake_to_thread):
            await _delete_message(sqs, "https://sqs.test/queue", "receipt-handle-1")

        sqs.delete_message.assert_called_once_with(
            QueueUrl="https://sqs.test/queue",
            ReceiptHandle="receipt-handle-1",
        )


class TestProcessMessage:
    async def test_deletes_message_after_success(self):
        handler = MagicMock()
        handler.handle = AsyncMock()
        sqs = MagicMock()
        sqs.delete_message.return_value = {}
        message = {"MessageId": "m1", "Body": "{}", "ReceiptHandle": "rh-1"}

        with patch("asyncio.to_thread", _fake_to_thread):
            await _process_message(message, sqs, "https://sqs.test/queue", handler)

        handler.handle.assert_awaited_once_with(message)
        sqs.delete_message.assert_called_once()

    async def test_does_not_delete_when_handler_raises(self):
        handler = MagicMock()
        handler.handle = AsyncMock(side_effect=RuntimeError("db down"))
        sqs = MagicMock()
        message = {"MessageId": "m1", "Body": "{}", "ReceiptHandle": "rh-1"}

        with patch("asyncio.to_thread", _fake_to_thread):
            await _process_message(message, sqs, "https://sqs.test/queue", handler)

        sqs.delete_message.assert_not_called()


class TestRunLoop:
    def _make_handler(self):
        h = MagicMock()
        h.handle = AsyncMock()
        return h

    async def test_exits_immediately_when_shutdown_preset(self):
        sqs = MagicMock()
        shutdown = asyncio.Event()
        shutdown.set()

        await _run_loop(sqs, "https://sqs.test/queue", shutdown, self._make_handler())

        sqs.receive_message.assert_not_called()

    async def test_deletes_messages_after_processing(self, monkeypatch):
        sqs = MagicMock()
        sqs.delete_message.return_value = {}
        shutdown = asyncio.Event()
        handler = self._make_handler()

        async def one_shot_poll(_client, _url):
            shutdown.set()
            return [{"MessageId": "m1", "Body": "{}", "ReceiptHandle": "rh-1"}]

        monkeypatch.setattr("financial_ai.worker.main._poll_once", one_shot_poll)

        with patch("asyncio.to_thread", _fake_to_thread):
            await _run_loop(sqs, "https://sqs.test/queue", shutdown, handler)

        handler.handle.assert_awaited()
        sqs.delete_message.assert_called_once_with(
            QueueUrl="https://sqs.test/queue",
            ReceiptHandle="rh-1",
        )

    async def test_handles_poll_error_and_continues(self, monkeypatch):
        sqs = MagicMock()
        shutdown = asyncio.Event()
        call_count = 0

        async def flaky_poll(_client, _url):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                raise RuntimeError("network error")
            shutdown.set()
            return []

        monkeypatch.setattr("financial_ai.worker.main._poll_once", flaky_poll)

        async def instant_sleep(_n):
            pass

        with patch("asyncio.sleep", instant_sleep):
            await _run_loop(sqs, "https://sqs.test/queue", shutdown, self._make_handler())

        assert call_count == 2

    async def test_awaits_active_tasks_before_exit(self, monkeypatch):
        sqs = MagicMock()
        sqs.delete_message.return_value = {}
        shutdown = asyncio.Event()
        task_completed = False

        async def slow_handle(_msg):
            nonlocal task_completed
            await asyncio.sleep(0)
            task_completed = True

        handler = MagicMock()
        handler.handle = slow_handle

        async def one_shot_poll(_client, _url):
            shutdown.set()
            return [{"MessageId": "m1", "Body": "{}", "ReceiptHandle": "rh-1"}]

        monkeypatch.setattr("financial_ai.worker.main._poll_once", one_shot_poll)

        with patch("asyncio.to_thread", _fake_to_thread):
            await _run_loop(sqs, "https://sqs.test/queue", shutdown, handler)

        assert task_completed
