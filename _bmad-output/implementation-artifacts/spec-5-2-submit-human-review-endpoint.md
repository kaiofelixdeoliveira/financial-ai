---
title: 'Submit Human Review Endpoint'
type: 'feature'
created: '2026-11-03'
status: 'in-progress'
route: 'oneshot'
review_loop_iteration: 0
context: []
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** Proposals flagged REQUIRES_REVIEW have no mechanism for a human analyst to record their decision and justification — leaving the case permanently open with no closure path.

**Approach:** Add `POST /proposals/{proposal_id}/reviews` that validates inputs, checks the proposal and analysis exist and are in the right state, and INSERTs a `HumanReview` record.

</frozen-after-approval>

## Implementation Notes

- Route: `POST /proposals/{proposal_id}/reviews`
- Request body: `analysis_id` (UUID), `reviewer_id` (str), `reviewer_role` (ANALYST|MANAGER|COMPLIANCE), `decision` (APPROVED|REJECTED|ESCALATED), `justification` (str, min 10 chars)
- Response 201: `{"review_id", "proposal_id", "analysis_id", "reviewer_role", "decision", "created_at"}` — `reviewer_id` omitted from response body per security boundary
- 404 PROPOSAL_NOT_FOUND — proposal not in credit_proposals
- 409 ANALYSIS_NOT_COMPLETED — analysis.status != COMPLETED
- 422 VALIDATION_ERROR — missing/invalid fields
- 422 ANALYSIS_PROPOSAL_MISMATCH — analysis_id not owned by proposal_id
- Auth: X-API-Key middleware (already global via ApiKeyMiddleware)
- Atomicity: single session.begin() for the INSERT; audit_event deferred (no model exists)
- Uses CreditAnalysisRepository.get_by_id() (new method) + HumanReviewRepository.save()
- Use case: `SubmitHumanReviewUseCase` in `application/submit_human_review.py`
- Router update: add POST route to existing `api/routers/reviews.py`

## Verification

**Commands:**
- `uv run --no-sync pytest tests/unit/application/test_submit_human_review.py tests/unit/api/test_reviews_post.py -v` -- expected: all tests pass
- `uv run --no-sync pytest tests/unit/ -v` -- expected: no regressions

## Spec Change Log

## Review Triage Log
