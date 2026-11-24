from abc import ABC, abstractmethod
from datetime import datetime
from uuid import UUID

from financial_ai.domain.entities import OutboxEvent


class OutboxRepository(ABC):
    @abstractmethod
    async def save(self, event: OutboxEvent) -> None:
        """Persist a new OutboxEvent."""

    @abstractmethod
    async def fetch_pending(self, limit: int = 10) -> list[OutboxEvent]:
        """Lease up to `limit` PENDING events using SELECT FOR UPDATE SKIP LOCKED."""

    @abstractmethod
    async def mark_published(self, event_id: UUID, published_at: datetime) -> None:
        """Set status=PUBLISHED and record the publish timestamp."""

    @abstractmethod
    async def mark_failed(self, event_id: UUID, last_error: str) -> None:
        """Increment retry_count; set status=FAILED when retry_count >= max_retries."""
