---
title: 'Story 2.1 — Credit Proposal Domain Entity & Input Validation'
type: 'feature'
created: '2026-11-01'
status: 'done'
route: 'dispatch'
review_loop_iteration: 0
context: []
baseline_commit: 'NO_VCS'
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** No `CreditProposal` domain entity exists. Story 2.2 (persistence) and 2.3 (registration endpoint) cannot be built without a validated, immutable domain object that enforces all financial field constraints before any persistence or processing occurs.

**Approach:** Create a frozen `pydantic.BaseModel` in `financial_ai/domain/entities/proposal.py` with field-level validators that reject `float`, enforce value ranges, and cap decimal places at 4. Define `ProposalStatus` as a `StrEnum` in the same module. Add unit tests covering all AC edge cases.

## Boundaries & Constraints

**Always:**
- `domain/entities/` package must stay clean: zero imports from `infrastructure`, `application`, `api`, `worker`, or external frameworks (boto3, sqlalchemy, langchain, fastapi, structlog, opentelemetry) — enforced by `tests/unit/test_import_boundaries.py`
- Use `pydantic.BaseModel` with `frozen=True` via `ConfigDict(frozen=True)` — immutability is a domain invariant
- `proposal_id` is system-generated UUID v4 (`default_factory=uuid4`), never caller-supplied; `status` defaults to `ProposalStatus.PENDING`
- All monetary and rate fields typed as `Decimal` (Python `decimal.Decimal`) — never `float`; `float` input must raise `ValidationError` with a clear message
- All `Decimal` fields: max 4 decimal places; validated via `AfterValidator` after Pydantic type coercion
- `ProposalStatus` covers all five lifecycle values now so Story 2.5 needs no changes to this file
- Python stdlib only in `domain/`: `decimal`, `enum`, `uuid`, `typing` — plus `pydantic`

**Never:**
- No SQLAlchemy imports anywhere in this story's files
- No persistence, no config loading, no DB session, no async code
- Do NOT modify `src/financial_ai/domain/__init__.py`, any calculator files, or any existing domain files
- No `ProposalRequest` API schema — that belongs in `api/schemas/` (Story 2.3)
- No `CreditAnalysis` or `OutboxEvent` entities — those are Story 2.5

## I/O & Edge-Case Matrix

| Scenario | Input | Expected Output | Error Handling |
|---|---|---|---|
| All valid fields | All 7 fields with valid Decimal/int values | `CreditProposal` with auto `proposal_id` (UUID) and `status=PENDING` | — |
| Float on monetary field | `net_monthly_income=0.5` (float) | `ValidationError` naming field + "float not accepted" | before Pydantic coercion |
| Zero income | `net_monthly_income=Decimal("0")` | `ValidationError` ("must be greater than 0") | — |
| Negative debt | `current_monthly_debt_commitment=Decimal("-1")` | `ValidationError` ("must be >= 0") | — |
| Rate = 0 | `monthly_interest_rate=Decimal("0")` | `ValidationError` ("must be > 0 and < 1") | — |
| Rate = 1 | `monthly_interest_rate=Decimal("1")` | `ValidationError` ("must be > 0 and < 1") | — |
| Rate = 0.9999 | `monthly_interest_rate=Decimal("0.9999")` | Valid — boundary just below 1 | — |
| Too many decimal places | `net_monthly_income=Decimal("1.00001")` (5 places) | `ValidationError` ("at most 4 decimal places") | — |
| Zero installments | `num_installments=0` | `ValidationError` ("must be >= 1") | — |
| Negative tenure | `employment_tenure_months=-1` | `ValidationError` ("must be >= 0") | — |
| Zero tenure | `employment_tenure_months=0` | Valid — 0 is allowed | — |
| Zero subsistence | `monthly_subsistence_expenses=Decimal("0")` | Valid — 0 is allowed | — |
| Missing required field | Omit any of the 7 fields | `ValidationError` naming the missing field | — |

</frozen-after-approval>

## Code Map

- `src/financial_ai/domain/__init__.py` — exists, empty, DO NOT MODIFY
- `src/financial_ai/domain/entities/` — create: new subdirectory, does not yet exist
- `src/financial_ai/domain/entities/__init__.py` — create: exports `CreditProposal`, `ProposalStatus`
- `src/financial_ai/domain/entities/proposal.py` — create: `CreditProposal` (BaseModel, frozen), `ProposalStatus` (StrEnum)
- `tests/unit/domain/` — create: new subdirectory
- `tests/unit/domain/__init__.py` — create: empty
- `tests/unit/domain/test_proposal.py` — create: all AC unit tests
- `tests/unit/test_import_boundaries.py` — read-only reference; new `domain/entities/` files will be scanned automatically since the test walks `src/financial_ai/domain/` recursively

No existing source files are modified.

## Tasks & Acceptance

**Execution:**

- [x] `src/financial_ai/domain/entities/__init__.py` — create: `from .proposal import CreditProposal, ProposalStatus; __all__ = ["CreditProposal", "ProposalStatus"]`
- [x] `src/financial_ai/domain/entities/proposal.py` — create: `ProposalStatus` StrEnum (5 values), `CreditProposal` frozen BaseModel with all validators
- [x] `tests/unit/domain/__init__.py` — create: empty
- [x] `tests/unit/domain/test_proposal.py` — create: unit tests covering every row in the I/O Matrix plus boundary pairs listed below

**Acceptance Criteria:**

- Given all 7 fields are valid Decimal/int, when `CreditProposal(...)` is constructed, then it succeeds with `proposal_id` as UUID and `status == ProposalStatus.PENDING`
- Given a `float` is passed to any of the 5 Decimal fields, when constructed, then `ValidationError` is raised with a message containing "float not accepted"
- Given `net_monthly_income=Decimal("0")` or `requested_amount=Decimal("0")`, when constructed, then `ValidationError` is raised
- Given `monthly_interest_rate=Decimal("0")` or `Decimal("1")`, when constructed, then `ValidationError` is raised
- Given any Decimal field with more than 4 decimal places, when constructed, then `ValidationError` is raised
- Given `num_installments=0`, when constructed, then `ValidationError` is raised
- Given `employment_tenure_months=-1`, when constructed, then `ValidationError` is raised
- Given `employment_tenure_months=0` and `monthly_subsistence_expenses=Decimal("0")`, when constructed, then it succeeds
- Given any required field is absent, when constructed, then `ValidationError` names the missing field
- Given `pytest tests/unit/test_import_boundaries.py` runs, then it still passes (no new forbidden imports introduced)

## Implementation Notes

Implemented 2026-11-01. All 4 tasks complete; 42 proposal unit tests + 4 import-boundary tests pass (46 total).

**Deviations from spec:** None. Used `Annotated` type aliases (`StrictDecimal`, `PositiveDecimal`, `NonNegativeDecimal`, `RateDecimal`) to compose `BeforeValidator` (float rejection) + `AfterValidator` (decimal places + range) cleanly. This keeps `CreditProposal` field declarations readable while all validation logic is reusable.

**File layout:**
- `src/financial_ai/domain/entities/proposal.py` — `ProposalStatus` StrEnum + `CreditProposal` model + validator helpers
- `src/financial_ai/domain/entities/__init__.py` — exports `CreditProposal`, `ProposalStatus`
- `tests/unit/domain/__init__.py` — empty
- `tests/unit/domain/test_proposal.py` — 42 parametrized + individual tests

## Spec Change Log

## Review Triage Log

**Review loop iteration:** 0  
**Reviewers:** Blind Hunter (BH), Edge Case Hunter (ECH), Verification Gap (VG)  
**Outcome:** 1 patch applied, 3 deferred, all ECH/VG findings are false positives

### Patch applied

| ID | Finding | Verdict | Action |
|---|---|---|---|
| BH-6 | `test_frozen_model_rejects_mutation` uses `pytest.raises(Exception)` — too broad | TRUE | Changed to `pytest.raises(ValidationError)`; 46/46 tests still pass |

### Deferred (logged in deferred-work.md)

| ID | Finding | Verdict | Action |
|---|---|---|---|
| BH-3 | `bool` coerces to `int` — `True`/`False` accepted for `num_installments`, `employment_tenure_months` | LOW | Deferred — domain layer never receives raw HTTP input; guard belongs in API layer |
| BH-7 | No test for caller-supplied explicit `proposal_id` | LOW | Deferred — spec documents system-gen only; existing test suite covers the auto-gen path |
| BH-9 | `proposal.py` lacks `__all__` | LOW | Deferred — `entities/__init__.py` re-exports both symbols; cosmetic improvement only |

### False positives

| ID | Finding | Verdict | Reason |
|---|---|---|---|
| ECH-1..6 | `Decimal('NaN')` and `Decimal('Infinity')` not rejected by `_max_4_decimal_places` / range validators | FALSE | Pydantic v2 core (pydantic-core) rejects non-finite Decimals with `"Input should be a finite number"` **before** any AfterValidator runs; confirmed by live `check_decimal.py` script and direct `CreditProposal` construction with `Decimal('Infinity')` and `Decimal('NaN')` — both raise `ValidationError` |
| VG-Other | Same NaN/Infinity gap noted as verification omission | FALSE | Same reason as ECH findings above; pydantic-core handles it |

### Remaining BH findings (BH-1,2,4,5,8,10)

Reviewed and no code changes required: findings were style/coverage observations that either (a) describe behavior that is correct per spec, (b) are already covered by existing tests, or (c) are addressed by the deferred/patch entries above.

## Design Notes

**Float rejection via `BeforeValidator`:** Pydantic v2 coerces `float` to `Decimal` via string representation, which silently loses precision for irrational floats. A `BeforeValidator` that calls `isinstance(v, float)` fires before coercion and raises immediately. Define a reusable `Annotated` type alias:

```python
from decimal import Decimal
from typing import Annotated
from pydantic import BeforeValidator

def _no_float(v):
    if isinstance(v, float):
        raise ValueError("float not accepted; use Decimal to prevent precision loss")
    return v

StrictDecimal = Annotated[Decimal, BeforeValidator(_no_float)]
```

All five monetary/rate fields use `StrictDecimal`; downstream validators receive a proper `Decimal`.

**Decimal places check via `as_tuple()`:** `Decimal("1.2345").as_tuple().exponent == -4` (ok); `Decimal("1.23456").as_tuple().exponent == -5` (fail). The exponent for `Decimal("NaN")` / `Decimal("Inf")` is a string sentinel; those will be caught by the range validators first.

**StrEnum five values:** Define all five lifecycle values (`PENDING`, `ANALYSIS_REQUESTED`, `ANALYSIS_IN_PROGRESS`, `ANALYSIS_COMPLETED`, `ANALYSIS_FAILED`) so Story 2.5 needs no file modifications.

## Verification

**Commands:**
- `uv run pytest tests/unit/domain/test_proposal.py -v` -- expected: all tests pass
- `uv run pytest tests/unit/test_import_boundaries.py -v` -- expected: all tests still pass (no forbidden imports added)
- `uv run python -c "from financial_ai.domain.entities import CreditProposal, ProposalStatus; print('import OK')"` -- expected: prints `import OK`
