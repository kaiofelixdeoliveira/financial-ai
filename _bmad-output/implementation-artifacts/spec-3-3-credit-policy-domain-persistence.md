---
title: 'Story 3.3 — Credit Policy Domain & Persistence'
type: 'feature'
created: '2026-11-02'
status: 'done'
route: 'oneshot'
review_loop_iteration: 0
context: []
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** No configurable credit-policy entity exists; Stories 3.4 (DecisionEngine) and 3.6 (agent tools) cannot apply institution-configurable eligibility thresholds without a persistent, versioned policy object.

**Approach:** Implement `CreditPolicy` as a pure Pydantic domain entity storing configurable thresholds (`max_debt_ratio`, `review_debt_ratio_threshold`, `min_income_required`). Add an SQLAlchemy ORM model in infrastructure, an abstract repository port in application, and a concrete async repository implementation. Write an Alembic migration to create the `credit_policy` table. Every policy row is immutable after creation; only one policy is active at a time.

## Boundaries & Constraints

**Always:** `CreditPolicy` domain entity has zero imports from infrastructure, application, api, or worker. All monetary/ratio values use `decimal.Decimal`. Policy rows are immutable (no UPDATE ever changes threshold fields). The `alembic/env.py` `target_metadata` must include ORM metadata so autogenerate works for future migrations.

**Never:** No hardcoded threshold defaults. No SQLAlchemy in domain. No float for any threshold field.

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|---|---|---|---|
| Valid policy | All fields valid Decimal + str | CreditPolicy instance, frozen | — |
| max_debt_ratio ≤ 0 | Decimal("0") | ValueError / ValidationError | Pydantic validator |
| review threshold ≥ max_debt_ratio | review=0.40, max=0.40 | ValidationError | model_validator |
| Float threshold | max_debt_ratio=0.4 | ValidationError | Pydantic type guard |
| Fetch active policy | DB has one active row | CreditPolicy domain entity | None if none active |

</frozen-after-approval>

## Implementation Notes

Implemented 2026-11-02. Files created:
- `src/financial_ai/domain/entities/credit_policy.py`
- `src/financial_ai/infrastructure/models/base.py`
- `src/financial_ai/infrastructure/models/credit_policy_model.py`
- `src/financial_ai/application/ports/credit_policy_repository.py`
- `src/financial_ai/infrastructure/repositories/credit_policy_repository.py`
- `alembic/versions/b2c3d4e5f6a7_add_credit_policy_table.py`
- `tests/unit/domain/entities/test_credit_policy.py`

Updated:
- `src/financial_ai/domain/entities/__init__.py` — added CreditPolicy export
- `src/financial_ai/infrastructure/models/__init__.py` — new package
- `src/financial_ai/infrastructure/repositories/__init__.py` — new package
- `alembic/env.py` — target_metadata points to ORM Base.metadata

## Spec Change Log

## Review Triage Log

| ID | Source | Claim | Verdict | Evidence | Route |
|----|--------|-------|---------|----------|-------|
| BH-1 | Blind Hunter | `Mapped[float]` on Numeric columns misleads type checkers | medium | Confirmed — SQLAlchemy returns Decimal at runtime regardless; annotation fixed to `Mapped[Decimal]` | patch |
| BH-2 | Blind Hunter | NaN/Infinity not guarded in `_check_thresholds` — raises `InvalidOperation` not `ValueError` | medium | Confirmed — same pattern as Story 3.2 BH-1; added `.is_nan()` / `.is_infinite()` guards for all three Decimal fields | patch |
| BH-3 | Blind Hunter | No DB constraint enforcing single active policy; `get_active()` picks arbitrary row if duplicates exist | medium | Confirmed — added PostgreSQL partial unique index `WHERE is_active = TRUE` in migration | patch |
| BH-4 | Blind Hunter | No tests for NaN/Infinity inputs | low | Confirmed gap; added 5 tests in `TestCreditPolicyNaNAndInfinity` (tied to BH-2 patch) | patch |
| BH-5 | Blind Hunter | `int` inputs silently coerced to Decimal | low | Valid gap but consistent with 3.2 behavior; low financial risk in this context | defer |
| BH-6 | Blind Hunter | `save()` docstring implies durability rather than unit-of-work staging | low | Confirmed — docstring updated to "Stage a new policy row in the current unit-of-work. The caller must commit." | patch |
| BH-7 | Blind Hunter | `unique=True` on ORM column duplicates migration constraint | low | Confirmed — removed `unique=True` from `mapped_column`; added explicit `uq_credit_policy_version` index in migration downgrade path | patch |

## Verification

**Commands:**
- `uv run pytest tests/unit/domain/entities/test_credit_policy.py -v` -- expected: all tests pass
- `uv run pytest tests/unit/ -v` -- expected: no regressions
