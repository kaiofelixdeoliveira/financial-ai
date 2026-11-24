---
title: 'Story 2.4 — Query Proposal Status Endpoint (GET /proposals/{proposal_id})'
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

**Problem:** Analysts need to check the current status and details of a registered credit proposal. No query endpoint exists yet.

**Approach:** Add `GET /proposals/{proposal_id}` backed by a `QueryProposalUseCase` in the application layer. The use case calls an abstract port; the API router provides a session-aware adapter that bridges the existing session-based `CreditProposalRepository` to the port. Auth via `X-API-Key` enforced per-request through a FastAPI dependency.

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|---|---|---|---|
| Found | Valid UUID matching a DB row | 200 + full proposal JSON | — |
| Not found | UUID with no matching row | 404 + `{"error": {"code": "PROPOSAL_NOT_FOUND", ...}}` | raised by use case, caught in router |
| No API key | Missing `X-API-Key` header | 401 + `{"error": {"code": "UNAUTHORIZED", ...}}` | raised by auth dependency |
| Wrong API key | `X-API-Key` value ≠ configured key | 401 + `{"error": {"code": "UNAUTHORIZED", ...}}` | raised by auth dependency |
| Invalid UUID | Malformed path param | 422 (FastAPI validation) | FastAPI built-in |

</frozen-after-approval>

## Implementation Notes

Implemented 2026-11-03.

**Design:**
- `AbstractCreditProposalRepository` port in `application/ports/` — no SQLAlchemy imports (passes import boundary test)
- `QueryProposalUseCase` in `application/` — raises `ProposalNotFoundError` on miss
- `_SessionAwareProposalRepo` adapter in `api/routers/proposals.py` — wraps session-based `CreditProposalRepository` with a session_factory; lives in api/ where SQLAlchemy imports are allowed
- Auth dependency `_require_api_key` raises `HTTPException(401)` with error-shape dict in `detail`
- HTTPException handler added to `main.py` to unwrap `detail` into the canonical error shape
- Decimal fields serialized as strings to preserve precision

**Files changed:**
- `src/financial_ai/application/ports/credit_proposal_repository.py` — created (abstract port)
- `src/financial_ai/application/query_proposal.py` — created (use case)
- `src/financial_ai/api/routers/proposals.py` — created (GET route, adapter, auth dep)
- `src/financial_ai/api/main.py` — added `api_key` to app.state, HTTPException handler, router include
- `tests/unit/application/test_query_proposal.py` — created
- `tests/unit/api/test_proposals.py` — created

## Spec Change Log

## Review Triage Log

- `low` PATCHED — `_SessionAwareProposalRepo.__init__` `session_factory` untyped. Added `Any` annotation.
- `low` PATCHED — `ProposalNotFoundError` message was bare UUID string. Changed to human-readable `f"Proposal {id} not found"`.
- `false` — `_serialize_proposal` manual field list. Current `CreditProposal` has no `correlation_id` field (it lives only on the DB model); Decimal fields require string serialization; list is intentionally explicit.
- `medium` PATCHED — 422 test app lacked `RequestValidationError` handler; test didn't verify error body shape. Added handler and body assertion.
- `low` REJECTED — `@pytest.mark.asyncio` redundant with `asyncio_mode=AUTO`. Harmless; reject per policy.
- `defer` — No integration test skeleton for the adapter path. Requires Docker; out of scope for unit suite.

## Verification

**Commands:**
- `uv run --no-sync pytest tests/unit/application/test_query_proposal.py -v` — expected: all pass
- `uv run --no-sync pytest tests/unit/api/test_proposals.py -v` — expected: all pass
- `uv run --no-sync pytest tests/unit/test_import_boundaries.py -v` — expected: all pass (application/ still clean)
- `uv run --no-sync pytest tests/unit/ -v` — expected: all unit tests pass
