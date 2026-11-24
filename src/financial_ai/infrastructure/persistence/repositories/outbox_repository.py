from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from financial_ai.application.ports.outbox_repository import OutboxRepository
from financial_ai.domain.entities import OutboxEvent, OutboxEventStatus
from financial_ai.infrastructure.models.outbox_event import OutboxEventModel


def _to_domain(row: OutboxEventModel) -> OutboxEvent:
    return OutboxEvent(
        event_id=row.event_id,
        analysis_id=row.analysis_id,
        proposal_id=row.proposal_id,
        correlation_id=row.correlation_id,
        status=OutboxEventStatus(row.status),
        created_at=row.created_at,
        published_at=row.published_at,
        locked_until=row.locked_until,
        retry_count=row.retry_count,
        max_retries=row.max_retries,
        last_error=row.last_error,
    )


class SqlAlchemyOutboxRepository(OutboxRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def save(self, event: OutboxEvent) -> None:
        row = OutboxEventModel(
            event_id=event.event_id,
            analysis_id=event.analysis_id,
            proposal_id=event.proposal_id,
            correlation_id=event.correlation_id,
            status=event.status.value,
            created_at=event.created_at,
            retry_count=event.retry_count,
            max_retries=event.max_retries,
        )
        self._session.add(row)

    async def fetch_pending(self, limit: int = 10) -> list[OutboxEvent]:
        stmt = (
            select(OutboxEventModel)
            .where(OutboxEventModel.status == OutboxEventStatus.PENDING)
            .order_by(OutboxEventModel.created_at)
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
        result = await self._session.execute(stmt)
        rows = result.scalars().all()
        return [_to_domain(row) for row in rows]

    async def mark_published(self, event_id: UUID, published_at: datetime) -> None:
        stmt = (
            update(OutboxEventModel)
            .where(OutboxEventModel.event_id == event_id)
            .values(
                status=OutboxEventStatus.PUBLISHED,
                published_at=published_at,
            )
        )
        await self._session.execute(stmt)

    async def mark_failed(self, event_id: UUID, last_error: str) -> None:
        # Fetch current counts to decide final status
        stmt = select(
            OutboxEventModel.retry_count, OutboxEventModel.max_retries
        ).where(OutboxEventModel.event_id == event_id)
        result = await self._session.execute(stmt)
        row = result.one()
        new_retry_count = row.retry_count + 1
        new_status = (
            OutboxEventStatus.FAILED
            if new_retry_count >= row.max_retries
            else OutboxEventStatus.PENDING
        )
        update_stmt = (
            update(OutboxEventModel)
            .where(OutboxEventModel.event_id == event_id)
            .values(
                retry_count=new_retry_count,
                last_error=last_error,
                status=new_status,
            )
        )
        await self._session.execute(update_stmt)
