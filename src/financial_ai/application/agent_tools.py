from decimal import Decimal

from langchain_core.tools import tool

from financial_ai.domain.calculators.debt_ratio_calculator import DebtRatioCalculator
from financial_ai.domain.calculators.installment_calculator import InstallmentCalculator
from financial_ai.domain.entities.credit_policy import CreditPolicy
from financial_ai.domain.entities.proposal import CreditProposal
from financial_ai.domain.services.decision_engine import DecisionEngine


def create_agent_tools(policy: CreditPolicy) -> list:
    """Return the four @tool functions the LangGraph credit-analysis agent may call.

    All tools are read-only and deterministic: no DB writes, no external I/O.
    The LLM uses these to INFORM its recommendation; it must never be the sole
    source of an ELIGIBLE or NOT_ELIGIBLE decision (BR-10, BR-11).
    """

    @tool
    def calculate_installment(
        principal: str,
        monthly_rate: str,
        num_installments: int,
    ) -> str:
        """Calculate monthly installment (Price formula).

        Args:
            principal: Loan amount in BRL as a decimal string, e.g. "10000.00".
            monthly_rate: Monthly interest rate as a decimal fraction string,
                e.g. "0.02" for 2 %/month. Must be > 0 and < 1.
            num_installments: Number of monthly instalments, >= 1.

        Returns:
            Monthly instalment amount as a decimal string rounded to 4 places.
        """
        result = InstallmentCalculator.calculate(
            Decimal(principal), Decimal(monthly_rate), num_installments
        )
        return str(result)

    @tool
    def calculate_debt_ratio(
        existing_monthly_debt: str,
        new_installment: str,
        monthly_income: str,
    ) -> str:
        """Calculate income-commitment ratio and preliminary eligibility signal.

        Args:
            existing_monthly_debt: Applicant's current total monthly debt
                commitment in BRL as a decimal string, e.g. "500.00".
            new_installment: Proposed new monthly instalment in BRL as a
                decimal string, e.g. "300.00".
            monthly_income: Applicant's net monthly income in BRL as a decimal
                string, e.g. "3000.00".

        Returns:
            JSON string with "ratio" (4 decimal places) and "signal"
            (ELIGIBLE | REQUIRES_REVIEW | NOT_ELIGIBLE).
        """
        total = Decimal(existing_monthly_debt) + Decimal(new_installment)
        ratio, signal = DebtRatioCalculator.calculate(total, Decimal(monthly_income))
        return f'{{"ratio": "{ratio}", "signal": "{signal.value}"}}'

    @tool
    def get_credit_policy() -> str:
        """Return the active credit policy thresholds as JSON.

        Returns:
            JSON string representing the CreditPolicy in use for this analysis,
            including max_debt_ratio, review_debt_ratio_threshold, and
            min_income_required (if set).
        """
        return policy.model_dump_json()

    @tool
    def evaluate_preliminary_decision(proposal_json: str) -> str:
        """Run the DecisionEngine and return the preliminary eligibility signal.

        This is a deterministic domain-layer result, NOT an LLM opinion.
        Use the output to inform your recommendation, but the final decision
        always requires a human review step.

        Args:
            proposal_json: Full CreditProposal serialised as JSON
                (as produced by CreditProposal.model_dump_json()).

        Returns:
            JSON string representing a PreliminaryDecision with fields:
            signal (ELIGIBLE | REQUIRES_REVIEW | NOT_ELIGIBLE),
            monthly_installment, debt_ratio, policy_id, policy_version.
        """
        proposal = CreditProposal.model_validate_json(proposal_json)
        engine = DecisionEngine()
        decision = engine.evaluate(
            principal=proposal.requested_amount,
            monthly_rate=proposal.monthly_interest_rate,
            installment_count=proposal.num_installments,
            monthly_income=proposal.net_monthly_income,
            policy=policy,
        )
        return decision.model_dump_json()

    return [
        calculate_installment,
        calculate_debt_ratio,
        get_credit_policy,
        evaluate_preliminary_decision,
    ]
