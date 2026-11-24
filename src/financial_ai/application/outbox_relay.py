import asyncio
import json
import logging
from datetime import datetime, timezone
from typing import Any, Callable

from financial_ai.application.ports.outbox_repository import OutboxRepository
from financial_ai.domain.entities import OutboxEvent

logger = logging.getLogger(__name__)


class OutboxRelay:
    def __init__(
        self,
        session_factory: Any,
        repo_factory: Callable[[Any], OutboxRepository],
        sqs_client: Any,
        queue_url: str,
        poll_interval: float = 5.0,
    ) -> None:
        self._session_factory = session_factory
        self._repo_factory = repo_factory
        self._sqs_client = sqs_client
        self._queue_url = queue_url
        self._poll_interval = poll_interval

    async def run(self, shutdown_event: asyncio.Event) -> None:
        logger.info("OutboxRelay started; queue=%s", self._queue_url)
        while not shutdown_event.is_set():
            try:
                processed = await self._process_batch()
            except Exception as exc:
                logger.error("OutboxRelay batch error: %s", exc)
                processed = 0
            if not processed:
                try:
                    await asyncio.wait_for(
                        shutdown_event.wait(), timeout=self._poll_interval
                    )
                except asyncio.TimeoutError:
                    pass
        logger.info("OutboxRelay stopped")

    async def _process_batch(self) -> int:
        async with self._session_factory() as session:
            async with session.begin():
                repo = self._repo_factory(session)
                events = await repo.fetch_pending(limit=10)
                for event in events:
                    await self._handle_event(repo, event)
        return len(events)

    async def _handle_event(
        self, repo: OutboxRepository, event: OutboxEvent
    ) -> None:
        try:
            await asyncio.to_thread(self._send_to_sqs, event)
            await repo.mark_published(event.event_id, datetime.now(timezone.utc))
            logger.info(
                "OutboxRelay published event_id=%s analysis_id=%s",
                event.event_id,
                event.analysis_id,
            )
        except Exception as exc:
            logger.error(
                "OutboxRelay failed to publish event_id=%s: %s",
                event.event_id,
                exc,
            )
            await repo.mark_failed(event.event_id, str(exc))

    def _send_to_sqs(self, event: OutboxEvent) -> None:
        payload = json.dumps(
            {
                "analysisId": str(event.analysis_id),
                "proposalId": str(event.proposal_id),
                "correlationId": str(event.correlation_id),
            }
        )
        self._sqs_client.send_message(
            QueueUrl=self._queue_url,
            MessageBody=payload,
        )
