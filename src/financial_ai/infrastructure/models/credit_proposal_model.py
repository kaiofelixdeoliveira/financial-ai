from decimal import Decimal
from uuid import UUID

from sqlalchemy import NUMERIC, Integer, String
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class CreditProposalModel(Base):
    __tablename__ = "credit_proposals"

    proposal_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True)
    status: Mapped[str] = mapped_column(String(50), nullable=False)
    net_monthly_income: Mapped[Decimal] = mapped_column(NUMERIC(19, 4), nullable=False)
    monthly_subsistence_expenses: Mapped[Decimal] = mapped_column(NUMERIC(19, 4), nullable=False)
    current_monthly_debt_commitment: Mapped[Decimal] = mapped_column(NUMERIC(19, 4), nullable=False)
    requested_amount: Mapped[Decimal] = mapped_column(NUMERIC(19, 4), nullable=False)
    monthly_interest_rate: Mapped[Decimal] = mapped_column(NUMERIC(19, 4), nullable=False)
    num_installments: Mapped[int] = mapped_column(Integer, nullable=False)
    employment_tenure_months: Mapped[int] = mapped_column(Integer, nullable=False)
    correlation_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True), nullable=True)
