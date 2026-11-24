from decimal import Decimal, ROUND_HALF_EVEN
from enum import Enum


class EligibilitySignal(str, Enum):
    # str mixin is intentional: enables Pydantic/JSON serialisation without extra config
    ELIGIBLE = "ELIGIBLE"
    REQUIRES_REVIEW = "REQUIRES_REVIEW"
    NOT_ELIGIBLE = "NOT_ELIGIBLE"


class DebtRatioCalculator:
    """Income commitment ratio calculator using exact Decimal arithmetic."""

    @staticmethod
    def calculate(monthly_installment: Decimal, monthly_income: Decimal) -> tuple[Decimal, EligibilitySignal]:
        """
        Compute debt ratio and eligibility signal.

        debt_ratio = monthly_installment / monthly_income

        Thresholds (BR-06):
          ≤30%  → ELIGIBLE
          >30%–40% → REQUIRES_REVIEW
          >40%  → NOT_ELIGIBLE

        Args:
            monthly_installment: Total monthly installment, must be > 0, Decimal only
            monthly_income: Monthly income, must be > 0, Decimal only

        Returns:
            (ratio rounded to 4 decimal places ROUND_HALF_EVEN, EligibilitySignal)

        Raises:
            ValueError: if either input is float, non-Decimal, or not > 0
        """
        if isinstance(monthly_installment, float) or isinstance(monthly_income, float):
            raise ValueError("float inputs are not allowed; use Decimal to prevent precision loss")
        if not isinstance(monthly_installment, Decimal):
            raise ValueError(f"monthly_installment must be Decimal, got {type(monthly_installment).__name__}")
        if not isinstance(monthly_income, Decimal):
            raise ValueError(f"monthly_income must be Decimal, got {type(monthly_income).__name__}")
        if monthly_installment.is_nan() or monthly_installment.is_infinite():
            raise ValueError(f"monthly_installment must be a finite number, got {monthly_installment}")
        if monthly_income.is_nan() or monthly_income.is_infinite():
            raise ValueError(f"monthly_income must be a finite number, got {monthly_income}")
        if monthly_installment <= Decimal("0"):
            raise ValueError(f"monthly_installment must be > 0, got {monthly_installment}")
        if monthly_income <= Decimal("0"):
            raise ValueError(f"monthly_income must be > 0, got {monthly_income}")

        quantize_target = Decimal("0.0001")
        ratio = (monthly_installment / monthly_income).quantize(quantize_target, rounding=ROUND_HALF_EVEN)

        if ratio <= Decimal("0.3000"):
            signal = EligibilitySignal.ELIGIBLE
        elif ratio <= Decimal("0.4000"):
            signal = EligibilitySignal.REQUIRES_REVIEW
        else:
            signal = EligibilitySignal.NOT_ELIGIBLE

        return ratio, signal
