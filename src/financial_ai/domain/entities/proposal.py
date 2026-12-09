from decimal import Decimal
from enum import StrEnum
from typing import Annotated
from uuid import UUID, uuid4

from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, Field


class ProposalStatus(StrEnum):
    PENDING = "PENDING"
    ANALYSIS_REQUESTED = "ANALYSIS_REQUESTED"
    ANALYSIS_IN_PROGRESS = "ANALYSIS_IN_PROGRESS"
    ANALYSIS_COMPLETED = "ANALYSIS_COMPLETED"
    ANALYSIS_FAILED = "ANALYSIS_FAILED"


def _no_float(v: object) -> object:
    if isinstance(v, float):
        raise ValueError("float not accepted; use Decimal to prevent precision loss")
    return v


def _no_bool_int(v: object) -> object:
    if isinstance(v, bool):
        raise ValueError("bool not accepted for integer field; pass an int")
    return v


def _max_4_decimal_places(v: Decimal) -> Decimal:
    sign, digits, exponent = v.as_tuple()
    if isinstance(exponent, int) and exponent < -4:
        raise ValueError("value must have at most 4 decimal places")
    return v


StrictDecimal = Annotated[Decimal, BeforeValidator(_no_float), AfterValidator(_max_4_decimal_places)]


def _positive(v: Decimal) -> Decimal:
    if v <= Decimal("0"):
        raise ValueError("must be greater than 0")
    return v


def _non_negative(v: Decimal) -> Decimal:
    if v < Decimal("0"):
        raise ValueError("must be >= 0")
    return v


def _rate_range(v: Decimal) -> Decimal:
    if v <= Decimal("0") or v >= Decimal("1"):
        raise ValueError("must be > 0 and < 1")
    return v


PositiveDecimal = Annotated[StrictDecimal, AfterValidator(_positive)]
NonNegativeDecimal = Annotated[StrictDecimal, AfterValidator(_non_negative)]
RateDecimal = Annotated[StrictDecimal, AfterValidator(_rate_range)]


class CreditProposal(BaseModel):
    model_config = ConfigDict(frozen=True)

    proposal_id: UUID = Field(default_factory=uuid4)
    status: ProposalStatus = ProposalStatus.PENDING

    net_monthly_income: PositiveDecimal
    monthly_subsistence_expenses: NonNegativeDecimal
    current_monthly_debt_commitment: NonNegativeDecimal
    requested_amount: PositiveDecimal
    monthly_interest_rate: RateDecimal
    num_installments: Annotated[int, BeforeValidator(_no_bool_int)] = Field(ge=1)
    employment_tenure_months: Annotated[int, BeforeValidator(_no_bool_int)] = Field(ge=0)
