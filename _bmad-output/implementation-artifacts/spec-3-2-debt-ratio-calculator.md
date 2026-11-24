---
title: 'Story 3.2 — Debt Ratio Calculator'
type: 'feature'
created: '2026-11-01'
status: 'done'
route: 'oneshot'
review_loop_iteration: 0
context: []
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** No debt ratio (income commitment ratio) calculator exists; the DecisionEngine (3.4) and agent tools (3.6) cannot determine financial eligibility without computing how much of monthly income is committed to installments.

**Approach:** Implement `DebtRatioCalculator` as a pure Python class using `decimal.Decimal` arithmetic in `financial_ai/domain/calculators/debt_ratio_calculator.py`. It computes `debt_ratio = monthly_installment / monthly_income`, returns both the rounded ratio and an `EligibilitySignal` enum (ELIGIBLE ≤30%, REQUIRES_REVIEW >30%–40%, NOT_ELIGIBLE >40%), validates inputs, and rejects float types. Expose both symbols via the `calculators` sub-package `__init__.py`. Write unit tests covering all threshold boundaries, edge cases, and validation errors.

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|---|---|---|---|
| Well below 30% | installment=Decimal("2000"), income=Decimal("10000") | ratio=Decimal("0.2000"), signal=ELIGIBLE | — |
| Exactly 30% boundary | installment=Decimal("3000"), income=Decimal("10000") | ratio=Decimal("0.3000"), signal=ELIGIBLE | — |
| Just above 30% | installment=Decimal("3001"), income=Decimal("10000") | ratio=Decimal("0.3001"), signal=REQUIRES_REVIEW | — |
| Exactly 40% boundary | installment=Decimal("4000"), income=Decimal("10000") | ratio=Decimal("0.4000"), signal=REQUIRES_REVIEW | — |
| Just above 40% | installment=Decimal("4001"), income=Decimal("10000") | ratio=Decimal("0.4001"), signal=NOT_ELIGIBLE | — |
| High ratio | installment=Decimal("6000"), income=Decimal("10000") | ratio=Decimal("0.6000"), signal=NOT_ELIGIBLE | — |
| Ratio rounded ROUND_HALF_EVEN | installment=Decimal("1"), income=Decimal("3") | ratio=Decimal("0.3333") | — |
| Float installment | 2000.0, income=Decimal("10000") | — | ValueError (float not allowed) |
| Float income | installment=Decimal("2000"), 10000.0 | — | ValueError (float not allowed) |
| Zero installment | installment=Decimal("0"), income=Decimal("10000") | — | ValueError (must be > 0) |
| Negative installment | installment=Decimal("-100"), income=Decimal("10000") | — | ValueError (must be > 0) |
| Zero income | installment=Decimal("2000"), income=Decimal("0") | — | ValueError (must be > 0) |
| Negative income | installment=Decimal("2000"), income=Decimal("-100") | — | ValueError (must be > 0) |
| Non-Decimal installment | "2000", income=Decimal("10000") | — | ValueError (must be Decimal) |
| Non-Decimal income | installment=Decimal("2000"), "10000" | — | ValueError (must be Decimal) |

</frozen-after-approval>

## Implementation Notes

Implemented 2026-11-02. Created:
- `src/financial_ai/domain/calculators/debt_ratio_calculator.py` — `EligibilitySignal(str, Enum)` + `DebtRatioCalculator`; `str` mixin is intentional for Pydantic/JSON serialization; NaN/Infinity guards added after blind-hunter review
- `tests/unit/domain/calculators/test_debt_ratio_calculator.py` — 38 unit tests covering all threshold boundaries, rounding-before-classification, NaN/Infinity rejection, and all validation error cases

Updated:
- `src/financial_ai/domain/calculators/__init__.py` — added `DebtRatioCalculator` and `EligibilitySignal` exports

Threshold comparison uses the rounded ratio (4 dp, ROUND_HALF_EVEN) per intent: classify what the caller sees, not a hidden unrounded value.

## Spec Change Log

## Review Triage Log

| ID | Source | Claim | Verdict | Evidence | Route |
|----|--------|-------|---------|----------|-------|
| BH-1 | Blind Hunter | `Decimal("NaN")`/`Decimal("Infinity")` not validated; NaN raises `InvalidOperation` not `ValueError`; Infinity passes all guards and silently classifies | medium | Confirmed — `NaN <= 0` raises `InvalidOperation`; `Infinity` passes `> 0` then `quantize` raises `InvalidOperation`; contract broken | patch (added `.is_nan()` / `.is_infinite()` guards + 4 tests) |
| BH-2 | Blind Hunter | No test for rounding across threshold boundary (e.g. raw 0.30004 rounds to 0.3000 ELIGIBLE vs. 0.30005 → 0.3001 REQUIRES_REVIEW) | low | Valid gap — behavior is correct but completely untested | patch (added `TestDebtRatioCalculatorRoundingBoundary` with 4 tests) |
| BH-3 | Blind Hunter | `bool` inputs not tested | low | Story 3.1 explicitly deferred this; `bool` is caught by `isinstance(..., Decimal)` guard and raises correct ValueError | defer |
| BH-4 | Blind Hunter | `str, Enum` mixin undocumented — `EligibilitySignal.ELIGIBLE == "ELIGIBLE"` is True, could silently mask bugs | low | `str` mixin is intentional for Pydantic/JSON serialization; added inline comment documenting intent | patch (added comment) |
| BH-5 | Blind Hunter | Both arguments float simultaneously not tested | low | Behavior is correct (OR short-circuits); simple one-liner gap | patch (added `test_both_float_raises_value_error`) |

## Verification

**Commands:**
- `uv run pytest tests/unit/domain/calculators/ -v` -- expected: all tests pass, no import errors
- `uv run pytest tests/unit/test_import_boundaries.py -v` -- expected: still passes (no forbidden imports from domain)
