---
title: 'Story 3.4 — DecisionEngine'
type: 'feature'
created: '2026-11-03'
status: 'done'
route: 'oneshot'
review_loop_iteration: 0
context: []
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** No component combines InstallmentCalculator, DebtRatioCalculator, and CreditPolicy into a single authoritative preliminary credit decision; the LangGraph agent (3.7) and worker pipeline (3.8) have no reliable domain-level gate before invoking the LLM.

**Approach:** Implement `DecisionEngine` as a pure domain service in `financial_ai/domain/services/`. It accepts loan parameters, monthly income, and an active `CreditPolicy`, delegates installment computation to `InstallmentCalculator`, debt ratio computation to `DebtRatioCalculator`, and re-classifies the ratio using the policy's configurable thresholds to produce a frozen `PreliminaryDecision` value object. The LLM is never consulted; `PreliminaryDecision` is a preliminary signal only — final approval is always a human step.

## Boundaries & Constraints

**Always:** All monetary and ratio values use `decimal.Decimal` with `ROUND_HALF_EVEN` at 4 dp. Policy thresholds override DebtRatioCalculator's hardcoded 30%/40% defaults. `policy_id` and `policy_version` are recorded in every decision for auditability. If `policy.min_income_required` is set and monthly income falls below it, the result is `REQUIRES_REVIEW`. Domain service has zero imports from infrastructure, application, api, or worker; no SQLAlchemy, no boto3, no LangChain.

**Never:** `DecisionEngine` must never produce `ELIGIBLE` for incomplete or boundary-violating inputs (BR-12). The LLM must never be the source of `ELIGIBLE` or `NOT_ELIGIBLE` — `DecisionEngine` is the sole deterministic authority (BR-10, BR-11).

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|---|---|---|---|
| Clear ELIGIBLE | pv=50000, rate=0.02, n=24, income=10000, policy(review=0.30, max=0.40) | signal=ELIGIBLE, ratio≤0.30 | — |
| At review threshold | ratio rounds to exactly review_threshold | signal=ELIGIBLE (≤ is ELIGIBLE) | — |
| Just above review threshold | ratio > review_threshold, ≤ max | signal=REQUIRES_REVIEW | — |
| At max_debt_ratio boundary | ratio rounds to exactly max_debt_ratio | signal=REQUIRES_REVIEW (≤ max is still REQUIRES_REVIEW) | — |
| Just above max_debt_ratio | ratio > max_debt_ratio | signal=NOT_ELIGIBLE | — |
| Income below min_income_required | monthly_income < policy.min_income_required | signal=REQUIRES_REVIEW regardless of ratio | — |
| Income above min_income_required | monthly_income > policy.min_income_required | decision based on ratio only | — |
| Policy has no min_income_required | min_income_required=None | skip income floor check | — |
| Float principal | pv=50000.0 | ValueError (propagated from InstallmentCalculator) | — |
| Float income | monthly_income=10000.0 | ValueError (propagated from DebtRatioCalculator) | — |
| Zero income | monthly_income=Decimal("0") | ValueError (propagated from DebtRatioCalculator) | — |
| Zero principal | pv=Decimal("0") | ValueError (propagated from InstallmentCalculator) | — |

</frozen-after-approval>

## Implementation Notes

Implemented 2026-11-03. Files created:
- `src/financial_ai/domain/services/decision_engine.py` — `PreliminaryDecision(BaseModel, frozen=True)` + `DecisionEngine.evaluate()`
- `src/financial_ai/domain/services/__init__.py` — exports `DecisionEngine`, `PreliminaryDecision`, `EligibilitySignal`
- `tests/unit/domain/services/__init__.py`
- `tests/unit/domain/services/test_decision_engine.py` — 31 unit tests

Key decisions:
- `DebtRatioCalculator.calculate()` used for ratio computation (reuses input validation + rounding); its hardcoded signal discarded; policy thresholds applied in DecisionEngine
- NOT_ELIGIBLE (ratio > max_debt_ratio) evaluated before income-floor check; both checks produce a decision, but NOT_ELIGIBLE is the stronger disqualifier
- `PreliminaryDecision` uses `pydantic.BaseModel(frozen=True)` for consistency with other domain value objects and to support serialization in future agent tool functions (Story 3.6)
- `policy_version` included alongside `policy_id` for complete audit trail (BR-08, BR-09)

## Spec Change Log

## Review Triage Log

| ID | Source | Claim | Verdict | Evidence | Route |
|----|--------|-------|---------|----------|-------|
| BH-1 | Blind Hunter | `_` discards DebtRatioCalculator signal without comment; future maintainer may not understand why two signals can disagree | low | Valid gap; added inline comment explaining the deliberate override | patch |
| BH-2 | Blind Hunter | `PreliminaryDecision` lacks class-level docstring explaining fields and preliminary nature | low | Valid but cosmetic; `evaluate()` docstring covers the preliminary signal contract | defer |
| BH-3 | Blind Hunter | DecisionEngine doesn't guard against invalid policy config where review_threshold >= max_debt_ratio | false | `CreditPolicy.model_validator` already enforces `review_debt_ratio_threshold < max_debt_ratio`; a policy with this violation cannot be constructed | false |
| BH-4 | Blind Hunter | `test_preliminary_decision_is_frozen` catches bare `Exception` — any exception would make it pass | medium | Confirmed; bare `Exception` would mask unrelated bugs; fixed to catch `pydantic.ValidationError` specifically | patch |
| BH-5 | Blind Hunter | No test for `monthly_income=Decimal("-1")` | low | Valid gap but same code path as zero income in `DebtRatioCalculator` (`<= 0` check covers both); no distinct behavior to test | defer |
| BH-6 | Blind Hunter | Income-floor REQUIRES_REVIEW only tested when ratio would have been ELIGIBLE; reordering conditional would go undetected | low | Valid gap; added `test_requires_review_income_below_floor_with_ratio_in_requires_review_band` | patch |
| BH-7 | Blind Hunter | `test_requires_review_midway_between_thresholds` omits `debt_ratio` assertion unlike sibling tests | low | Valid consistency gap; added `assert result.debt_ratio == Decimal("0.3378")` | patch |
| BH-8 | Blind Hunter | `TestDecisionEngineNonZeroRate` has only `n=1`; full amortization path not exercised through DecisionEngine | medium | Confirmed; `n=1` formula reduces to `pv*(1+i)` bypassing amortization loop; added `test_eligible_with_nonzero_rate_n2_exercises_full_amortization` | patch |
| BH-9 | Blind Hunter | `services/__init__.py` does not export `EligibilitySignal`; callers must reach into calculators sub-package | low | Valid layering gap; added `EligibilitySignal` export to `services/__init__.py` | patch |
| BH-10 | Blind Hunter | `DecisionEngine` is stateless; no benefit over `@staticmethod` or module function | low | Stateless class is intentional; class allows future DI of calculator strategies (Story 3.6 may inject custom calculators) | defer |

## Verification

**Commands:**
- `uv run pytest tests/unit/domain/services/ -v` -- expected: all tests pass
- `uv run pytest tests/unit/ -v` -- expected: no regressions, 186/186 pass (pre-existing SQLAlchemy import failure in test_import_boundaries.py for outbox_relay.py does not count)
