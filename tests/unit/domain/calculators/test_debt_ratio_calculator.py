"""Unit tests for DebtRatioCalculator and EligibilitySignal."""
import pytest
from decimal import Decimal

from financial_ai.domain.calculators import DebtRatioCalculator, EligibilitySignal


class TestDebtRatioCalculatorEligible:
    def test_well_below_30_percent(self):
        ratio, signal = DebtRatioCalculator.calculate(
            Decimal("2000"), Decimal("10000")
        )
        assert ratio == Decimal("0.2000")
        assert signal == EligibilitySignal.ELIGIBLE

    def test_exactly_30_percent_is_eligible(self):
        """Boundary: exactly 30% → ELIGIBLE (BR-06: ≤30%)."""
        ratio, signal = DebtRatioCalculator.calculate(
            Decimal("3000"), Decimal("10000")
        )
        assert ratio == Decimal("0.3000")
        assert signal == EligibilitySignal.ELIGIBLE

    def test_small_ratio(self):
        ratio, signal = DebtRatioCalculator.calculate(
            Decimal("500"), Decimal("10000")
        )
        assert ratio == Decimal("0.0500")
        assert signal == EligibilitySignal.ELIGIBLE


class TestDebtRatioCalculatorRequiresReview:
    def test_just_above_30_percent(self):
        """Boundary: 0.3001 → REQUIRES_REVIEW."""
        ratio, signal = DebtRatioCalculator.calculate(
            Decimal("3001"), Decimal("10000")
        )
        assert ratio == Decimal("0.3001")
        assert signal == EligibilitySignal.REQUIRES_REVIEW

    def test_exactly_40_percent_is_requires_review(self):
        """Boundary: exactly 40% → REQUIRES_REVIEW (BR-06: >30% and ≤40%)."""
        ratio, signal = DebtRatioCalculator.calculate(
            Decimal("4000"), Decimal("10000")
        )
        assert ratio == Decimal("0.4000")
        assert signal == EligibilitySignal.REQUIRES_REVIEW

    def test_midpoint_35_percent(self):
        ratio, signal = DebtRatioCalculator.calculate(
            Decimal("3500"), Decimal("10000")
        )
        assert ratio == Decimal("0.3500")
        assert signal == EligibilitySignal.REQUIRES_REVIEW


class TestDebtRatioCalculatorNotEligible:
    def test_just_above_40_percent(self):
        """Boundary: 0.4001 → NOT_ELIGIBLE."""
        ratio, signal = DebtRatioCalculator.calculate(
            Decimal("4001"), Decimal("10000")
        )
        assert ratio == Decimal("0.4001")
        assert signal == EligibilitySignal.NOT_ELIGIBLE

    def test_high_ratio(self):
        ratio, signal = DebtRatioCalculator.calculate(
            Decimal("6000"), Decimal("10000")
        )
        assert ratio == Decimal("0.6000")
        assert signal == EligibilitySignal.NOT_ELIGIBLE

    def test_installment_exceeds_income(self):
        ratio, signal = DebtRatioCalculator.calculate(
            Decimal("12000"), Decimal("10000")
        )
        assert ratio == Decimal("1.2000")
        assert signal == EligibilitySignal.NOT_ELIGIBLE


class TestDebtRatioCalculatorRounding:
    def test_ratio_rounded_to_4_decimal_places(self):
        """1/3 ≈ 0.3333 (ROUND_HALF_EVEN)."""
        ratio, signal = DebtRatioCalculator.calculate(
            Decimal("1"), Decimal("3")
        )
        assert ratio == Decimal("0.3333")
        assert signal == EligibilitySignal.REQUIRES_REVIEW

    def test_result_is_decimal_with_4_places(self):
        ratio, signal = DebtRatioCalculator.calculate(
            Decimal("2500"), Decimal("10000")
        )
        assert isinstance(ratio, Decimal)
        assert ratio == ratio.quantize(Decimal("0.0001"))

    def test_round_half_even_applied(self):
        """2/3 ≈ 0.6667 (ROUND_HALF_EVEN rounds 5 to even)."""
        ratio, _ = DebtRatioCalculator.calculate(
            Decimal("2"), Decimal("3")
        )
        assert ratio == Decimal("0.6667")


class TestDebtRatioCalculatorReturnType:
    def test_returns_tuple(self):
        result = DebtRatioCalculator.calculate(
            Decimal("2000"), Decimal("10000")
        )
        assert isinstance(result, tuple)
        assert len(result) == 2

    def test_first_element_is_decimal(self):
        ratio, _ = DebtRatioCalculator.calculate(
            Decimal("2000"), Decimal("10000")
        )
        assert isinstance(ratio, Decimal)

    def test_second_element_is_eligibility_signal(self):
        _, signal = DebtRatioCalculator.calculate(
            Decimal("2000"), Decimal("10000")
        )
        assert isinstance(signal, EligibilitySignal)


class TestDebtRatioCalculatorRoundingBoundary:
    def test_raw_ratio_rounds_to_30_percent_is_eligible(self):
        """3000.04/10000 = 0.300004 → rounds to 0.3000 → ELIGIBLE."""
        ratio, signal = DebtRatioCalculator.calculate(
            Decimal("300004"), Decimal("1000000")
        )
        assert ratio == Decimal("0.3000")
        assert signal == EligibilitySignal.ELIGIBLE

    def test_raw_ratio_rounds_to_3001_is_requires_review(self):
        """300051/1000000 = 0.300051 → rounds to 0.3001 → REQUIRES_REVIEW."""
        ratio, signal = DebtRatioCalculator.calculate(
            Decimal("300051"), Decimal("1000000")
        )
        assert ratio == Decimal("0.3001")
        assert signal == EligibilitySignal.REQUIRES_REVIEW

    def test_raw_ratio_rounds_to_40_percent_is_requires_review(self):
        """400004/1000000 = 0.400004 → rounds to 0.4000 → REQUIRES_REVIEW."""
        ratio, signal = DebtRatioCalculator.calculate(
            Decimal("400004"), Decimal("1000000")
        )
        assert ratio == Decimal("0.4000")
        assert signal == EligibilitySignal.REQUIRES_REVIEW

    def test_raw_ratio_rounds_to_4001_is_not_eligible(self):
        """400051/1000000 = 0.400051 → rounds to 0.4001 → NOT_ELIGIBLE."""
        ratio, signal = DebtRatioCalculator.calculate(
            Decimal("400051"), Decimal("1000000")
        )
        assert ratio == Decimal("0.4001")
        assert signal == EligibilitySignal.NOT_ELIGIBLE


class TestDebtRatioCalculatorValidation:
    def test_float_installment_raises_value_error(self):
        with pytest.raises(ValueError, match="float"):
            DebtRatioCalculator.calculate(2000.0, Decimal("10000"))  # type: ignore[arg-type]

    def test_float_income_raises_value_error(self):
        with pytest.raises(ValueError, match="float"):
            DebtRatioCalculator.calculate(Decimal("2000"), 10000.0)  # type: ignore[arg-type]

    def test_zero_installment_raises_value_error(self):
        with pytest.raises(ValueError, match="monthly_installment must be > 0"):
            DebtRatioCalculator.calculate(Decimal("0"), Decimal("10000"))

    def test_negative_installment_raises_value_error(self):
        with pytest.raises(ValueError, match="monthly_installment must be > 0"):
            DebtRatioCalculator.calculate(Decimal("-100"), Decimal("10000"))

    def test_zero_income_raises_value_error(self):
        with pytest.raises(ValueError, match="monthly_income must be > 0"):
            DebtRatioCalculator.calculate(Decimal("2000"), Decimal("0"))

    def test_negative_income_raises_value_error(self):
        with pytest.raises(ValueError, match="monthly_income must be > 0"):
            DebtRatioCalculator.calculate(Decimal("2000"), Decimal("-100"))

    def test_string_installment_raises_value_error(self):
        with pytest.raises(ValueError):
            DebtRatioCalculator.calculate("2000", Decimal("10000"))  # type: ignore[arg-type]

    def test_string_income_raises_value_error(self):
        with pytest.raises(ValueError):
            DebtRatioCalculator.calculate(Decimal("2000"), "10000")  # type: ignore[arg-type]

    def test_int_installment_raises_value_error(self):
        with pytest.raises(ValueError):
            DebtRatioCalculator.calculate(2000, Decimal("10000"))  # type: ignore[arg-type]

    def test_int_income_raises_value_error(self):
        with pytest.raises(ValueError):
            DebtRatioCalculator.calculate(Decimal("2000"), 10000)  # type: ignore[arg-type]

    def test_both_float_raises_value_error(self):
        with pytest.raises(ValueError, match="float"):
            DebtRatioCalculator.calculate(2000.0, 10000.0)  # type: ignore[arg-type]

    def test_nan_installment_raises_value_error(self):
        with pytest.raises(ValueError, match="finite"):
            DebtRatioCalculator.calculate(Decimal("NaN"), Decimal("10000"))

    def test_nan_income_raises_value_error(self):
        with pytest.raises(ValueError, match="finite"):
            DebtRatioCalculator.calculate(Decimal("2000"), Decimal("NaN"))

    def test_infinity_installment_raises_value_error(self):
        with pytest.raises(ValueError, match="finite"):
            DebtRatioCalculator.calculate(Decimal("Infinity"), Decimal("10000"))

    def test_infinity_income_raises_value_error(self):
        with pytest.raises(ValueError, match="finite"):
            DebtRatioCalculator.calculate(Decimal("2000"), Decimal("Infinity"))


class TestEligibilitySignalEnum:
    def test_eligible_value(self):
        assert EligibilitySignal.ELIGIBLE.value == "ELIGIBLE"

    def test_requires_review_value(self):
        assert EligibilitySignal.REQUIRES_REVIEW.value == "REQUIRES_REVIEW"

    def test_not_eligible_value(self):
        assert EligibilitySignal.NOT_ELIGIBLE.value == "NOT_ELIGIBLE"

    def test_all_three_signals_exist(self):
        signals = {s.value for s in EligibilitySignal}
        assert signals == {"ELIGIBLE", "REQUIRES_REVIEW", "NOT_ELIGIBLE"}
