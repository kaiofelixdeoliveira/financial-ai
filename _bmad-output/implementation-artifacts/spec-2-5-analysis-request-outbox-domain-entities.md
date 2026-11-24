---
title: 'Story 2.5 — Analysis Request & Outbox Domain Entities'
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

**Problem:** No `CreditAnalysis` or `OutboxEvent` domain entities exist. Story 2.6 (analysis endpoint with transactional outbox) cannot be built without frozen, validated domain objects representing the analysis lifecycle and the outbox relay state.

**Approach:** Create `AnalysisStatus` and `OutboxEventStatus` StrEnums and `CreditAnalysis` / `OutboxEvent` frozen Pydantic BaseModels in `financial_ai/domain/entities/analysis.py`. Add unit tests covering all state enum values, construction, validation, and confirming no ambiguous overlap between proposal status values and analysis status values.

## Boundaries & Constraints

**Always:**
- `domain/entities/` package must stay clean: zero imports from `infrastructure`, `application`, `api`, `worker`, or external frameworks (boto3, sqlalchemy, langchain, fastapi, structlog, opentelemetry)
- Use `pydantic.BaseModel` with `frozen=True` via `ConfigDict(frozen=True)`
- `analysis_id` and `event_id` are system-generated UUID v4 (`default_factory=uuid4`)
- `proposal_id` is a required UUID linking to `CreditProposal`
- `OutboxEvent.correlation_id` is a required UUID (supplied by the use case from `CreditProposal.correlation_id`)
- Python stdlib only in `domain/`: `datetime`, `enum`, `uuid`, `typing` — plus `pydantic`

**Never:**
- No SQLAlchemy imports
- No persistence, no config loading, no async code
- Do NOT modify `proposal.py` or any existing domain files
- No repository ports or application layer code — those are Story 2.6/2.2

## I/O & Edge-Case Matrix

| Scenario | Input | Expected Output |
|---|---|---|
| Construct CreditAnalysis with proposal_id | Valid UUID | `CreditAnalysis` with auto `analysis_id`, `status=PENDING`, `created_at`, `updated_at` |
| Construct OutboxEvent with all required fields | analysis_id, proposal_id, correlation_id UUIDs | `OutboxEvent` with auto `event_id`, `status=PENDING`, `retry_count=0`, `max_retries=3`, nulls for optional fields |
| Missing proposal_id on CreditAnalysis | Omit `proposal_id` | `ValidationError` naming the missing field |
| Missing analysis_id on OutboxEvent | Omit `analysis_id` | `ValidationError` naming the missing field |
| retry_count < 0 | `retry_count=-1` | `ValidationError` |
| max_retries < 1 | `max_retries=0` | `ValidationError` |
| Mutate frozen CreditAnalysis | `obj.status = ...` | `ValidationError` (frozen model) |
| Mutate frozen OutboxEvent | `obj.status = ...` | `ValidationError` (frozen model) |

</frozen-after-approval>

## Code Map

- `src/financial_ai/domain/entities/analysis.py` — create: `AnalysisStatus` StrEnum, `OutboxEventStatus` StrEnum, `CreditAnalysis` frozen BaseModel, `OutboxEvent` frozen BaseModel
- `src/financial_ai/domain/entities/__init__.py` — update: add `CreditAnalysis`, `OutboxEvent`, `AnalysisStatus`, `OutboxEventStatus` exports
- `tests/unit/domain/test_analysis.py` — create: unit tests covering all ACs

## Tasks & Acceptance

**Execution:**

- [x] `src/financial_ai/domain/entities/analysis.py` — create: `AnalysisStatus` (4 values), `OutboxEventStatus` (3 values), `CreditAnalysis`, `OutboxEvent`
- [x] `src/financial_ai/domain/entities/__init__.py` — update: add new exports
- [x] `tests/unit/domain/test_analysis.py` — create: unit tests covering every row in the I/O Matrix

**Acceptance Criteria:**

- Given a valid `proposal_id`, when `CreditAnalysis(proposal_id=uuid)` is constructed, then it succeeds with `analysis_id` as UUID, `status == AnalysisStatus.PENDING`, `created_at` and `updated_at` as timezone-aware datetimes
- Given a valid `analysis_id`, `proposal_id`, `correlation_id`, when `OutboxEvent(...)` is constructed, then it succeeds with `event_id` as UUID, `status == OutboxEventStatus.PENDING`, `retry_count == 0`, `max_retries == 3`, optional fields as `None`
- Given `proposal_id` is absent from `CreditAnalysis`, when constructed, then `ValidationError` is raised
- Given `retry_count=-1`, when `OutboxEvent(...)` is constructed, then `ValidationError` is raised
- Given `max_retries=0`, when `OutboxEvent(...)` is constructed, then `ValidationError` is raised
- Given a constructed entity, when any field is mutated, then `ValidationError` is raised (frozen)
- Given `AnalysisStatus` values and `ProposalStatus` values, then the non-PENDING values in each set are disjoint (no accidental string overlap on PROCESSING, COMPLETED, FAILED vs ANALYSIS_REQUESTED, etc.)
- Given `pytest tests/unit/test_import_boundaries.py` runs, then it still passes

## Implementation Notes

Implemented 2026-11-01. All tasks complete; tests pass.

## Spec Change Log

## Review Triage Log
