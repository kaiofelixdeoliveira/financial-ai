import uuid
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import Boolean, DateTime, Numeric, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from financial_ai.infrastructure.models.base import Base


class CreditPolicyModel(Base):
    __tablename__ = "credit_policy"

    policy_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    version: Mapped[str] = mapped_column(String(50), nullable=False)
    max_debt_ratio: Mapped[Decimal] = mapped_column(
        Numeric(precision=7, scale=4), nullable=False
    )
    review_debt_ratio_threshold: Mapped[Decimal] = mapped_column(
        Numeric(precision=7, scale=4), nullable=False
    )
    min_income_required: Mapped[Decimal | None] = mapped_column(
        Numeric(precision=15, scale=2), nullable=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
