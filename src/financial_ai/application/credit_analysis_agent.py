"""LangGraph StateGraph-based credit analysis agent (Story 3.7)."""
from typing import Annotated, Any, TypedDict

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode
from pydantic import BaseModel, ConfigDict

from financial_ai.application.agent_tools import create_agent_tools
from financial_ai.domain.entities.credit_policy import CreditPolicy
from financial_ai.domain.entities.proposal import CreditProposal

_SYSTEM_PROMPT = (
    "You are a credit analysis assistant. Use the available tools to analyse a credit "
    "proposal and provide an advisory recommendation to the human credit analyst.\n\n"
    "Steps to follow:\n"
    "1. Call evaluate_preliminary_decision with the proposal JSON to get the domain eligibility signal.\n"
    "2. Call calculate_installment to confirm the monthly instalment amount.\n"
    "3. Call calculate_debt_ratio to verify the debt-to-income ratio.\n"
    "4. Call get_credit_policy if you need to check policy thresholds.\n\n"
    "IMPORTANT CONSTRAINTS:\n"
    "- You are ADVISORY ONLY. The human analyst makes the final credit decision.\n"
    "- Do NOT approve or reject credit applications autonomously.\n"
    "- Phrase your conclusion as a recommendation to the analyst, not a final verdict.\n"
    "- Acceptable: 'I recommend escalating this case for human review because ...'\n"
    "- Not acceptable: Stating 'ELIGIBLE' or 'NOT_ELIGIBLE' as a standalone decision.\n"
)

_RECURSION_LIMIT = 20


class AgentState(TypedDict):
    messages: Annotated[list[BaseMessage], add_messages]


class AnalysisRecommendation(BaseModel):
    model_config = ConfigDict(frozen=True)

    recommendation_text: str
    tool_calls_count: int


class CreditAnalysisAgent:
    """LangGraph ReAct agent that analyses a credit proposal and returns an advisory recommendation.

    The LLM is advisory only: it must never autonomously approve or reject credit (BR-10, BR-11).
    Final eligibility decisions always require a human review step.
    """

    def __init__(self, llm: BaseChatModel, policy: CreditPolicy) -> None:
        self._policy = policy
        self._graph: Any = self._build_graph(llm)

    def _build_graph(self, llm: BaseChatModel) -> Any:
        tools = create_agent_tools(self._policy)
        llm_with_tools = llm.bind_tools(tools)
        tool_node = ToolNode(tools)

        async def call_agent(state: AgentState) -> dict:
            response = await llm_with_tools.ainvoke(state["messages"])
            return {"messages": [response]}

        def should_continue(state: AgentState) -> str:
            last = state["messages"][-1]
            if isinstance(last, AIMessage) and last.tool_calls:
                return "tools"
            return END

        builder = StateGraph(AgentState)
        builder.add_node("agent", call_agent)
        builder.add_node("tools", tool_node)
        builder.add_edge(START, "agent")
        builder.add_conditional_edges("agent", should_continue)
        builder.add_edge("tools", "agent")
        return builder.compile()

    async def run(self, proposal: CreditProposal) -> AnalysisRecommendation:
        """Run the credit analysis agent asynchronously.

        Args:
            proposal: The credit proposal to analyse.

        Returns:
            AnalysisRecommendation with the LLM's advisory text and tool call count.
            The recommendation_text is advisory only — never a final ELIGIBLE/NOT_ELIGIBLE verdict.
        """
        initial_messages: list[BaseMessage] = [
            SystemMessage(content=_SYSTEM_PROMPT),
            HumanMessage(
                content=f"Please analyse this credit proposal:\n{proposal.model_dump_json()}"
            ),
        ]
        config = RunnableConfig(recursion_limit=_RECURSION_LIMIT)
        result = await self._graph.ainvoke({"messages": initial_messages}, config=config)

        messages: list[BaseMessage] = result["messages"]

        # Find the last AI message that did not request further tool calls
        recommendation_text = ""
        for msg in reversed(messages):
            if isinstance(msg, AIMessage) and not msg.tool_calls:
                recommendation_text = msg.content if isinstance(msg.content, str) else ""
                break

        # Count individual tool invocations across all agent turns
        tool_calls_count = sum(
            len(msg.tool_calls)
            for msg in messages
            if isinstance(msg, AIMessage) and msg.tool_calls
        )

        return AnalysisRecommendation(
            recommendation_text=recommendation_text,
            tool_calls_count=tool_calls_count,
        )
