---
title: 'Story 3.9 — Analysis Result Persistence & Audit Events'
type: 'feature'
created: '2026-11-04'
status: 'done'
route: 'dispatch'
review_loop_iteration: 0
context: []
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** The Worker runs the agent and marks an analysis COMPLETED but discards the recommendation text, agent metrics, and intermediate findings; there is no audit trail for completed analyses.

**Approach:** Add three new tables (`agent_execution`, `agent_finding`, `audit_event`) plus two result columns to `credit_analysis`; wrap all five writes in one atomic transaction committed via `AnalysisResultRepository.persist_result()`; wire the repository into `MessageHandler.handle()` so the COMPLETED path persists results before the caller deletes the SQS message.

## Boundaries & Constraints

**Always:**
- All 5 writes in one `session.begin()` transaction; partial commits are not allowed
- `credit_analysis` result columns are write-once: UPDATE only if `status = 'PROCESSING'`; if the row is already COMPLETED, return False and skip all remaining writes
- `audit_event` is INSERT-only: no update or delete method on its repository
- SQS `delete_message` is called by the outer caller only after `handle()` returns normally — never before the DB transaction commits (AD-15)
- LangGraph `langgraph.*` tables are outside this transaction
- `result_repo` is optional on `MessageHandler.__init__()` (default=None) so existing tests continue to pass unmodified; when None, the COMPLETED path falls back to `update_status`

**Never:**
- Modify domain entities (`analysis.py`, `proposal.py`, `credit_policy.py`, `credit_analysis_agent.py`)
- Modify `alembic/env.py` or `src/financial_ai/infrastructure/models/__init__.py`
- Change the FAILED path in MessageHandler (still uses `update_status`)
- Call SQS `delete_message` inside `persist_result` or the transaction block

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| COMPLETED happy path | analysis status=PROCESSING, valid recommendation | 5 rows written atomically, True returned; credit_analysis.status=COMPLETED, credit_proposal.status=ANALYSIS_COMPLETED | any exception rolls back all 5 writes |
| Write-once guard | analysis status=COMPLETED | persist_result returns False, no writes performed | — |
| FAILED path | agent raises or proposal/policy missing | only update_status(FAILED) called; persist_result never invoked | — |
| result_repo not injected | MessageHandler(..., result_repo=None) | falls back to existing update_status(COMPLETED); backward-compat | — |
| Empty recommendation text | recommendation_text="" | stores empty string; still writes all 5 rows | — |

</frozen-after-approval>

## Code Map

- `src/financial_ai/infrastructure/models/base.py` — Base DeclarativeBase; new models must import and inherit from it
- `src/financial_ai/infrastructure/models/credit_analysis_model.py` — CreditAnalysisModel; no ORM mapping for new columns (recommendation_text, completed_at); use `sqlalchemy.text()` for the write-once UPDATE to avoid dependency on unmapped columns
- `src/financial_ai/infrastructure/models/credit_proposal_model.py` — CreditProposalModel; reuse for core UPDATE status='ANALYSIS_COMPLETED'
- `src/financial_ai/infrastructure/repositories/credit_analysis_repository.py` — keep existing update_status; FAILED path still uses it; not modified by this story
- `src/financial_ai/worker/message_handler.py` — MessageHandler; add `result_repo` optional param; add `time.monotonic()` timing; wire persist_result for COMPLETED path
- `alembic/versions/c3d4e5f6a7b8_add_credit_analysis.py` — latest head revision `c3d4e5f6a7b8`; new migration uses it as down_revision
- `src/financial_ai/application/credit_analysis_agent.py` — AnalysisRecommendation(recommendation_text: str, tool_calls_count: int); no extension needed
- `src/financial_ai/domain/entities/credit_policy.py` — CreditPolicy Pydantic model; serialize via `.model_dump_json()` for policy_snapshot JSONB

## Tasks & Acceptance

**Execution:**
- [ ] `alembic/versions/d4e5f6a7b8c9_story_3_9_analysis_result_persistence.py` — CREATE migration: revision=d4e5f6a7b8c9, down_revision=c3d4e5f6a7b8; op.add_column credit_analysis (recommendation_text TEXT nullable, completed_at TIMESTAMPTZ nullable); op.create_table agent_execution (execution_id UUID PK, analysis_id UUID NOT NULL, model_version TEXT nullable, prompt_version TEXT nullable, input_tokens INT nullable, output_tokens INT nullable, tools_called_sequence JSONB NOT NULL, duration_ms INT NOT NULL, policy_snapshot JSONB NOT NULL, created_at TIMESTAMPTZ NOT NULL); op.create_table agent_finding (finding_id UUID PK, analysis_id UUID NOT NULL, finding_type VARCHAR(50) NOT NULL, severity VARCHAR(20) NOT NULL, description TEXT NOT NULL, source_tool VARCHAR(100) NOT NULL, created_at TIMESTAMPTZ NOT NULL); op.create_table audit_event (event_id UUID PK, analysis_id UUID NOT NULL, event_type VARCHAR(50) NOT NULL, created_at TIMESTAMPTZ NOT NULL); add indexes on analysis_id for all three new tables
- [ ] `src/financial_ai/infrastructure/persistence/models/agent_execution.py` — CREATE: AgentExecutionModel(Base) with columns matching migration; import Base from `financial_ai.infrastructure.models.base`
- [ ] `src/financial_ai/infrastructure/persistence/models/agent_finding.py` — CREATE: AgentFindingModel(Base) with columns matching migration
- [ ] `src/financial_ai/infrastructure/persistence/models/audit_event.py` — CREATE: AuditEventModel(Base) with columns matching migration
- [ ] `src/financial_ai/infrastructure/persistence/repositories/analysis_result_repository.py` — CREATE: AnalysisResultRepository.persist_result(session, analysis_id, proposal_id, recommendation, policy, duration_ms) → bool; executes in order: (1) text() UPDATE credit_analysis WHERE status='PROCESSING', RETURNING analysis_id — if no row returned, return False and skip; (2) INSERT AgentExecutionModel (tools_called_sequence=[], policy_snapshot=json.loads(policy.model_dump_json())); (3) INSERT AgentFindingModel (finding_type="RECOMMENDATION", severity="INFO", description=recommendation.recommendation_text, source_tool="credit_analysis_agent"); (4) INSERT AuditEventModel (event_type="ANALYSIS_COMPLETED"); (5) core UPDATE CreditProposalModel status="ANALYSIS_COMPLETED"; return True
- [ ] `src/financial_ai/worker/message_handler.py` — UPDATE: add `result_repo: AnalysisResultRepository | None = None` to __init__; add `import time`; in handle(), record `_start = time.monotonic()` before agent.run(); after agent succeeds, compute `duration_ms = int((time.monotonic() - _start) * 1000)`; if result_repo is not None: open new session.begin() and call await result_repo.persist_result(...); elif result_repo is None: open session.begin() and call update_status(COMPLETED) [existing fallback]; FAILED path unchanged
- [ ] `tests/unit/infrastructure/test_analysis_result_repository.py` — CREATE: tests for persist_result — (1) all 5 writes executed in order on happy path; (2) write-once guard returns False and skips writes; (3) agent_finding INSERT called with RECOMMENDATION/INFO data
- [ ] `tests/unit/worker/test_message_handler_persistence.py` — CREATE: tests for MessageHandler with result_repo injected — (1) persist_result called on success, update_status NOT called; (2) FAILED path: persist_result NOT called, update_status called with FAILED; (3) backward-compat: result_repo=None → update_status(COMPLETED) called

**Acceptance Criteria:**
- Given analysis status=PROCESSING, when persist_result is called, all 5 tables are written atomically and True is returned
- Given analysis status=COMPLETED, when persist_result is called, no writes occur and False is returned
- Given agent raises an exception, when handle() runs with result_repo set, then update_status(FAILED) is called and persist_result is not called
- Given result_repo=None in MessageHandler, when handle() completes successfully, then update_status(COMPLETED) is called (backward-compat; existing tests unbroken)
- Given pytest tests/unit/ -q, then all tests pass with 0 failures

## Implementation Notes

## Spec Change Log

## Review Triage Log

| ID | Source | Finding | Verdict | Disposition |
|----|--------|---------|---------|-------------|
| E1 | Edge Hunter | `str(analysis_id)` for UUID param — asyncpg rejects string | CONFIRMED HIGH | patched: pass UUID object directly |
| E2 | Verification Gap + Edge Hunter | `persist_result` returns False, `handle()` swallows silently | CONFIRMED HIGH | patched: check return, log warning |
| E3 | Blind Hunter | Double JSON round-trip `json.loads(policy.model_dump_json())` | CONFIRMED MEDIUM | patched: `policy.model_dump(mode="json")` |
| E4 | Edge Hunter | Proposal UPDATE 0-row silent failure | CONFIRMED MEDIUM | patched: RETURNING + LookupError |
| E5 | Edge Hunter | None guards for recommendation/policy in persist_result | FALSE — preconditions guaranteed by caller path | deferred |
| E6 | Blind Hunter | Missing FK constraints | LOW | deferred |

## Design Notes

Write-once guard uses raw SQL text to avoid extending `CreditAnalysisModel` with the new columns:
```python
stmt = text("""
    UPDATE credit_analysis
    SET status = :status, updated_at = :updated_at,
        recommendation_text = :recommendation_text, completed_at = :completed_at
    WHERE analysis_id = :analysis_id AND status = 'PROCESSING'
    RETURNING analysis_id
""")
```

## Verification

**Commands:**
- `pytest tests/unit/ -q` -- expected: all tests pass, 0 failures
- `pytest tests/unit/infrastructure/test_analysis_result_repository.py tests/unit/worker/test_message_handler_persistence.py -v` -- expected: new tests all pass
