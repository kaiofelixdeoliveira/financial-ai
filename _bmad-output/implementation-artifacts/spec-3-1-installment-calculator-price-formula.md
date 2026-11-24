---
title: 'Story 3.1 — Installment Calculator (Price Formula)'
type: 'feature'
created: '2026-11-01'
status: 'done'
route: 'oneshot'
review_loop_iteration: 0
context: []
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** No deterministic installment calculator exists; subsequent stories (agent tools, DecisionEngine inputs) cannot compute monthly payment values without it.

**Approach:** Implement `InstallmentCalculator` as a pure Python class using `decimal.Decimal` arithmetic and the Price (Tabela Price) formula in `financial_ai/domain/calculators/installment_calculator.py`. Handle zero-rate edge case (PMT = PV/n) and validate inputs at the boundary. Expose the module via a `calculators` sub-package `__init__.py`. Write unit tests covering reference values, edge cases, and error cases.

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|---|---|---|---|
| Standard Price | PV=10000.00, i=0.02, n=12 | Decimal rounded to 4 places, matches known financial reference | — |
| Zero rate | PV=10000.00, i=0.00, n=12 | Decimal("833.3333") (PV/n, ROUND_HALF_EVEN) | — |
| Single installment | PV=5000.00, i=0.02, n=1 | Decimal("5100.0000") (PV × (1+i)) | — |
| Large amount | PV=1000000.00, i=0.01, n=360 | Decimal, ROUND_HALF_EVEN, no overflow | — |
| Very small rate | PV=1000.00, i=0.0001, n=12 | Decimal result close to PV/n | — |
| Negative principal | PV=-1.00, i=0.01, n=12 | ValueError | Input validation |
| Negative rate | PV=1000.00, i=-0.01, n=12 | ValueError | Input validation |
| Zero installments | PV=1000.00, i=0.01, n=0 | ValueError | Input validation |
| Negative installments | PV=1000.00, i=0.01, n=-1 | ValueError | Input validation |
| Float input | PV=1000.0 (float) | ValueError | Reject float to prevent precision loss |

</frozen-after-approval>

## Implementation Notes

Implemented 2026-11-01. Created:
- `src/financial_ai/domain/calculators/__init__.py` — sub-package init
- `src/financial_ai/domain/calculators/installment_calculator.py` — Price formula calculator
- `tests/unit/domain/__init__.py` — test package
- `tests/unit/domain/calculators/__init__.py` — test sub-package
- `tests/unit/domain/calculators/test_installment_calculator.py` — unit tests

Price formula: PMT = PV × [i × (1+i)^n] / [(1+i)^n − 1]
Zero-rate case: PMT = PV / n
Rounding: ROUND_HALF_EVEN applied only to final result.

Reference value for PV=10000, i=0.02, n=12: PMT = Decimal("945.5960")
(PMT = 10000 × [0.02 × (1.02)^12] / [(1.02)^12 − 1] ≈ 945.5960, verified via Python Decimal arithmetic).

## Spec Change Log

## Review Triage Log

| ID | Source | Claim | Verdict | Evidence | Route |
|----|--------|-------|---------|----------|-------|
| BH-1 | Blind Hunter | No test for `float` passed as `n` (e.g. `12.0`) | low | Valid gap — `isinstance(12.0, int)` is False so ValueError is raised, but no test covered it | patch (added `test_float_n_raises_value_error`) |
| BH-2 | Blind Hunter | `bool` subclass of `int` allows `True`/`False` as `n` | low | True=1 passes validation and computes PMT=PV*(1+i); not a practical risk in financial code | defer |
| BH-3 | Blind Hunter | Decimal precision unverified for very large `n` (>480) | maybe-false | Default Decimal context has 28 sig digits; n<=480 (40-year loan) well within range; no MVP requirement for n>480 | defer |

## Verification

**Commands:**
- `uv run pytest tests/unit/domain/calculators/ -v` -- expected: all tests pass, no import errors
- `uv run pytest tests/unit/test_import_boundaries.py -v` -- expected: still passes (no forbidden imports from domain)
