---
title: 'Worker Service Entry Point'
type: 'feature'
created: '2026-11-02'
status: 'done'
route: 'oneshot'
review_loop_iteration: 0
baseline_commit: 'NO_VCS'
context: []
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** `worker/main.py` is a stub that returns immediately, leaving SQS messages unprocessed and providing no graceful shutdown mechanism.

**Approach:** Replace the stub with an async SQS long-poll loop. SIGTERM/SIGINT sets a shutdown flag; the loop exits cleanly once in-flight handler tasks finish. All messages in Epic 1 are unrecognised — they are logged and left on the queue to redeliver (never deleted). No business processing is added here.

</frozen-after-approval>

## Implementation Notes

- `_sqs_client` is a module-level singleton (thread-safe per boto3 docs); never recreated per message.
- SQS calls dispatched via `asyncio.to_thread()` to avoid blocking the event loop.
- `loop.add_signal_handler` used where available (Linux/Mac); falls back to `signal.signal` on Windows where the asyncio API is not implemented.
- `_run_loop` extracted as a standalone coroutine so tests can inject a pre-set `shutdown_event` without needing to cancel the loop externally.
- Messages are NOT deleted from the queue — visibility timeout expiry causes redelivery.
- `asyncio.gather(*active_tasks, return_exceptions=True)` awaited after the shutdown flag is set to ensure in-flight handlers complete before the process exits.

## Spec Change Log

## Review Triage Log

## Verification

**Commands:**
- `uv run pytest tests/unit/worker/ -v` -- expected: all tests pass
