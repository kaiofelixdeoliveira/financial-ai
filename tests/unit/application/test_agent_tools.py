"""Unit tests for application/agent_tools.py (Story 3.6)."""
import json
from decimal import Decimal

import pytest

from financial_ai.application.agent_tools import create_agent_tools
from financial_ai.domain.calculators.debt_ratio_calculator import (
    DebtRatioCalculator,
    EligibilitySignal,
)
from financial_ai.domain.calculators.installment_calculator import InstallmentCalculator
from financial_ai.domain.entities.credit_policy import CreditPolicy
from financial_ai.domain.entities.proposal import CreditProposal
from financial_ai.domain.services.decision_engine import PreliminaryDecision


# ---------------------------------------------------------------------------
# Shared fixtures
# ---------------------------------------------------------------------------


@pytest.fixture()
def policy() -> CreditPolicy:
    return CreditPolicy(
        version="v1",
        max_debt_ratio=Decimal("0.40"),
        review_debt_ratio_threshold=Decimal("0.30"),
    )


@pytest.fixture()
def tools(policy: CreditPolicy) -> list:
    return create_agent_tools(policy)


@pytest.fixture()
def tool_map(tools: list) -> dict:
    return {t.name: t for t in tools}


# ---------------------------------------------------------------------------
# create_agent_tools: structure
# ---------------------------------------------------------------------------


class TestCreateAgentToolsStructure:
    def test_returns_four_tools(self, tools: list) -> None:
        assert len(tools) == 4

    def test_tool_names(self, tool_map: dict) -> None:
        expected = {
            "calculate_installment",
            "calculate_debt_ratio",
            "get_credit_policy",
            "evaluate_preliminary_decision",
        }
        assert set(tool_map.keys()) == expected

    def test_all_tools_have_invoke(self, tools: list) -> None:
        for t in tools:
            assert hasattr(t, "invoke") and callable(t.invoke)


# ---------------------------------------------------------------------------
# calculate_installment
# ---------------------------------------------------------------------------


class TestCalculateInstallment:
    def test_happy_path_matches_domain(self, tool_map: dict) -> None:
        pv, rate, n = Decimal("10000"), Decimal("0.02"), 12
        expected = InstallmentCalculator.calculate(pv, rate, n)
        result = tool_map["calculate_installment"].invoke(
            {"principal": "10000", "monthly_rate": "0.02", "num_installments": 12}
        )
        assert Decimal(result) == expected

    def test_zero_rate_special_case(self, tool_map: dict) -> None:
        expected = InstallmentCalculator.calculate(Decimal("1200"), Decimal("0"), 12)
        result = tool_map["calculate_installment"].invoke(
            {"principal": "1200", "monthly_rate": "0", "num_installments": 12}
        )
        assert Decimal(result) == expected

    def test_raises_on_invalid_decimal_string(self, tool_map: dict) -> None:
        with pytest.raises((ValueError, Exception)):
            tool_map["calculate_installment"].invoke(
                {"principal": "not_a_number", "monthly_rate": "0.02", "num_installments": 12}
            )

    def test_raises_on_negative_rate(self, tool_map: dict) -> None:
        with pytest.raises((ValueError, Exception)):
            tool_map["calculate_installment"].invoke(
                {"principal": "10000", "monthly_rate": "-0.01", "num_installments": 12}
            )

    def test_raises_on_zero_principal(self, tool_map: dict) -> None:
        with pytest.raises((ValueError, Exception)):
            tool_map["calculate_installment"].invoke(
                {"principal": "0", "monthly_rate": "0.02", "num_installments": 12}
            )


# ---------------------------------------------------------------------------
# calculate_debt_ratio
# ---------------------------------------------------------------------------


class TestCalculateDebtRatio:
    def test_eligible_case(self, tool_map: dict) -> None:
        # total = 500 + 300 = 800; ratio = 800/4000 = 0.20 → ELIGIBLE
        result_json = tool_map["calculate_debt_ratio"].invoke(
            {
                "existing_monthly_debt": "500",
                "new_installment": "300",
                "monthly_income": "4000",
            }
        )
        data = json.loads(result_json)
        assert Decimal(data["ratio"]) == Decimal("0.2000")
        assert data["signal"] == EligibilitySignal.ELIGIBLE.value

    def test_requires_review_case(self, tool_map: dict) -> None:
        # total = 500 + 800 = 1300; ratio = 1300/4000 = 0.325 → REQUIRES_REVIEW
        result_json = tool_map["calculate_debt_ratio"].invoke(
            {
                "existing_monthly_debt": "500",
                "new_installment": "800",
                "monthly_income": "4000",
            }
        )
        data = json.loads(result_json)
        assert Decimal(data["ratio"]) == Decimal("0.3250")
        assert data["signal"] == EligibilitySignal.REQUIRES_REVIEW.value

    def test_not_eligible_case(self, tool_map: dict) -> None:
        # total = 500 + 2000 = 2500; ratio = 2500/4000 = 0.625 → NOT_ELIGIBLE
        result_json = tool_map["calculate_debt_ratio"].invoke(
            {
                "existing_monthly_debt": "500",
                "new_installment": "2000",
                "monthly_income": "4000",
            }
        )
        data = json.loads(result_json)
        assert Decimal(data["ratio"]) == Decimal("0.6250")
        assert data["signal"] == EligibilitySignal.NOT_ELIGIBLE.value

    def test_matches_domain_calculator(self, tool_map: dict) -> None:
        existing, new_inst, income = Decimal("200"), Decimal("600"), Decimal("3000")
        total = existing + new_inst
        expected_ratio, expected_signal = DebtRatioCalculator.calculate(total, income)
        result_json = tool_map["calculate_debt_ratio"].invoke(
            {
                "existing_monthly_debt": "200",
                "new_installment": "600",
                "monthly_income": "3000",
            }
        )
        data = json.loads(result_json)
        assert Decimal(data["ratio"]) == expected_ratio
        assert data["signal"] == expected_signal.value

    def test_raises_on_zero_income(self, tool_map: dict) -> None:
        with pytest.raises((ValueError, Exception)):
            tool_map["calculate_debt_ratio"].invoke(
                {
                    "existing_monthly_debt": "0",
                    "new_installment": "300",
                    "monthly_income": "0",
                }
            )


# ---------------------------------------------------------------------------
# get_credit_policy
# ---------------------------------------------------------------------------


class TestGetCreditPolicy:
    def test_returns_valid_json(self, tool_map: dict, policy: CreditPolicy) -> None:
        result_json = tool_map["get_credit_policy"].invoke({})
        parsed = CreditPolicy.model_validate_json(result_json)
        assert parsed.policy_id == policy.policy_id
        assert parsed.version == policy.version

    def test_max_debt_ratio_round_trips(self, tool_map: dict, policy: CreditPolicy) -> None:
        result_json = tool_map["get_credit_policy"].invoke({})
        parsed = CreditPolicy.model_validate_json(result_json)
        assert parsed.max_debt_ratio == policy.max_debt_ratio

    def test_policy_per_tools_instance(self, policy: CreditPolicy) -> None:
        policy_a = CreditPolicy(
            version="A",
            max_debt_ratio=Decimal("0.35"),
            review_debt_ratio_threshold=Decimal("0.25"),
        )
        policy_b = CreditPolicy(
            version="B",
            max_debt_ratio=Decimal("0.50"),
            review_debt_ratio_threshold=Decimal("0.40"),
        )
        tools_a = create_agent_tools(policy_a)
        tools_b = create_agent_tools(policy_b)
        map_a = {t.name: t for t in tools_a}
        map_b = {t.name: t for t in tools_b}

        result_a = CreditPolicy.model_validate_json(map_a["get_credit_policy"].invoke({}))
        result_b = CreditPolicy.model_validate_json(map_b["get_credit_policy"].invoke({}))
        assert result_a.version == "A"
        assert result_b.version == "B"


# ---------------------------------------------------------------------------
# evaluate_preliminary_decision
# ---------------------------------------------------------------------------


@pytest.fixture()
def sample_proposal() -> CreditProposal:
    return CreditProposal(
        net_monthly_income=Decimal("5000"),
        monthly_subsistence_expenses=Decimal("1000"),
        current_monthly_debt_commitment=Decimal("200"),
        requested_amount=Decimal("10000"),
        monthly_interest_rate=Decimal("0.02"),
        num_installments=12,
        employment_tenure_months=24,
    )


class TestEvaluatePreliminaryDecision:
    def test_returns_valid_preliminary_decision_json(
        self,
        tool_map: dict,
        sample_proposal: CreditProposal,
        policy: CreditPolicy,
    ) -> None:
        result_json = tool_map["evaluate_preliminary_decision"].invoke(
            {"proposal_json": sample_proposal.model_dump_json()}
        )
        decision = PreliminaryDecision.model_validate_json(result_json)
        assert decision.policy_id == policy.policy_id
        assert decision.policy_version == policy.version
        assert isinstance(decision.monthly_installment, Decimal)
        assert isinstance(decision.debt_ratio, Decimal)
        assert decision.signal in (
            EligibilitySignal.ELIGIBLE,
            EligibilitySignal.REQUIRES_REVIEW,
            EligibilitySignal.NOT_ELIGIBLE,
        )

    def test_uses_injected_policy(
        self,
        sample_proposal: CreditProposal,
    ) -> None:
        strict_policy = CreditPolicy(
            version="strict",
            max_debt_ratio=Decimal("0.10"),
            review_debt_ratio_threshold=Decimal("0.05"),
        )
        tools = create_agent_tools(strict_policy)
        tool_map = {t.name: t for t in tools}
        result_json = tool_map["evaluate_preliminary_decision"].invoke(
            {"proposal_json": sample_proposal.model_dump_json()}
        )
        decision = PreliminaryDecision.model_validate_json(result_json)
        assert decision.policy_id == strict_policy.policy_id
        # With max_debt_ratio=0.10, essentially any real proposal is NOT_ELIGIBLE
        assert decision.signal == EligibilitySignal.NOT_ELIGIBLE

    def test_installment_matches_calculator(
        self,
        tool_map: dict,
        sample_proposal: CreditProposal,
    ) -> None:
        result_json = tool_map["evaluate_preliminary_decision"].invoke(
            {"proposal_json": sample_proposal.model_dump_json()}
        )
        decision = PreliminaryDecision.model_validate_json(result_json)
        expected = InstallmentCalculator.calculate(
            sample_proposal.requested_amount,
            sample_proposal.monthly_interest_rate,
            sample_proposal.num_installments,
        )
        assert decision.monthly_installment == expected

    def test_raises_on_invalid_json(self, tool_map: dict) -> None:
        with pytest.raises((ValueError, Exception)):
            tool_map["evaluate_preliminary_decision"].invoke(
                {"proposal_json": "not valid json"}
            )
