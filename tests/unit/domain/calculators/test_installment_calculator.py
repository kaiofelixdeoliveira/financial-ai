"""Unit tests for InstallmentCalculator (Price formula)."""
import pytest
from decimal import Decimal

from financial_ai.domain.calculators import InstallmentCalculator


class TestInstallmentCalculatorHappyPath:
    def test_standard_price_formula_reference_value(self):
        """PV=10000, i=0.02, n=12 — verified against standard financial calculator.

        PMT = 10000 * [0.02 * (1.02)^12] / [(1.02)^12 - 1]
            = 10000 * 0.02536... / 0.26824... ≈ 945.5960
        """
        result = InstallmentCalculator.calculate(
            Decimal("10000.00"), Decimal("0.02"), 12
        )
        assert isinstance(result, Decimal)
        assert result == Decimal("945.5960")

    def test_zero_rate_returns_pv_divided_by_n(self):
        result = InstallmentCalculator.calculate(
            Decimal("10000.00"), Decimal("0.00"), 12
        )
        assert result == Decimal("833.3333")

    def test_single_installment_equals_pv_times_one_plus_i(self):
        result = InstallmentCalculator.calculate(
            Decimal("5000.00"), Decimal("0.02"), 1
        )
        assert result == Decimal("5100.0000")

    def test_large_principal(self):
        result = InstallmentCalculator.calculate(
            Decimal("1000000.00"), Decimal("0.01"), 360
        )
        assert isinstance(result, Decimal)
        assert result > Decimal("0")
        # Verify it is reasonably in range (standard 30-year at 1%/month ≈ 10286)
        assert Decimal("10000") < result < Decimal("11000")

    def test_very_small_rate(self):
        result = InstallmentCalculator.calculate(
            Decimal("1000.00"), Decimal("0.0001"), 12
        )
        assert isinstance(result, Decimal)
        # Very small rate → PMT ≈ PV/n = 83.33
        assert Decimal("83") < result < Decimal("84")

    def test_result_is_decimal_rounded_to_4_places(self):
        result = InstallmentCalculator.calculate(
            Decimal("7777.77"), Decimal("0.015"), 24
        )
        assert isinstance(result, Decimal)
        # Verify exactly 4 decimal places
        assert result == result.quantize(Decimal("0.0001"))

    def test_zero_rate_exact_division_with_rounding(self):
        """PV=1000, i=0, n=3 → 333.3333 (ROUND_HALF_EVEN)."""
        result = InstallmentCalculator.calculate(
            Decimal("1000.00"), Decimal("0"), 3
        )
        assert result == Decimal("333.3333")


class TestInstallmentCalculatorEdgeCases:
    def test_n_equals_1_with_zero_rate(self):
        result = InstallmentCalculator.calculate(
            Decimal("500.00"), Decimal("0"), 1
        )
        assert result == Decimal("500.0000")

    def test_very_high_interest_rate(self):
        """Rate close to 1 (100%/month) should still compute."""
        result = InstallmentCalculator.calculate(
            Decimal("1000.00"), Decimal("0.99"), 6
        )
        assert isinstance(result, Decimal)
        assert result > Decimal("1000")

    def test_large_n(self):
        result = InstallmentCalculator.calculate(
            Decimal("500000.00"), Decimal("0.005"), 480
        )
        assert isinstance(result, Decimal)
        assert result > Decimal("0")


class TestInstallmentCalculatorValidation:
    def test_float_pv_raises_value_error(self):
        with pytest.raises(ValueError, match="float"):
            InstallmentCalculator.calculate(1000.0, Decimal("0.02"), 12)  # type: ignore[arg-type]

    def test_float_rate_raises_value_error(self):
        with pytest.raises(ValueError, match="float"):
            InstallmentCalculator.calculate(Decimal("1000.00"), 0.02, 12)  # type: ignore[arg-type]

    def test_negative_pv_raises_value_error(self):
        with pytest.raises(ValueError, match="pv must be > 0"):
            InstallmentCalculator.calculate(Decimal("-1.00"), Decimal("0.02"), 12)

    def test_zero_pv_raises_value_error(self):
        with pytest.raises(ValueError, match="pv must be > 0"):
            InstallmentCalculator.calculate(Decimal("0"), Decimal("0.02"), 12)

    def test_negative_rate_raises_value_error(self):
        with pytest.raises(ValueError, match="i must be >= 0"):
            InstallmentCalculator.calculate(Decimal("1000.00"), Decimal("-0.01"), 12)

    def test_zero_n_raises_value_error(self):
        with pytest.raises(ValueError, match="n must be an integer >= 1"):
            InstallmentCalculator.calculate(Decimal("1000.00"), Decimal("0.02"), 0)

    def test_negative_n_raises_value_error(self):
        with pytest.raises(ValueError, match="n must be an integer >= 1"):
            InstallmentCalculator.calculate(Decimal("1000.00"), Decimal("0.02"), -1)

    def test_string_pv_raises_value_error(self):
        with pytest.raises(ValueError):
            InstallmentCalculator.calculate("1000.00", Decimal("0.02"), 12)  # type: ignore[arg-type]

    def test_string_rate_raises_value_error(self):
        with pytest.raises(ValueError):
            InstallmentCalculator.calculate(Decimal("1000.00"), "0.02", 12)  # type: ignore[arg-type]

    def test_float_n_raises_value_error(self):
        with pytest.raises(ValueError, match="n must be an integer >= 1"):
            InstallmentCalculator.calculate(Decimal("1000.00"), Decimal("0.02"), 12.0)  # type: ignore[arg-type]
