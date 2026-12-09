from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from financial_ai.domain.calculators.debt_ratio_calculator import (
    DebtRatioCalculator,
    EligibilitySignal,
)
from financial_ai.domain.calculators.installment_calculator import InstallmentCalculator
from financial_ai.domain.entities.credit_policy import CreditPolicy


class PreliminaryDecision(BaseModel):
    model_config = ConfigDict(frozen=True)

    signal: EligibilitySignal
    monthly_installment: Decimal
    debt_ratio: Decimal
    policy_id: UUID
    policy_version: str


class DecisionEngine:
    """Combines InstallmentCalculator, DebtRatioCalculator, and CreditPolicy into a preliminary credit decision.

    This is a deterministic domain-layer signal only. Final approval always requires a human step.
    The LLM must never be the source of ELIGIBLE or NOT_ELIGIBLE (BR-10, BR-11).
    """

    def evaluate(
        self,
        *,
        principal: Decimal,
        monthly_rate: Decimal,
        installment_count: int,
        monthly_income: Decimal,
        policy: CreditPolicy,
    ) -> PreliminaryDecision:
        """Compute a preliminary credit decision using policy-configurable thresholds.

        Args:
            principal: Loan amount (PV), must be > 0, Decimal only
            monthly_rate: Monthly interest rate (e.g. Decimal("0.02")), must be >= 0, Decimal only
            installment_count: Number of installments, must be >= 1
            monthly_income: Applicant's monthly income, must be > 0, Decimal only
            policy: Active CreditPolicy providing configurable eligibility thresholds

        Returns:
            PreliminaryDecision with signal, monthly_installment, debt_ratio, policy_id, policy_version

        Raises:
            ValueError: propagated from InstallmentCalculator or DebtRatioCalculator for invalid inputs
        """
        monthly_installment = InstallmentCalculator.calculate(principal, monthly_rate, installment_count)
        # Discard DebtRatioCalculator's hardcoded-threshold signal; DecisionEngine re-classifies
        # using policy-configurable thresholds below.
        ratio, _ = DebtRatioCalculator.calculate(monthly_installment, monthly_income)

        if ratio > policy.max_debt_ratio:
            signal = EligibilitySignal.NOT_ELIGIBLE
        elif policy.min_income_required is not None and monthly_income < policy.min_income_required:
            # Income below policy floor escalates to review even when ratio passes (BR-12)
            signal = EligibilitySignal.REQUIRES_REVIEW
        elif ratio > policy.review_debt_ratio_threshold:
            signal = EligibilitySignal.REQUIRES_REVIEW
        else:
            signal = EligibilitySignal.ELIGIBLE

        return PreliminaryDecision(
            signal=signal,
            monthly_installment=monthly_installment,
            debt_ratio=ratio,
            policy_id=policy.policy_id,
            policy_version=policy.version,
        )
