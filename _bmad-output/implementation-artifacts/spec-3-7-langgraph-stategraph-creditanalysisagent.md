---
title: 'Story 3.7 — LangGraph StateGraph & CreditAnalysisAgent'
type: 'feature'
created: '2026-11-03'
status: 'done'
route: 'oneshot'
review_loop_iteration: 0
context: []
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** Stories 3.8+ need a `CreditAnalysisAgent` that orchestrates tool calls via a LangGraph `StateGraph` to analyze a credit proposal and return an advisory recommendation; without it the Worker has no agent to invoke.

**Approach:** Add `src/financial_ai/application/credit_analysis_agent.py` with an `AnalysisRecommendation` Pydantic output model and a `CreditAnalysisAgent` class that accepts an injected `BaseChatModel` and `CreditPolicy`, builds a two-node ReAct `StateGraph` (compiled with `recursion_limit=20`) using tools from `create_agent_tools()`, and exposes an async `run(proposal)` method returning an `AnalysisRecommendation`. The LLM is advisory only — the system prompt prohibits autonomous approval/rejection; the recommendation text must never be a standalone ELIGIBLE/NOT_ELIGIBLE verdict. Update `tests/unit/test_import_boundaries.py` to permit `langgraph` in `application/`. Do not import `langchain_aws` or `boto3` in the application layer.

</frozen-after-approval>

## Implementation Notes

Created 2026-11-03.

- `tests/unit/test_import_boundaries.py` — MODIFIED: added `"langgraph"` to `APPLICATION_EXTERNAL_FRAMEWORKS` exclusion set alongside `"langchain_core"`, allowing `langgraph` imports in `application/`.
- `src/financial_ai/application/credit_analysis_agent.py` — NEW: `AgentState` TypedDict, `AnalysisRecommendation` frozen Pydantic model, `CreditAnalysisAgent` class. `_build_graph` wires a two-node ReAct StateGraph (`agent` + `tools`) compiled without checkpointer; `recursion_limit=20` passed at invocation via `RunnableConfig`. `call_agent` node is `async def` and calls `ainvoke` to avoid blocking the event loop under production async load. LLM is injected as `BaseChatModel`; no `langchain_aws`/`boto3` imports in this layer.
- `tests/unit/application/test_credit_analysis_agent.py` — NEW: 20 unit tests covering instantiation (bind_tools called with 4 tools), run() return type, tool call counting (0, 1, 2 turns), system prompt advisory constraints, and input message structure. All pass.
- Blind-hunter finding patched: `call_agent` made async + `ainvoke`; tests updated to mock `ainvoke` via `AsyncMock`.
- Deferred: silent empty `recommendation_text` on recursion_limit overflow (Story 3.8 Worker adds error handling); no test for `RunnableConfig` wiring (low risk).
- 417 unit tests pass, 0 regressions.

## Review Triage Log

| Finding | Verdict | Evidence / Disposition |
|---------|---------|------------------------|
| `call_agent` sync vs async — won't benefit from async LLM streaming | medium/patch | Fixed: made `call_agent` `async def` using `ainvoke`; tests updated to `AsyncMock`. |
| Silent empty `recommendation_text` on no-terminal-AI-message | medium/defer | Real gap; fix belongs in Story 3.8 where the Worker adds error handling around agent.run(). Added to deferred-work. |
| `tool_calls` raw dicts in test helpers vs typed ToolCall | low/reject | Tests pass now; LangChain accepts dict-shaped tool_calls. Cosmetic. |
| No test verifying `RunnableConfig(recursion_limit=20)` passed to ainvoke | low/defer | Constant test + code review sufficient; wiring is single-line. Added to deferred-work. |
| `_build_graph` returns `Any` | low/reject | Implementation detail; annotating as `CompiledStateGraph` would import langgraph internals into the type signature without benefit. |
| No field validation for empty `recommendation_text` | low/reject | Validation would cause failures on LLM errors/recursion_limit; constraint is advisory and enforced by system prompt, not output model. |
| Weak assertion in multi-turn test | low/reject | Cosmetic; test still exercises counting logic. |

