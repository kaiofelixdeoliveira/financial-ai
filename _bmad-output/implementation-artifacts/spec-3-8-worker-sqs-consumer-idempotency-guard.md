---
title: 'Story 3.8 — Worker SQS Consumer & Idempotency Guard'
type: 'feature'
created: '2026-11-03'
status: 'done'
route: 'oneshot'
review_loop_iteration: 0
context: []
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** The Worker polls SQS but its `_handle_message` is a no-op stub; credit analysis messages are discarded unprocessed, so no analysis ever runs.

**Approach:** Replace the stub with a real handler that (1) claims the `CreditAnalysis` row atomically via `UPDATE WHERE status='PENDING'` as an idempotency guard, (2) fetches the proposal and active credit policy, (3) invokes `CreditAnalysisAgent.run()` under a `Semaphore(5)`, (4) commits the result status to DB, and (5) deletes the SQS message — in that order. Add a `claim_for_processing` method to `CreditAnalysisRepository`. Inject all dependencies (engine, repos, agent factory) in `main()`. Do not make autonomous credit decisions; the agent is advisory only.

</frozen-after-approval>

## Implementation Notes

- Added `claim_for_processing` (PENDING→PROCESSING) and `update_status` to `CreditAnalysisRepository`
- Created `src/financial_ai/worker/message_handler.py` with `MessageHandler` class (session_factory, analysis_repo, proposal_repo, agent_factory, semaphore)
- Updated `worker/main.py`: removed stub `_handle_message`, added `_delete_message`, `_process_message`, updated `_run_loop` to accept handler, wired up all deps in `main()`, added `engine.dispose()` on shutdown
- Poison-pill guard added: `handle()` catches `KeyError`/`ValueError` on parse and returns normally (caller deletes)
- SQS deletion happens only after `handle()` returns normally — DB commit precedes it per AD-15
- Semaphore(5) is created in `main()` and shared across all concurrent tasks (AR-09)
- Existing `test_worker_main.py` updated to match new signatures; 2 new parsing tests added

## Review Triage Log

- **medium / patched** — Weak assertion in `test_deletes_messages_after_processing`; added `sqs.delete_message.assert_called_once_with(...)`.
- **false** — Missing `synchronize_session=False`: sessions are fresh per operation (no loaded identity map); same pattern as `credit_proposal_repository.py` already in the codebase.
- **medium / patched** — Engine never disposed on shutdown; added `await engine.dispose()` in `finally` block after `_run_loop`.
- **medium / patched** — Poison-pill messages looping forever; added early `try/except (KeyError, ValueError)` in `handle()` to return normally on parse errors.
- **medium / deferred** — Analysis stuck in PROCESSING when final-commit fails; fix requires recovery mechanism (timeout-based PROCESSING→PENDING reset or DLQ processing) — out of scope for Story 3.8.
- **low / rejected** — Agent recompiled per message: performance optimization, not a correctness bug; caching adds complexity beyond this story's scope.
- **low / patched** — Unused `pytest` import removed from `test_message_handler.py`.
- **low / patched** — Dead `await asyncio.sleep(0)` removed from `test_worker_main.py::test_deletes_messages_after_processing`.

