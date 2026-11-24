---
title: 'Story 2.3 — Register Credit Proposal Endpoint (POST /proposals)'
type: 'feature'
created: '2026-11-03'
status: 'done'
route: 'oneshot'
review_loop_iteration: 0
context: []
baseline_commit: 'NO_VCS'
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** Analysts cannot submit new credit proposals — there is no HTTP endpoint to register them, even though the domain entity (Story 2.1) and persistence layer (Story 2.2) are complete.

**Approach:** Add `POST /proposals` that validates input via `CreditProposal` domain entity, generates a `correlation_id` UUID, persists via `CreditProposalRepository`, and returns `{"proposal_id": "..."}` with HTTP 201. An `application/register_proposal.py` use case orchestrates domain creation and repository save; the router delegates to it. Auth is enforced by the E1 `ApiKeyMiddleware` (not duplicated here).

## Boundaries & Constraints

**Always:**
- Route handler in `api/routers/proposals.py`; application service in `application/register_proposal.py`
- Import direction: domain ← application ← infrastructure ← api (AD-1)
- `application/` must not import `financial_ai.infrastructure`, `financial_ai.api`, or `financial_ai.worker`
- API request schema (`CreateProposalRequest`) confined to `api/schemas/proposal.py`
- Domain entity validation is the authority on business rules; API schema only coerces types
- `correlation_id` (UUIDv4) generated in the use case at registration time; stored on the ORM row via repository
- Error shape on all 4xx/5xx: `{"error": {"code": "SCREAMING_SNAKE", "message": "...", "trace_id": ""}}`
- `trace_id` is empty string until Story 1.8 (OTEL) wires it up

**Never:**
- Do NOT modify `domain/entities/proposal.py` or `sprint-status.yaml`
- No `float` for any monetary value

</frozen-after-approval>

## Code Map

- `src/financial_ai/domain/entities/proposal.py` — `CreditProposal` (frozen), `ProposalStatus` — READ-ONLY
- `src/financial_ai/infrastructure/repositories/credit_proposal_repository.py` — `save(session, proposal, *, correlation_id=None)` — UPDATE: add keyword arg
- `src/financial_ai/api/schemas/__init__.py` — CREATE: empty
- `src/financial_ai/api/schemas/proposal.py` — CREATE: `CreateProposalRequest`
- `src/financial_ai/application/register_proposal.py` — CREATE: `RegisterProposalUseCase`
- `src/financial_ai/api/routers/proposals.py` — CREATE: `POST /proposals`
- `src/financial_ai/api/main.py` — UPDATE: include proposals router + RequestValidationError handler
- `tests/unit/api/test_proposals.py` — CREATE: endpoint unit tests
- `tests/unit/application/test_register_proposal.py` — CREATE: use case unit tests

## Tasks & Acceptance

**Execution:**
- [x] `src/financial_ai/api/schemas/__init__.py` — create
- [x] `src/financial_ai/api/schemas/proposal.py` — create: `CreateProposalRequest`
- [x] `src/financial_ai/application/register_proposal.py` — create: `RegisterProposalUseCase`
- [x] `src/financial_ai/infrastructure/repositories/credit_proposal_repository.py` — update: `save(..., correlation_id=None)`
- [x] `src/financial_ai/api/routers/proposals.py` — create: router
- [x] `src/financial_ai/api/main.py` — update: include router + validation handler
- [x] `tests/unit/api/test_proposals.py` — create: endpoint tests
- [x] `tests/unit/application/test_register_proposal.py` — create: use case tests

**Acceptance Criteria:**
- Given valid JSON body, then `POST /proposals` returns 201 with `{"proposal_id": "<uuid>"}` and the ID is a valid UUID
- Given domain-invalid input (e.g., `net_monthly_income: -1`), then returns 422 with `{"error": {"code": ..., "message": ..., "trace_id": ...}}`
- Given missing required field, then returns 422 with error shape
- Given `pytest tests/unit/api/test_proposals.py -v`, then all tests pass
- Given `pytest tests/unit/application/test_register_proposal.py -v`, then all tests pass
- Given `pytest tests/unit/test_import_boundaries.py -v`, then still passes

## Implementation Notes

Implemented 2026-11-03.

**Key decisions:**
- `RegisterProposalUseCase` uses `Any` for repo and session_factory params — consistent with `outbox_relay.py` pattern, avoids importing infrastructure
- `correlation_id` generated in use case, passed as keyword arg to `repo.save()` — backward-compatible (default None)
- `RequestValidationError` handler added to `main.py` alongside existing `Exception` handler — keeps error shape consistent for FastAPI schema failures
- Domain `ValidationError` caught in router, returned as 422 — domain rules enforced properly

## Spec Change Log

## Review Triage Log

## Design Notes

**Two validation layers:** FastAPI validates that the request body is parseable (`CreateProposalRequest`). The domain entity (`CreditProposal`) validates business rules (positive amounts, rate range, no float). The domain layer is authoritative; the API schema is thin.

**correlation_id ownership:** The use case generates the `correlation_id` and threads it through to the ORM row. The domain entity intentionally has no `correlation_id` field (it's a cross-cutting infrastructure concern). Story 1.8 will use it for trace propagation.

## Verification

**Commands:**
- `uv run pytest tests/unit/api/test_proposals.py -v` — expected: all pass
- `uv run pytest tests/unit/application/test_register_proposal.py -v` — expected: all pass
- `uv run pytest tests/unit/test_import_boundaries.py -v` — expected: all pass
- `uv run pytest tests/unit/ -v` — expected: no new failures
