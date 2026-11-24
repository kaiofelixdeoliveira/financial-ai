---
title: 'Story 1.7 — API Authentication Middleware'
type: 'feature'
created: '2026-11-03'
status: 'done'
route: 'oneshot'
review_loop_iteration: 0
context: []
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** The FastAPI app (Story 1.5) has no authentication; all endpoints are accessible without credentials, violating the Epic 1 security requirement.

**Approach:** Add `X-API-Key` header authentication as Starlette `BaseHTTPMiddleware` in `api/middleware/auth.py`; exempt `/health/live` and `/health/ready`; store the expected key in `app.state` during lifespan so the middleware needs no direct config import.

</frozen-after-approval>

## Implementation Notes

Implemented 2026-11-03.

- Created `src/financial_ai/api/middleware/__init__.py` (empty package init)
- Created `src/financial_ai/api/middleware/auth.py`: `ApiKeyMiddleware(BaseHTTPMiddleware)` exempts `/health/live` and `/health/ready`; reads `request.app.state.api_key` (set during lifespan, not imported from config, so middleware has zero domain/application imports)
- Updated `src/financial_ai/api/main.py`: stores `config.API_KEY.get_secret_value()` as `app.state.api_key` in lifespan; registers `app.add_middleware(ApiKeyMiddleware)`
- Created `tests/unit/api/test_auth_middleware.py`: 9 tests (3 exempt-path, 3 protected-path, 3 response-shape) — all PASSED
- Full unit suite: 212 passed (no regressions)

## Spec Change Log

## Review Triage Log

| ID | Source | Claim | Verdict | Evidence | Route |
|----|--------|-------|---------|----------|-------|
| BH-1 | Blind Hunter | `_UNAUTHORIZED` mutable dict risks cross-request state mutation | false | `JSONResponse` serializes content to JSON bytes in `__init__`; original dict is never retained or mutated by the response machinery | reject |
| BH-2 | Blind Hunter | Unused `JSONResponse` import in test file | medium | Confirmed: import present, never referenced | patch — removed import |
| BH-3 | Blind Hunter | No test for empty-string `X-API-Key` | low | Logic handles it correctly (`not api_key` catches `""`), but gap in coverage | patch — added `test_empty_key_returns_401` |
| BH-4 | Blind Hunter | No `WWW-Authenticate` header on 401 | false | RFC 7235 recommends but does not require it; omission is deliberate per epic constraints | defer |
| BH-5 | Blind Hunter | `app.state.api_key` accessed without guard; misconfigured app yields 500 | low | Lifespan always sets the key; every test fixture sets `app.state.api_key` explicitly; no realistic path to AttributeError in production or test | defer |

## Verification

**Commands:**
- `uv run pytest tests/unit/api/test_auth_middleware.py -v` -- expected: all pass
- `uv run pytest tests/unit/ -v` -- expected: no regressions
