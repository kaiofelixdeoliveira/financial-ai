"""Unit tests for application/credit_analysis_agent.py (Story 3.7)."""
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage

from financial_ai.application.credit_analysis_agent import (
    _RECURSION_LIMIT,
    _SYSTEM_PROMPT,
    AnalysisRecommendation,
    CreditAnalysisAgent,
)
from financial_ai.domain.entities.credit_policy import CreditPolicy
from financial_ai.domain.entities.proposal import CreditProposal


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
def proposal() -> CreditProposal:
    return CreditProposal(
        net_monthly_income=Decimal("5000"),
        monthly_subsistence_expenses=Decimal("1000"),
        current_monthly_debt_commitment=Decimal("200"),
        requested_amount=Decimal("10000"),
        monthly_interest_rate=Decimal("0.02"),
        num_installments=12,
        employment_tenure_months=24,
    )


def _mock_llm(responses: list[AIMessage]) -> BaseChatModel:
    """Return a mock LLM whose bound runnable replies with *responses* in sequence via ainvoke."""
    llm = MagicMock(spec=BaseChatModel)
    mock_bound = MagicMock()
    mock_bound.ainvoke = AsyncMock(side_effect=responses)
    llm.bind_tools.return_value = mock_bound
    return llm


def _immediate_recommendation_llm(text: str = "I recommend this case for human review.") -> BaseChatModel:
    """LLM that immediately returns a final recommendation without tool calls."""
    return _mock_llm([AIMessage(content=text, tool_calls=[])])


# ---------------------------------------------------------------------------
# Instantiation
# ---------------------------------------------------------------------------


class TestInstantiation:
    def test_instantiation_calls_bind_tools(self, policy: CreditPolicy) -> None:
        llm = _immediate_recommendation_llm()
        CreditAnalysisAgent(llm=llm, policy=policy)
        llm.bind_tools.assert_called_once()

    def test_bind_tools_receives_four_tools(self, policy: CreditPolicy) -> None:
        llm = _immediate_recommendation_llm()
        CreditAnalysisAgent(llm=llm, policy=policy)
        tools_arg = llm.bind_tools.call_args[0][0]
        assert len(tools_arg) == 4

    def test_bind_tools_tool_names(self, policy: CreditPolicy) -> None:
        llm = _immediate_recommendation_llm()
        CreditAnalysisAgent(llm=llm, policy=policy)
        tools_arg = llm.bind_tools.call_args[0][0]
        names = {t.name for t in tools_arg}
        assert names == {
            "calculate_installment",
            "calculate_debt_ratio",
            "get_credit_policy",
            "evaluate_preliminary_decision",
        }


# ---------------------------------------------------------------------------
# run() return type and structure
# ---------------------------------------------------------------------------


class TestRunReturnType:
    @pytest.mark.asyncio
    async def test_returns_analysis_recommendation(
        self, policy: CreditPolicy, proposal: CreditProposal
    ) -> None:
        agent = CreditAnalysisAgent(llm=_immediate_recommendation_llm(), policy=policy)
        result = await agent.run(proposal)
        assert isinstance(result, AnalysisRecommendation)

    @pytest.mark.asyncio
    async def test_recommendation_text_matches_llm_output(
        self, policy: CreditPolicy, proposal: CreditProposal
    ) -> None:
        expected = "I recommend escalating this case for human review."
        agent = CreditAnalysisAgent(llm=_immediate_recommendation_llm(expected), policy=policy)
        result = await agent.run(proposal)
        assert result.recommendation_text == expected

    @pytest.mark.asyncio
    async def test_tool_calls_count_zero_when_no_tools(
        self, policy: CreditPolicy, proposal: CreditProposal
    ) -> None:
        agent = CreditAnalysisAgent(llm=_immediate_recommendation_llm(), policy=policy)
        result = await agent.run(proposal)
        assert result.tool_calls_count == 0

    @pytest.mark.asyncio
    async def test_result_is_frozen(
        self, policy: CreditPolicy, proposal: CreditProposal
    ) -> None:
        agent = CreditAnalysisAgent(llm=_immediate_recommendation_llm(), policy=policy)
        result = await agent.run(proposal)
        with pytest.raises(Exception):
            result.recommendation_text = "mutated"  # type: ignore[misc]


# ---------------------------------------------------------------------------
# Tool call counting
# ---------------------------------------------------------------------------


class TestToolCallCounting:
    @pytest.mark.asyncio
    async def test_tool_calls_counted_when_policy_tool_invoked(
        self, policy: CreditPolicy, proposal: CreditProposal
    ) -> None:
        """Agent calls get_credit_policy (no args) then returns recommendation."""
        tool_call = {
            "id": "call_abc",
            "name": "get_credit_policy",
            "args": {},
            "type": "tool_call",
        }
        llm = _mock_llm([
            AIMessage(content="", tool_calls=[tool_call]),
            AIMessage(content="Based on policy, I recommend review.", tool_calls=[]),
        ])
        agent = CreditAnalysisAgent(llm=llm, policy=policy)
        result = await agent.run(proposal)
        assert result.tool_calls_count == 1
        assert result.recommendation_text == "Based on policy, I recommend review."

    @pytest.mark.asyncio
    async def test_tool_calls_counted_across_multiple_turns(
        self, policy: CreditPolicy, proposal: CreditProposal
    ) -> None:
        """Agent calls get_credit_policy twice (two separate turns) then returns."""
        tool_call_1 = {"id": "call_1", "name": "get_credit_policy", "args": {}, "type": "tool_call"}
        tool_call_2 = {"id": "call_2", "name": "get_credit_policy", "args": {}, "type": "tool_call"}
        llm = _mock_llm([
            AIMessage(content="", tool_calls=[tool_call_1]),
            AIMessage(content="", tool_calls=[tool_call_2]),
            AIMessage(content="Final recommendation.", tool_calls=[]),
        ])
        agent = CreditAnalysisAgent(llm=llm, policy=policy)
        result = await agent.run(proposal)
        assert result.tool_calls_count == 2


# ---------------------------------------------------------------------------
# System prompt safety constraints
# ---------------------------------------------------------------------------


class TestSystemPromptConstraints:
    def test_system_prompt_is_advisory_only(self) -> None:
        assert "ADVISORY ONLY" in _SYSTEM_PROMPT

    def test_system_prompt_forbids_autonomous_decision(self) -> None:
        assert "Do NOT approve or reject" in _SYSTEM_PROMPT

    def test_system_prompt_mentions_human_analyst(self) -> None:
        assert "human analyst" in _SYSTEM_PROMPT.lower()

    def test_system_prompt_identifies_forbidden_standalone_verdict(self) -> None:
        # The prompt must explicitly state ELIGIBLE/NOT_ELIGIBLE standalone verdicts are forbidden
        assert "ELIGIBLE" in _SYSTEM_PROMPT
        assert "NOT_ELIGIBLE" in _SYSTEM_PROMPT

    def test_recursion_limit_is_twenty(self) -> None:
        assert _RECURSION_LIMIT == 20


# ---------------------------------------------------------------------------
# Input: proposal JSON in human message
# ---------------------------------------------------------------------------


class TestAgentInput:
    @pytest.mark.asyncio
    async def test_proposal_json_included_in_llm_invocation(
        self, policy: CreditPolicy, proposal: CreditProposal
    ) -> None:
        """The LLM receives the proposal JSON in the first invocation."""
        llm = _immediate_recommendation_llm()
        agent = CreditAnalysisAgent(llm=llm, policy=policy)
        await agent.run(proposal)

        bound_runnable = llm.bind_tools.return_value
        first_call_messages = bound_runnable.ainvoke.call_args_list[0][0][0]
        # The human message (index 1) should contain the proposal JSON
        human_message = first_call_messages[1]
        assert proposal.model_dump_json() in human_message.content

    @pytest.mark.asyncio
    async def test_system_message_is_first_in_llm_invocation(
        self, policy: CreditPolicy, proposal: CreditProposal
    ) -> None:
        from langchain_core.messages import SystemMessage

        llm = _immediate_recommendation_llm()
        agent = CreditAnalysisAgent(llm=llm, policy=policy)
        await agent.run(proposal)

        bound_runnable = llm.bind_tools.return_value
        first_call_messages = bound_runnable.ainvoke.call_args_list[0][0][0]
        assert isinstance(first_call_messages[0], SystemMessage)
        assert first_call_messages[0].content == _SYSTEM_PROMPT
