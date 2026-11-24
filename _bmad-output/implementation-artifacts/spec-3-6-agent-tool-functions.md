---
title: 'Story 3.6 — Agent Tool Functions'
type: 'feature'
created: '2026-11-03'
status: 'done'
route: 'oneshot'
review_loop_iteration: 0
context: []
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** Stories 3.7+ need a set of `@tool`-decorated functions the LangGraph credit-analysis agent can call to access domain calculations; none exist yet.

**Approach:** Add `src/financial_ai/application/agent_tools.py` with a `create_agent_tools(policy: CreditPolicy) -> list` factory that closes over the injected policy and returns four `@tool` functions wrapping domain services. Update the import-boundary test to permit `langchain_core` in `application/` (the `@tool` decorator is metadata, not infrastructure coupling). No DB writes; tools are pure computational wrappers.

</frozen-after-approval>

## Code Map

- `src/financial_ai/domain/calculators/installment_calculator.py` — `InstallmentCalculator.calculate(pv, i, n) -> Decimal`; reuse
- `src/financial_ai/domain/calculators/debt_ratio_calculator.py` — `DebtRatioCalculator.calculate(installment, income) -> (Decimal, EligibilitySignal)`; reuse; `EligibilitySignal` enum also imported here
- `src/financial_ai/domain/entities/credit_policy.py` — `CreditPolicy` Pydantic model (frozen); accept as factory arg
- `src/financial_ai/domain/entities/proposal.py` — `CreditProposal` Pydantic model; used to deserialise proposal_json inside the fourth tool
- `src/financial_ai/domain/services/decision_engine.py` — `DecisionEngine.evaluate(..., policy) -> PreliminaryDecision`; reuse
- `tests/unit/test_import_boundaries.py` — boundary check; must allow `langchain_core` for `application/` only
- `tests/unit/application/` — existing tests; add `test_agent_tools.py` here

## Tasks & Acceptance

**Execution:**
- [ ] `tests/unit/test_import_boundaries.py` -- split `EXTERNAL_FRAMEWORKS` into `DOMAIN_EXTERNAL_FRAMEWORKS` (unchanged) and `APPLICATION_EXTERNAL_FRAMEWORKS` (removes `langchain_core`); update `test_application_has_no_forbidden_imports` to pass the new set -- permits `langchain_core.tools.tool` in `application/` while keeping domain and all other layers clean
- [ ] `src/financial_ai/application/agent_tools.py` -- create with `create_agent_tools(policy: CreditPolicy) -> list` returning four `@tool` functions: `calculate_installment`, `calculate_debt_ratio`, `get_credit_policy`, `evaluate_preliminary_decision` -- wraps domain services for LangGraph agent consumption
- [ ] `tests/unit/application/test_agent_tools.py` -- create unit tests for all four tools covering happy-path and error cases from the I/O matrix -- verifies tool wiring and error propagation without AWS calls

**Acceptance Criteria:**
- Given a valid `CreditPolicy`, when `create_agent_tools(policy)` is called, then it returns a list of exactly four `StructuredTool` instances whose `.name` attributes are `calculate_installment`, `calculate_debt_ratio`, `get_credit_policy`, `evaluate_preliminary_decision`.
- Given a principal of `"10000"`, monthly_rate of `"0.02"`, num_installments of `12`, when `calculate_installment` is invoked, then it returns a string representation of a Decimal equal to `InstallmentCalculator.calculate(Decimal("10000"), Decimal("0.02"), 12)`.
- Given a float is passed to `calculate_installment`, when invoked, then a `ValueError` is raised propagated from `InstallmentCalculator`.
- Given existing monthly debt `"500"` and new installment `"300"` and income `"3000"`, when `calculate_debt_ratio` is invoked, then it returns a JSON string with `ratio` and `signal` matching `DebtRatioCalculator.calculate(Decimal("800"), Decimal("3000"))`.
- Given `get_credit_policy` is invoked on tools built from a known policy, then it returns JSON that round-trips through `CreditPolicy.model_validate_json`.
- Given a valid `CreditProposal` serialised as JSON, when `evaluate_preliminary_decision` is invoked, then it returns JSON deserializable as `PreliminaryDecision` with `policy_id` matching the injected policy.
- Given `pytest tests/unit/ -q` is run, then all tests pass with no regressions.
- Given `pytest tests/unit/test_import_boundaries.py -v` is run, then all boundary tests pass.

## Implementation Notes

Created 2026-11-03.

- `tests/unit/test_import_boundaries.py` — MODIFIED: split `EXTERNAL_FRAMEWORKS` into `DOMAIN_EXTERNAL_FRAMEWORKS` (unchanged) and `APPLICATION_EXTERNAL_FRAMEWORKS` (removes `langchain_core`); updated `is_forbidden` and `find_violations` to accept an explicit `external_frameworks` parameter; updated both test functions to pass the correct set.
- `src/financial_ai/application/agent_tools.py` — NEW: `create_agent_tools(policy: CreditPolicy) -> list` factory returning 4 `@tool` functions: `calculate_installment`, `calculate_debt_ratio`, `get_credit_policy`, `evaluate_preliminary_decision`.
- `tests/unit/application/test_agent_tools.py` — NEW: 20 unit tests, all PASSED.
- 393 tests pass (excluding 8 pre-existing failures in `test_submit_human_review.py` from concurrent story-5-2 session).

## Spec Change Log

## Review Triage Log

## Design Notes

**Tool parameter types:** LangChain `@tool` introspects argument types from annotations. All monetary/rate values are typed `str` and converted to `Decimal` inside the tool body, since the LLM cannot reliably produce `Decimal` literals. `num_installments` is typed `int`.

**calculate_debt_ratio signature:** Takes `existing_monthly_debt: str`, `new_installment: str`, `monthly_income: str`. Internally computes `total = Decimal(existing_monthly_debt) + Decimal(new_installment)` before calling `DebtRatioCalculator.calculate(total, Decimal(monthly_income))`.

**evaluate_preliminary_decision signature:** Takes `proposal_json: str` — a full `CreditProposal` serialised via `model_dump_json()`. The tool calls `CreditProposal.model_validate_json(proposal_json)` to deserialise, then calls `DecisionEngine.evaluate` using `proposal.requested_amount`, `proposal.monthly_interest_rate`, `proposal.num_installments`, and `proposal.net_monthly_income`.

**Import boundary update:** `langchain_core` is a stable, minimal library that provides only the decorator metadata; it is NOT `langchain_aws`, `boto3`, or `sqlalchemy`. Allowing it in `application/` is narrowly scoped and consistent with the goal of keeping infrastructure coupling out of the application layer.

**AR-08 note:** The epic architecture record states "exactly three @tool functions" but the story spec enumerates four. The four-tool design is authoritative for this story; story 3.7 may choose which subset to bind to the StateGraph.

## Verification

**Commands:**
- `pytest tests/unit/application/test_agent_tools.py -v` -- expected: all tests PASSED
- `pytest tests/unit/test_import_boundaries.py -v` -- expected: all boundary tests PASSED
- `pytest tests/unit/ -q` -- expected: all tests PASSED, no regressions
