from datetime import datetime, timezone
from enum import StrEnum
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ReviewDecision(StrEnum):
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    ESCALATED = "ESCALATED"


class ReviewerRole(StrEnum):
    ANALYST = "ANALYST"
    MANAGER = "MANAGER"
    COMPLIANCE = "COMPLIANCE"


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class HumanReview(BaseModel):
    model_config = ConfigDict(frozen=True)

    review_id: UUID = Field(default_factory=uuid4)
    proposal_id: UUID
    analysis_id: UUID
    reviewer_id: str
    reviewer_role: ReviewerRole
    decision: ReviewDecision
    justification: str
    created_at: datetime = Field(default_factory=_utcnow)

    @field_validator("reviewer_id")
    @classmethod
    def reviewer_id_not_empty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("reviewer_id must not be empty")
        return v

    @field_validator("justification")
    @classmethod
    def justification_min_length(cls, v: str) -> str:
        if len(v) < 10:
            raise ValueError("justification must be at least 10 characters")
        return v
