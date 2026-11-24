from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class CreditPolicy(BaseModel):
    model_config = ConfigDict(frozen=True)

    policy_id: UUID = Field(default_factory=uuid4)
    version: str
    max_debt_ratio: Decimal
    review_debt_ratio_threshold: Decimal
    min_income_required: Optional[Decimal] = None
    is_active: bool = True
    created_at: datetime = Field(default_factory=_utcnow)

    @field_validator("max_debt_ratio", "review_debt_ratio_threshold", mode="before")
    @classmethod
    def _reject_float_ratio(cls, v: object) -> object:
        if isinstance(v, float):
            raise ValueError("float is not allowed; use Decimal")
        return v

    @field_validator("min_income_required", mode="before")
    @classmethod
    def _reject_float_income(cls, v: object) -> object:
        if isinstance(v, float):
            raise ValueError("float is not allowed; use Decimal")
        return v

    @model_validator(mode="after")
    def _check_thresholds(self) -> "CreditPolicy":
        for name, val in (
            ("max_debt_ratio", self.max_debt_ratio),
            ("review_debt_ratio_threshold", self.review_debt_ratio_threshold),
        ):
            if val.is_nan() or val.is_infinite():
                raise ValueError(f"{name} must be a finite Decimal")
        if self.max_debt_ratio <= Decimal("0"):
            raise ValueError("max_debt_ratio must be > 0")
        if self.review_debt_ratio_threshold <= Decimal("0"):
            raise ValueError("review_debt_ratio_threshold must be > 0")
        if self.review_debt_ratio_threshold >= self.max_debt_ratio:
            raise ValueError("review_debt_ratio_threshold must be < max_debt_ratio")
        if self.min_income_required is not None:
            if self.min_income_required.is_nan() or self.min_income_required.is_infinite():
                raise ValueError("min_income_required must be a finite Decimal")
            if self.min_income_required <= Decimal("0"):
                raise ValueError("min_income_required must be > 0")
        return self
