"""Unit tests for DecisionEngine (Story 3.4)."""
from decimal import Decimal
from uuid import uuid4

import pytest

from financial_ai.domain.calculators.debt_ratio_calculator import EligibilitySignal
from financial_ai.domain.entities.credit_policy import CreditPolicy
from financial_ai.domain.services.decision_engine import DecisionEngine, PreliminaryDecision


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture()
def standard_policy() -> CreditPolicy:
    """Standard policy: review_threshold=0.30, max=0.40, no income floor."""
    return CreditPolicy(
        version="v1",
        max_debt_ratio=Decimal("0.40"),
        review_debt_ratio_threshold=Decimal("0.30"),
    )


@pytest.fixture()
def policy_with_income_floor() -> CreditPolicy:
    """Policy with minimum income requirement of 2000."""
    return CreditPolicy(
        version="v2",
        max_debt_ratio=Decimal("0.40"),
        review_debt_ratio_threshold=Decimal("0.30"),
        min_income_required=Decimal("2000"),
    )


@pytest.fixture()
def custom_policy() -> CreditPolicy:
    """Policy with non-standard thresholds: review=0.25, max=0.50."""
    return CreditPolicy(
        version="v3",
        max_debt_ratio=Decimal("0.50"),
        review_debt_ratio_threshold=Decimal("0.25"),
    )


@pytest.fixture()
def engine() -> DecisionEngine:
    return DecisionEngine()


# ---------------------------------------------------------------------------
# Helper: zero-rate installment = pv / n (exact, no rounding surprises)
# pv=3000, n=10, i=0 => installment=300.0000
# ---------------------------------------------------------------------------

ZR_PV = Decimal("3000")
ZR_RATE = Decimal("0")
ZR_N = 10
# installment = 300.0000
# With standard_policy (review=0.30, max=0.40):
#   income=1000  -> ratio=0.3000 -> ELIGIBLE (≤ review)
#   income=999   -> ratio=0.3003 -> REQUIRES_REVIEW (> review, ≤ max)
#   income=750   -> ratio=0.4000 -> REQUIRES_REVIEW (≤ max, > review)
#   income=749   -> ratio=0.4005 -> NOT_ELIGIBLE (> max)
#   income=500   -> ratio=0.6000 -> NOT_ELIGIBLE


class TestDecisionEngineEligibleCases:
    def test_clear_eligible_well_below_review_threshold(self, engine: DecisionEngine, standard_policy: CreditPolicy) -> None:
        result = engine.evaluate(
            principal=ZR_PV,
            monthly_rate=ZR_RATE,
            installment_count=ZR_N,
            monthly_income=Decimal("2000"),  # ratio=0.1500
            policy=standard_policy,
        )
        assert result.signal == EligibilitySignal.ELIGIBLE
        assert result.debt_ratio == Decimal("0.1500")

    def test_eligible_at_review_threshold_exactly(self, engine: DecisionEngine, standard_policy: CreditPolicy) -> None:
        # income=1000 -> ratio=300/1000=0.3000 -> <= 0.30 -> ELIGIBLE
        result = engine.evaluate(
            principal=ZR_PV,
            monthly_rate=ZR_RATE,
            installment_count=ZR_N,
            monthly_income=Decimal("1000"),
            policy=standard_policy,
        )
        assert result.signal == EligibilitySignal.ELIGIBLE
        assert result.debt_ratio == Decimal("0.3000")

    def test_eligible_just_below_review_threshold(self, engine: DecisionEngine, standard_policy: CreditPolicy) -> None:
        # income=1001 -> ratio=300/1001≈0.2997 -> ELIGIBLE
        result = engine.evaluate(
            principal=ZR_PV,
            monthly_rate=ZR_RATE,
            installment_count=ZR_N,
            monthly_income=Decimal("1001"),
            policy=standard_policy,
        )
        assert result.signal == EligibilitySignal.ELIGIBLE
        assert result.debt_ratio == Decimal("0.2997")


class TestDecisionEngineRequiresReviewCases:
    def test_requires_review_just_above_review_threshold(self, engine: DecisionEngine, standard_policy: CreditPolicy) -> None:
        # income=999 -> ratio=300/999=0.3003 -> > 0.30, <= 0.40 -> REQUIRES_REVIEW
        result = engine.evaluate(
            principal=ZR_PV,
            monthly_rate=ZR_RATE,
            installment_count=ZR_N,
            monthly_income=Decimal("999"),
            policy=standard_policy,
        )
        assert result.signal == EligibilitySignal.REQUIRES_REVIEW
        assert result.debt_ratio == Decimal("0.3003")

    def test_requires_review_at_max_debt_ratio_exactly(self, engine: DecisionEngine, standard_policy: CreditPolicy) -> None:
        # income=750 -> ratio=300/750=0.4000 -> <= max (0.40) -> REQUIRES_REVIEW (not NOT_ELIGIBLE)
        result = engine.evaluate(
            principal=ZR_PV,
            monthly_rate=ZR_RATE,
            installment_count=ZR_N,
            monthly_income=Decimal("750"),
            policy=standard_policy,
        )
        assert result.signal == EligibilitySignal.REQUIRES_REVIEW
        assert result.debt_ratio == Decimal("0.4000")

    def test_requires_review_midway_between_thresholds(self, engine: DecisionEngine, standard_policy: CreditPolicy) -> None:
        # income=888 -> ratio=300/888=0.337837... -> 0.3378 -> REQUIRES_REVIEW
        result = engine.evaluate(
            principal=ZR_PV,
            monthly_rate=ZR_RATE,
            installment_count=ZR_N,
            monthly_income=Decimal("888"),
            policy=standard_policy,
        )
        assert result.signal == EligibilitySignal.REQUIRES_REVIEW
        assert result.debt_ratio == Decimal("0.3378")


class TestDecisionEngineNotEligibleCases:
    def test_not_eligible_just_above_max_debt_ratio(self, engine: DecisionEngine, standard_policy: CreditPolicy) -> None:
        # income=749 -> ratio=300/749≈0.4005 -> > 0.40 -> NOT_ELIGIBLE
        result = engine.evaluate(
            principal=ZR_PV,
            monthly_rate=ZR_RATE,
            installment_count=ZR_N,
            monthly_income=Decimal("749"),
            policy=standard_policy,
        )
        assert result.signal == EligibilitySignal.NOT_ELIGIBLE

    def test_not_eligible_high_ratio(self, engine: DecisionEngine, standard_policy: CreditPolicy) -> None:
        # income=500 -> ratio=300/500=0.6000 -> NOT_ELIGIBLE
        result = engine.evaluate(
            principal=ZR_PV,
            monthly_rate=ZR_RATE,
            installment_count=ZR_N,
            monthly_income=Decimal("500"),
            policy=standard_policy,
        )
        assert result.signal == EligibilitySignal.NOT_ELIGIBLE
        assert result.debt_ratio == Decimal("0.6000")

    def test_not_eligible_dominates_over_income_floor(self, engine: DecisionEngine, policy_with_income_floor: CreditPolicy) -> None:
        # income=300 < min_income_required=2000 AND ratio=300/300=1.0 > max -> NOT_ELIGIBLE dominates
        result = engine.evaluate(
            principal=ZR_PV,
            monthly_rate=ZR_RATE,
            installment_count=ZR_N,
            monthly_income=Decimal("300"),
            policy=policy_with_income_floor,
        )
        assert result.signal == EligibilitySignal.NOT_ELIGIBLE


class TestDecisionEngineIncomeFloor:
    def test_requires_review_when_income_below_floor_despite_eligible_ratio(
        self, engine: DecisionEngine, policy_with_income_floor: CreditPolicy
    ) -> None:
        # pv=500, n=10, i=0 -> installment=50
        # income=1500 < min_income_required=2000, ratio=50/1500=0.0333 (would be ELIGIBLE)
        # income floor triggers REQUIRES_REVIEW
        result = engine.evaluate(
            principal=Decimal("500"),
            monthly_rate=ZR_RATE,
            installment_count=ZR_N,
            monthly_income=Decimal("1500"),
            policy=policy_with_income_floor,
        )
        assert result.signal == EligibilitySignal.REQUIRES_REVIEW

    def test_eligible_when_income_above_floor_and_good_ratio(
        self, engine: DecisionEngine, policy_with_income_floor: CreditPolicy
    ) -> None:
        # income=5000 > min_income_required=2000, installment=300, ratio=0.0600 -> ELIGIBLE
        result = engine.evaluate(
            principal=ZR_PV,
            monthly_rate=ZR_RATE,
            installment_count=ZR_N,
            monthly_income=Decimal("5000"),
            policy=policy_with_income_floor,
        )
        assert result.signal == EligibilitySignal.ELIGIBLE

    def test_requires_review_income_at_floor_exactly(
        self, engine: DecisionEngine, policy_with_income_floor: CreditPolicy
    ) -> None:
        # income=2000 == min_income_required=2000 (not below), ratio=300/2000=0.1500 -> ELIGIBLE
        result = engine.evaluate(
            principal=ZR_PV,
            monthly_rate=ZR_RATE,
            installment_count=ZR_N,
            monthly_income=Decimal("2000"),
            policy=policy_with_income_floor,
        )
        assert result.signal == EligibilitySignal.ELIGIBLE

    def test_no_income_floor_check_when_min_income_required_is_none(
        self, engine: DecisionEngine, standard_policy: CreditPolicy
    ) -> None:
        # standard_policy has no min_income_required; low income still resolves via ratio
        # income=1000, ratio=0.3000 -> ELIGIBLE
        assert standard_policy.min_income_required is None
        result = engine.evaluate(
            principal=ZR_PV,
            monthly_rate=ZR_RATE,
            installment_count=ZR_N,
            monthly_income=Decimal("1000"),
            policy=standard_policy,
        )
        assert result.signal == EligibilitySignal.ELIGIBLE

    def test_requires_review_income_below_floor_with_ratio_in_requires_review_band(
        self, engine: DecisionEngine, policy_with_income_floor: CreditPolicy
    ) -> None:
        # income=900 < min_income_required=2000; ratio=300/900=0.3333 is already in REQUIRES_REVIEW band
        # Both income-floor and ratio branches produce REQUIRES_REVIEW; income floor is evaluated first
        result = engine.evaluate(
            principal=ZR_PV,
            monthly_rate=ZR_RATE,
            installment_count=ZR_N,
            monthly_income=Decimal("900"),
            policy=policy_with_income_floor,
        )
        assert result.signal == EligibilitySignal.REQUIRES_REVIEW
        assert result.debt_ratio == Decimal("0.3333")


class TestDecisionEngineReturnValue:
    def test_preliminary_decision_records_policy_id_and_version(
        self, engine: DecisionEngine, standard_policy: CreditPolicy
    ) -> None:
        result = engine.evaluate(
            principal=ZR_PV,
            monthly_rate=ZR_RATE,
            installment_count=ZR_N,
            monthly_income=Decimal("2000"),
            policy=standard_policy,
        )
        assert result.policy_id == standard_policy.policy_id
        assert result.policy_version == standard_policy.version

    def test_preliminary_decision_records_monthly_installment(
        self, engine: DecisionEngine, standard_policy: CreditPolicy
    ) -> None:
        result = engine.evaluate(
            principal=ZR_PV,
            monthly_rate=ZR_RATE,
            installment_count=ZR_N,
            monthly_income=Decimal("2000"),
            policy=standard_policy,
        )
        # zero-rate: installment = 3000/10 = 300.0000
        assert result.monthly_installment == Decimal("300.0000")

    def test_preliminary_decision_is_frozen(
        self, engine: DecisionEngine, standard_policy: CreditPolicy
    ) -> None:
        from pydantic import ValidationError

        result = engine.evaluate(
            principal=ZR_PV,
            monthly_rate=ZR_RATE,
            installment_count=ZR_N,
            monthly_income=Decimal("2000"),
            policy=standard_policy,
        )
        with pytest.raises(ValidationError):
            result.signal = EligibilitySignal.NOT_ELIGIBLE  # type: ignore[misc]

    def test_preliminary_decision_is_preliminary_decision_instance(
        self, engine: DecisionEngine, standard_policy: CreditPolicy
    ) -> None:
        result = engine.evaluate(
            principal=ZR_PV,
            monthly_rate=ZR_RATE,
            installment_count=ZR_N,
            monthly_income=Decimal("2000"),
            policy=standard_policy,
        )
        assert isinstance(result, PreliminaryDecision)


class TestDecisionEngineNonZeroRate:
    def test_eligible_with_nonzero_rate_n1(self, engine: DecisionEngine, standard_policy: CreditPolicy) -> None:
        # pv=1000, i=0.01, n=1: installment=1000*(1+0.01)=1010.0000, income=10000 -> ratio=0.1010 -> ELIGIBLE
        result = engine.evaluate(
            principal=Decimal("1000"),
            monthly_rate=Decimal("0.01"),
            installment_count=1,
            monthly_income=Decimal("10000"),
            policy=standard_policy,
        )
        assert result.signal == EligibilitySignal.ELIGIBLE
        assert result.monthly_installment == Decimal("1010.0000")
        assert result.debt_ratio == Decimal("0.1010")

    def test_eligible_with_nonzero_rate_n2_exercises_full_amortization(
        self, engine: DecisionEngine, standard_policy: CreditPolicy
    ) -> None:
        # pv=1000, i=0.01, n=2: PMT=1000*0.01*1.0201/(1.0201-1)=10.201/0.0201=507.512...=507.5124
        # income=5000 -> ratio=507.5124/5000=0.10150...=0.1015 -> ELIGIBLE
        result = engine.evaluate(
            principal=Decimal("1000"),
            monthly_rate=Decimal("0.01"),
            installment_count=2,
            monthly_income=Decimal("5000"),
            policy=standard_policy,
        )
        assert result.signal == EligibilitySignal.ELIGIBLE
        assert result.monthly_installment == Decimal("507.5124")
        assert result.debt_ratio == Decimal("0.1015")


class TestDecisionEngineCustomPolicyThresholds:
    def test_custom_policy_review_threshold_used_instead_of_hardcoded(
        self, engine: DecisionEngine, custom_policy: CreditPolicy
    ) -> None:
        # custom_policy: review=0.25, max=0.50
        # income=1000, installment=300: ratio=0.3000
        # Standard hardcoded would give ELIGIBLE (≤0.30), custom policy gives REQUIRES_REVIEW (>0.25)
        result = engine.evaluate(
            principal=ZR_PV,
            monthly_rate=ZR_RATE,
            installment_count=ZR_N,
            monthly_income=Decimal("1000"),
            policy=custom_policy,
        )
        assert result.signal == EligibilitySignal.REQUIRES_REVIEW

    def test_custom_policy_max_threshold_not_eligible(
        self, engine: DecisionEngine, custom_policy: CreditPolicy
    ) -> None:
        # custom_policy max=0.50; income=590 -> ratio=300/590=0.5085 > 0.50 -> NOT_ELIGIBLE
        result = engine.evaluate(
            principal=ZR_PV,
            monthly_rate=ZR_RATE,
            installment_count=ZR_N,
            monthly_income=Decimal("590"),
            policy=custom_policy,
        )
        assert result.signal == EligibilitySignal.NOT_ELIGIBLE

    def test_custom_policy_at_max_threshold_boundary(
        self, engine: DecisionEngine, custom_policy: CreditPolicy
    ) -> None:
        # custom_policy max=0.50; income=600 -> ratio=300/600=0.5000 <= max -> REQUIRES_REVIEW
        result = engine.evaluate(
            principal=ZR_PV,
            monthly_rate=ZR_RATE,
            installment_count=ZR_N,
            monthly_income=Decimal("600"),
            policy=custom_policy,
        )
        assert result.signal == EligibilitySignal.REQUIRES_REVIEW
        assert result.debt_ratio == Decimal("0.5000")


class TestDecisionEngineInputValidation:
    def test_float_principal_raises_value_error(
        self, engine: DecisionEngine, standard_policy: CreditPolicy
    ) -> None:
        with pytest.raises(ValueError, match="float"):
            engine.evaluate(
                principal=3000.0,  # type: ignore[arg-type]
                monthly_rate=ZR_RATE,
                installment_count=ZR_N,
                monthly_income=Decimal("2000"),
                policy=standard_policy,
            )

    def test_float_rate_raises_value_error(
        self, engine: DecisionEngine, standard_policy: CreditPolicy
    ) -> None:
        with pytest.raises(ValueError, match="float"):
            engine.evaluate(
                principal=ZR_PV,
                monthly_rate=0.01,  # type: ignore[arg-type]
                installment_count=ZR_N,
                monthly_income=Decimal("2000"),
                policy=standard_policy,
            )

    def test_float_income_raises_value_error(
        self, engine: DecisionEngine, standard_policy: CreditPolicy
    ) -> None:
        with pytest.raises(ValueError, match="float"):
            engine.evaluate(
                principal=ZR_PV,
                monthly_rate=ZR_RATE,
                installment_count=ZR_N,
                monthly_income=2000.0,  # type: ignore[arg-type]
                policy=standard_policy,
            )

    def test_zero_principal_raises_value_error(
        self, engine: DecisionEngine, standard_policy: CreditPolicy
    ) -> None:
        with pytest.raises(ValueError):
            engine.evaluate(
                principal=Decimal("0"),
                monthly_rate=ZR_RATE,
                installment_count=ZR_N,
                monthly_income=Decimal("2000"),
                policy=standard_policy,
            )

    def test_zero_income_raises_value_error(
        self, engine: DecisionEngine, standard_policy: CreditPolicy
    ) -> None:
        with pytest.raises(ValueError):
            engine.evaluate(
                principal=ZR_PV,
                monthly_rate=ZR_RATE,
                installment_count=ZR_N,
                monthly_income=Decimal("0"),
                policy=standard_policy,
            )

    def test_negative_principal_raises_value_error(
        self, engine: DecisionEngine, standard_policy: CreditPolicy
    ) -> None:
        with pytest.raises(ValueError):
            engine.evaluate(
                principal=Decimal("-1000"),
                monthly_rate=ZR_RATE,
                installment_count=ZR_N,
                monthly_income=Decimal("2000"),
                policy=standard_policy,
            )

    def test_zero_installment_count_raises_value_error(
        self, engine: DecisionEngine, standard_policy: CreditPolicy
    ) -> None:
        with pytest.raises(ValueError):
            engine.evaluate(
                principal=ZR_PV,
                monthly_rate=ZR_RATE,
                installment_count=0,
                monthly_income=Decimal("2000"),
                policy=standard_policy,
            )

    def test_negative_rate_raises_value_error(
        self, engine: DecisionEngine, standard_policy: CreditPolicy
    ) -> None:
        with pytest.raises(ValueError):
            engine.evaluate(
                principal=ZR_PV,
                monthly_rate=Decimal("-0.01"),
                installment_count=ZR_N,
                monthly_income=Decimal("2000"),
                policy=standard_policy,
            )
