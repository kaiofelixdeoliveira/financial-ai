---
title: 'Story 2.2 — Credit Proposal Persistence'
type: 'feature'
created: '2026-11-02'
status: 'in-progress'
route: 'dispatch'
review_loop_iteration: 0
context: []
baseline_commit: 'NO_VCS'
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** `CreditProposal` domain entities exist in memory only. Stories 2.3 and 2.4 (register and query endpoints) need a persistence layer that can save and retrieve proposals without leaking SQLAlchemy into the domain.

**Approach:** Create an ORM model in `infrastructure/models/` that maps to a `credit_proposals` table (NUMERIC(19,4) for all monetary fields), a repository with `save` and `get_by_id` async methods, and an Alembic migration. The domain entity remains SQLAlchemy-free; all mapping is confined to the repository.

## Boundaries & Constraints

**Always:**
- `domain/entities/proposal.py` — read-only; zero SQLAlchemy imports there (AD-16, AR-05)
- ORM model lives exclusively in `infrastructure/models/` using `DeclarativeBase`
- Repository receives `AsyncSession` as a parameter (never creates its own session)
- All monetary/rate columns: `NUMERIC(19,4)` in PostgreSQL (BR-17, BR-18)
- `correlation_id` column: nullable UUID on the ORM model and migration (populated by Story 2.3)
- Alembic migration chains from the `a1b2c3d4e5f6` baseline revision
- Import direction: domain ← application ← infrastructure (AD-1)

**Never:**
- No SQLAlchemy imports in `domain/` (tested by `test_import_boundaries.py`)
- No session creation inside the repository
- No `float` for any monetary value
- Do NOT modify `domain/entities/proposal.py` or `sprint-status.yaml`

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|---|---|---|---|
| Save new proposal | Valid `CreditProposal` (PENDING) | Row inserted; returned domain entity matches input | — |
| Save updates existing | `CreditProposal` with existing `proposal_id`, new `status` | Row updated in-place | — |
| Get by id — found | `proposal_id` that exists in DB | `CreditProposal` with all fields matching DB row | — |
| Get by id — not found | Unknown UUID | `None` | — |
| Decimal precision | `net_monthly_income=Decimal("9999.9999")` | DB stores and returns identical value | — |

</frozen-after-approval>

## Code Map

- `src/financial_ai/domain/entities/proposal.py` — `CreditProposal` (frozen Pydantic), `ProposalStatus` (StrEnum) — READ-ONLY
- `src/financial_ai/infrastructure/database.py` — `build_engine`, `build_session_factory` — reused by tests
- `src/financial_ai/infrastructure/models/__init__.py` — create: exports `Base`, `CreditProposalModel`
- `src/financial_ai/infrastructure/models/credit_proposal_model.py` — create: `DeclarativeBase` + `CreditProposalModel`
- `src/financial_ai/infrastructure/repositories/__init__.py` — create: exports `CreditProposalRepository`
- `src/financial_ai/infrastructure/repositories/credit_proposal_repository.py` — create: `save`, `get_by_id`, `_to_domain`, `_from_domain`
- `alembic/env.py` — update: point `target_metadata` at `Base.metadata`
- `alembic/versions/b2c3d4e5f6a7_add_credit_proposals_table.py` — create: migration chaining from `a1b2c3d4e5f6`
- `tests/unit/infrastructure/__init__.py` — create: empty
- `tests/unit/infrastructure/test_credit_proposal_model.py` — create: unit tests (no DB)
- `tests/integration/test_credit_proposal_repository.py` — create: integration tests (Docker/testcontainers)

## Tasks & Acceptance

**Execution:**
- [x] `src/financial_ai/infrastructure/models/__init__.py` — create
- [x] `src/financial_ai/infrastructure/models/credit_proposal_model.py` — create: `Base` + `CreditProposalModel`
- [x] `src/financial_ai/infrastructure/repositories/__init__.py` — create
- [x] `src/financial_ai/infrastructure/repositories/credit_proposal_repository.py` — create: `save`, `get_by_id`
- [x] `alembic/versions/b2c3d4e5f6a7_add_credit_proposals_table.py` — create: migration
- [x] `alembic/env.py` — update: `target_metadata = Base.metadata`
- [x] `tests/unit/infrastructure/__init__.py` — create: empty
- [x] `tests/unit/infrastructure/test_credit_proposal_model.py` — create: unit tests
- [x] `tests/integration/test_credit_proposal_repository.py` — create: integration tests

**Acceptance Criteria:**
- Given `CreditProposalModel.__tablename__`, then it equals `"credit_proposals"`
- Given `Base.metadata.tables`, then `"credit_proposals"` is present with all 10 columns
- Given all monetary columns, then type is `NUMERIC(precision=19, scale=4)`
- Given `_from_domain` + `_to_domain` round-trip, then all field values are preserved
- Given `pytest tests/unit/infrastructure/ -v`, then all tests pass
- Given `pytest tests/unit/test_import_boundaries.py -v`, then still passes (no domain→infra imports)
- Given Docker is available, `pytest tests/integration/test_credit_proposal_repository.py -v`, then save/get_by_id/update all pass

## Implementation Notes

Implemented 2026-11-02. All 9 tasks complete.

**Key decisions:**
- `correlation_id` added as nullable UUID on both ORM model and migration — epic context says it's stored on the proposal and populated at registration time (Story 2.3); having the column now avoids a second migration later
- `alembic/env.py` updated from `target_metadata = None` to `Base.metadata` — enables future `--autogenerate` migrations
- Repository uses `session.get()` for the upsert path (cheaper than a `SELECT` when the identity map has the row), falling back to a new `CreditProposalModel()` insert
- `_from_domain` / `_to_domain` are `@staticmethod` for easy direct testing without a live session

## Spec Change Log

## Review Triage Log

## Design Notes

**Upsert via `session.get` + `session.add`:** SQLAlchemy's identity map makes `session.get(Model, pk)` a no-DB hit when the row is already loaded in the session. For a brand-new insert, it returns `None` and we create a fresh model instance. This avoids a MERGE statement and keeps the logic portable across databases.

**Mapping pattern:** `_from_domain` and `_to_domain` are static methods that operate on the ORM row directly — no dataclass or dict intermediary. This keeps the mapping visible and avoids an extra allocation.

## Verification

**Commands:**
- `uv run pytest tests/unit/infrastructure/ -v` — expected: all tests pass
- `uv run pytest tests/unit/test_import_boundaries.py -v` — expected: all tests pass (no new forbidden imports)
- `uv run pytest tests/integration/test_credit_proposal_repository.py -v` — expected: SKIPPED (no Docker) or all pass (Docker available)
