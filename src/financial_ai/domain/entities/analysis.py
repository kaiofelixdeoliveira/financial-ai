from datetime import datetime, timezone
from enum import StrEnum
from typing import Optional
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field


class AnalysisStatus(StrEnum):
    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class OutboxEventStatus(StrEnum):
    PENDING = "PENDING"
    PUBLISHED = "PUBLISHED"
    FAILED = "FAILED"


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class CreditAnalysis(BaseModel):
    model_config = ConfigDict(frozen=True)

    analysis_id: UUID = Field(default_factory=uuid4)
    proposal_id: UUID
    status: AnalysisStatus = AnalysisStatus.PENDING
    created_at: datetime = Field(default_factory=_utcnow)
    updated_at: datetime = Field(default_factory=_utcnow)


class OutboxEvent(BaseModel):
    model_config = ConfigDict(frozen=True)

    event_id: UUID = Field(default_factory=uuid4)
    analysis_id: UUID
    proposal_id: UUID
    correlation_id: UUID
    status: OutboxEventStatus = OutboxEventStatus.PENDING
    created_at: datetime = Field(default_factory=_utcnow)
    published_at: Optional[datetime] = None
    locked_until: Optional[datetime] = None
    retry_count: int = Field(default=0, ge=0)
    max_retries: int = Field(default=3, ge=1)
    last_error: Optional[str] = None
