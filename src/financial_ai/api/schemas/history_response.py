from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class HistoryEntryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    analysis_id: UUID
    attempt_number: int
    is_reprocessing: bool
    status: str
    decision_outcome: Optional[str]
    last_error: Optional[str]
    correlation_id: Optional[UUID]
    created_at: datetime
    completed_at: Optional[datetime]


class ExecutionHistoryResponse(BaseModel):
    analyses: list[HistoryEntryResponse]
    total: int
