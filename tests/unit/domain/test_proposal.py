"""Unit tests for CreditProposal domain entity — Story 2.1."""
import uuid
from decimal import Decimal

import pytest
from pydantic import ValidationError

from financial_ai.domain.entities import CreditProposal, ProposalStatus


VALID_FIELDS = {
    "net_monthly_income": Decimal("5000.00"),
    "monthly_subsistence_expenses": Decimal("1000.00"),
    "current_monthly_debt_commitment": Decimal("500.00"),
    "requested_amount": Decimal("10000.00"),
    "monthly_interest_rate": Decimal("0.02"),
    "num_installments": 12,
    "employment_tenure_months": 24,
}


def make(**overrides) -> CreditProposal:
    return CreditProposal(**{**VALID_FIELDS, **overrides})


# ---------------------------------------------------------------------------
# Happy path
# ---------------------------------------------------------------------------


def test_valid_construction_generates_uuid_and_pending_status():
    proposal = make()
    assert isinstance(proposal.proposal_id, uuid.UUID)
    assert proposal.status == ProposalStatus.PENDING


def test_two_proposals_get_distinct_ids():
    a, b = make(), make()
    assert a.proposal_id != b.proposal_id


def test_frozen_model_rejects_mutation():
    proposal = make()
    with pytest.raises(ValidationError):
        proposal.status = ProposalStatus.ANALYSIS_REQUESTED  # type: ignore[misc]


# ---------------------------------------------------------------------------
# Float rejection (all 5 Decimal fields)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "field",
    [
        "net_monthly_income",
        "monthly_subsistence_expenses",
        "current_monthly_debt_commitment",
        "requested_amount",
        "monthly_interest_rate",
    ],
)
def test_float_rejected_for_decimal_field(field):
    with pytest.raises(ValidationError) as exc_info:
        make(**{field: 0.5})
    assert "float not accepted" in str(exc_info.value)


# ---------------------------------------------------------------------------
# net_monthly_income: > 0
# ---------------------------------------------------------------------------


def test_net_monthly_income_zero_raises():
    with pytest.raises(ValidationError) as exc_info:
        make(net_monthly_income=Decimal("0"))
    assert "must be greater than 0" in str(exc_info.value)


def test_net_monthly_income_positive_ok():
    make(net_monthly_income=Decimal("0.0001"))


# ---------------------------------------------------------------------------
# requested_amount: > 0
# ---------------------------------------------------------------------------


def test_requested_amount_zero_raises():
    with pytest.raises(ValidationError):
        make(requested_amount=Decimal("0"))


def test_requested_amount_positive_ok():
    make(requested_amount=Decimal("0.0001"))


# ---------------------------------------------------------------------------
# monthly_subsistence_expenses: >= 0
# ---------------------------------------------------------------------------


def test_subsistence_zero_ok():
    make(monthly_subsistence_expenses=Decimal("0"))


def test_subsistence_negative_raises():
    with pytest.raises(ValidationError) as exc_info:
        make(monthly_subsistence_expenses=Decimal("-0.01"))
    assert "must be >= 0" in str(exc_info.value)


# ---------------------------------------------------------------------------
# current_monthly_debt_commitment: >= 0
# ---------------------------------------------------------------------------


def test_debt_commitment_zero_ok():
    make(current_monthly_debt_commitment=Decimal("0"))


def test_debt_commitment_negative_raises():
    with pytest.raises(ValidationError):
        make(current_monthly_debt_commitment=Decimal("-1"))


# ---------------------------------------------------------------------------
# monthly_interest_rate: > 0 and < 1
# ---------------------------------------------------------------------------


def test_rate_zero_raises():
    with pytest.raises(ValidationError) as exc_info:
        make(monthly_interest_rate=Decimal("0"))
    assert "must be > 0 and < 1" in str(exc_info.value)


def test_rate_one_raises():
    with pytest.raises(ValidationError) as exc_info:
        make(monthly_interest_rate=Decimal("1"))
    assert "must be > 0 and < 1" in str(exc_info.value)


def test_rate_just_below_one_ok():
    make(monthly_interest_rate=Decimal("0.9999"))


def test_rate_small_positive_ok():
    make(monthly_interest_rate=Decimal("0.0001"))


# ---------------------------------------------------------------------------
# Decimal places: max 4
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "field,value",
    [
        ("net_monthly_income", Decimal("1.00001")),
        ("monthly_subsistence_expenses", Decimal("0.00001")),
        ("current_monthly_debt_commitment", Decimal("0.00001")),
        ("requested_amount", Decimal("1.00001")),
        ("monthly_interest_rate", Decimal("0.00001")),
    ],
)
def test_more_than_4_decimal_places_raises(field, value):
    with pytest.raises(ValidationError) as exc_info:
        make(**{field: value})
    assert "4 decimal places" in str(exc_info.value)


@pytest.mark.parametrize(
    "field,value",
    [
        ("net_monthly_income", Decimal("1.2345")),
        ("monthly_subsistence_expenses", Decimal("0.1234")),
        ("monthly_interest_rate", Decimal("0.0200")),
        ("requested_amount", Decimal("100.0000")),
    ],
)
def test_exactly_4_decimal_places_ok(field, value):
    make(**{field: value})


# ---------------------------------------------------------------------------
# num_installments: >= 1
# ---------------------------------------------------------------------------


def test_installments_zero_raises():
    with pytest.raises(ValidationError):
        make(num_installments=0)


def test_installments_negative_raises():
    with pytest.raises(ValidationError):
        make(num_installments=-1)


def test_installments_one_ok():
    make(num_installments=1)


# ---------------------------------------------------------------------------
# employment_tenure_months: >= 0
# ---------------------------------------------------------------------------


def test_tenure_negative_raises():
    with pytest.raises(ValidationError):
        make(employment_tenure_months=-1)


def test_tenure_zero_ok():
    make(employment_tenure_months=0)


# ---------------------------------------------------------------------------
# Missing fields
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "field",
    [
        "net_monthly_income",
        "monthly_subsistence_expenses",
        "current_monthly_debt_commitment",
        "requested_amount",
        "monthly_interest_rate",
        "num_installments",
        "employment_tenure_months",
    ],
)
def test_missing_required_field_raises(field):
    fields = {k: v for k, v in VALID_FIELDS.items() if k != field}
    with pytest.raises(ValidationError) as exc_info:
        CreditProposal(**fields)
    assert field in str(exc_info.value)


# ---------------------------------------------------------------------------
# ProposalStatus enum completeness
# ---------------------------------------------------------------------------


def test_proposal_status_has_all_five_lifecycle_values():
    values = {s.value for s in ProposalStatus}
    assert values == {
        "PENDING",
        "ANALYSIS_REQUESTED",
        "ANALYSIS_IN_PROGRESS",
        "ANALYSIS_COMPLETED",
        "ANALYSIS_FAILED",
    }


# ---------------------------------------------------------------------------
# Bool coercion guard for int fields
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("field", ["num_installments", "employment_tenure_months"])
def test_bool_rejected_for_int_field(field):
    """bool is a subclass of int in Python; True/False must not silently coerce to 1/0."""
    with pytest.raises(ValidationError):
        make(**{field: True})

    with pytest.raises(ValidationError):
        make(**{field: False})
