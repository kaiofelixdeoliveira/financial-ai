---
title: 'Story 2.7 — Outbox Relay Background Task'
type: 'feature'
created: '2026-11-02'
status: 'done'
route: 'dispatch'
review_loop_iteration: 0
context: []
baseline_commit: 'NO_VCS'
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** `OutboxEvent` rows with `status=PENDING` accumulate in the DB but nothing publishes them to SQS. Without the relay, the transactional outbox pattern is incomplete and analyses never reach the worker.

**Approach:** Build an `OutboxRelay` application service that loops: lease PENDING outbox events via SELECT FOR UPDATE SKIP LOCKED, publish each to SQS, mark PUBLISHED on success or FAILED on repeated error. Run it as a background `asyncio.Task` inside the FastAPI `lifespan`.

## Boundaries & Constraints

**Always:**
- `application/` imports only `domain/` and `application/ports/` — never infrastructure or API
- `OutboxRepository` port in `application/ports/` is an ABC; the SQLAlchemy impl lives in `infrastructure/`
- SELECT FOR UPDATE SKIP LOCKED to prevent double-publish across relay restarts
- Mark PUBLISHED only after confirmed SQS `send_message` call returns (no exceptions)
- SQS call via `asyncio.to_thread()` to avoid blocking the event loop
- SQS payload: `{"analysisId": "<uuid>", "proposalId": "<uuid>", "correlationId": "<uuid>"}`
- `OutboxEventStatus.FAILED` set only when `retry_count >= max_retries`; otherwise keep PENDING for retry
- Alembic migration for `outbox_event` table; update `alembic/env.py` with ORM metadata

**Never:**
- Do NOT modify `domain/entities/` or `worker/main.py`
- Do NOT import SQLAlchemy in `application/` layer
- Do NOT delete or mutate domain entity objects — use ORM models in infrastructure only
- Do NOT modify `sprint-status.yaml`

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|---|---|---|---|
| Happy path publish | 1 PENDING event in DB | SQS `send_message` called; row updated to PUBLISHED | N/A |
| SQS publish fails, retry_count < max_retries | 1 PENDING event, publish throws | `retry_count += 1`, status stays PENDING | Log error, mark failed-retry |
| SQS publish fails, retry_count >= max_retries | retry_count == max_retries-1 | `retry_count += 1`, status → FAILED | Log error, mark FAILED |
| No PENDING events | Empty DB | Sleep `poll_interval` seconds, loop again | N/A |
| Shutdown signal | `shutdown_event` set mid-sleep | Loop exits; in-flight batch finishes | Graceful |
| Concurrent relay instances | Multiple relay tasks race | SKIP LOCKED prevents double-publish | Other instance skips locked rows |

</frozen-after-approval>

## Code Map

- `src/financial_ai/domain/entities/analysis.py` — `OutboxEvent`, `OutboxEventStatus` (read-only reference)
- `src/financial_ai/application/ports/outbox_repository.py` — NEW: `OutboxRepository` ABC with `fetch_pending`, `mark_published`, `mark_failed`
- `src/financial_ai/application/outbox_relay.py` — NEW: `OutboxRelay` class; `async def run(shutdown_event)` loop
- `src/financial_ai/infrastructure/persistence/__init__.py` — NEW: package marker
- `src/financial_ai/infrastructure/persistence/models/__init__.py` — NEW: re-exports `Base`, `OutboxEventModel`
- `src/financial_ai/infrastructure/persistence/models/outbox_event.py` — NEW: `Base`, `OutboxEventModel` SQLAlchemy ORM
- `src/financial_ai/infrastructure/persistence/repositories/__init__.py` — NEW: package marker
- `src/financial_ai/infrastructure/persistence/repositories/outbox_repository.py` — NEW: `SqlAlchemyOutboxRepository(OutboxRepository)`
- `alembic/versions/<rev>_add_outbox_event.py` — NEW: migration creating `outbox_event` table
- `alembic/env.py` — UPDATE: import `Base.metadata`, set `target_metadata`
- `src/financial_ai/api/main.py` — UPDATE: add `lifespan` context manager that starts/stops relay task
- `src/financial_ai/infrastructure/database.py` — read-only reference; `build_engine`, `build_session_factory`
- `src/financial_ai/infrastructure/config.py` — read-only; `AppConfig` has `DATABASE_URL`, `SQS_QUEUE_URL`, `AWS_DEFAULT_REGION`
- `tests/unit/application/__init__.py` — NEW: package marker
- `tests/unit/application/test_outbox_relay.py` — NEW: unit tests for relay (mocked repo + SQS)

## Tasks & Acceptance

**Execution:**
- [ ] `src/financial_ai/infrastructure/persistence/models/outbox_event.py` — create `Base` (DeclarativeBase) and `OutboxEventModel` with all OutboxEvent columns
- [ ] `src/financial_ai/infrastructure/persistence/models/__init__.py` — create: export `Base`, `OutboxEventModel`
- [ ] `src/financial_ai/infrastructure/persistence/__init__.py` — create: empty package marker
- [ ] `src/financial_ai/infrastructure/persistence/repositories/outbox_repository.py` — create `SqlAlchemyOutboxRepository` implementing `fetch_pending`, `mark_published`, `mark_failed`
- [ ] `src/financial_ai/infrastructure/persistence/repositories/__init__.py` — create: empty package marker
- [ ] `src/financial_ai/application/ports/outbox_repository.py` — create `OutboxRepository` ABC
- [ ] `src/financial_ai/application/outbox_relay.py` — create `OutboxRelay` with `run(shutdown_event)`
- [ ] `alembic/env.py` — update `target_metadata` to use `Base.metadata`
- [ ] `alembic/versions/<new_rev>_add_outbox_event.py` — create migration for `outbox_event` table
- [ ] `src/financial_ai/api/main.py` — add `lifespan` asynccontextmanager that starts relay task
- [ ] `tests/unit/application/__init__.py` — create package marker
- [ ] `tests/unit/application/test_outbox_relay.py` — create relay unit tests

**Acceptance Criteria:**
- Given a PENDING OutboxEvent row, when relay runs one cycle, then `send_message` is called with `{"analysisId": ..., "proposalId": ..., "correlationId": ...}` and row status is PUBLISHED
- Given SQS raises an exception and `retry_count < max_retries`, when relay marks failed, then `retry_count` increments and status remains PENDING
- Given SQS raises an exception and `retry_count == max_retries - 1`, when relay marks failed, then status is FAILED
- Given no PENDING rows, when relay runs, then it sleeps `poll_interval` seconds without calling SQS
- Given `shutdown_event.is_set()`, when relay loop checks, then it exits without starting a new batch
- Given `pytest tests/unit/application/ -v`, then all tests pass
- Given `pytest tests/unit/ -v`, then pre-existing tests still pass (no regressions)

## Implementation Notes

## Spec Change Log

## Review Triage Log

## Verification

**Commands:**
- `uv run pytest tests/unit/application/ -v` -- expected: all relay tests pass
- `uv run pytest tests/unit/ -v` -- expected: all unit tests pass (no regressions)
