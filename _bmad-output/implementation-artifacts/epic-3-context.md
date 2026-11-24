# Epic 3 Context: Automated Analysis Engine

<!-- Compiled from planning artifacts. Edit freely. Regenerate with compile-epic-context if planning docs change. -->

## Goal

The system processes credit proposals end-to-end: deterministic financial calculations (Price formula installment, income commitment ratio) and eligibility decisions run independently of the LLM; the AI agent enriches findings using tool calls; the Worker orchestrates the full pipeline and persists a complete, structured result. After this epic, analysts can poll an analysis to completion and receive a clear ELIGIBLE / NOT_ELIGIBLE / REQUIRES_REVIEW decision guaranteed by the DecisionEngine, never by the LLM alone.

## Stories

- Story 3.1: Installment Calculator (Price Formula)
- Story 3.2: Debt Ratio Calculator
- Story 3.3: Credit Policy Domain & Persistence
- Story 3.4: DecisionEngine
- Story 3.5: Bedrock Configuration & LangChain AWS Integration
- Story 3.6: Agent Tool Functions
- Story 3.7: LangGraph StateGraph & CreditAnalysisAgent
- Story 3.8: Worker SQS Consumer & Idempotency Guard
- Story 3.9: Analysis Result Persistence & Audit Events
- Story 3.10: Query Analysis Result Endpoint
- Story 3.11: Agent Evaluation & Structured Output Validation

## Requirements & Constraints

- All monetary values and rates use Python `Decimal` with `ROUND_HALF_EVEN`; no `float` at any step (BR-04, BR-05, NFR-06)
- Interest rate is a monthly decimal (e.g., `Decimal("0.02")` = 2%/month); currency is BRL (BR-17, BR-18)
- Eligibility thresholds: ≤30% ELIGIBLE; 30–40% REQUIRES_REVIEW; >40% NOT_ELIGIBLE (BR-06)
- LLM is advisory only — DecisionEngine is the sole authority for eligibility outcome; no LLM string can produce ELIGIBLE or NOT_ELIGIBLE on its own (BR-10, BR-11)
- Missing fields or insufficient information escalate to REQUIRES_REVIEW, never ELIGIBLE (BR-12, BR-13)
- Every analysis records the exact policy version consulted; policy rows are immutable after creation (BR-08, BR-09)
- No duplicate analysis execution under SQS redelivery; idempotency guard via `UPDATE WHERE status='PENDING'` (AR-17)
- Worker commits result to DB before calling SQS `delete_message` (AD-15)
- At most 5 concurrent LangGraph invocations per Worker process via `asyncio.Semaphore(5)` (AR-09)
- LangGraph `StateGraph` compiled with `recursion_limit=20` and exactly three `@tool` functions (AR-08)

## Technical Decisions

- **Decimal arithmetic:** All financial computation uses `decimal.Decimal`; rounding applied only at final result; intermediate steps stay unrounded.
- **Domain purity:** Calculators and DecisionEngine live in `financial_ai/domain/` — zero imports from infrastructure, application, api, or worker. No SQLAlchemy, no boto3, no LangChain in domain or application.
- **Bedrock isolation:** All `ChatBedrock` / `langchain_aws` imports are confined to `financial_ai/infrastructure/ai/`; domain and application must have zero Bedrock references (AD-13).
- **LangGraph checkpointer:** PostgresSaver stored in a dedicated `langgraph` PostgreSQL schema, separate from all business tables; business queries never touch `langgraph.*` (AD-12).
- **Incremental phases:**
  - Phase 1 (3.1–3.2): Deterministic calculators — no LLM required
  - Phase 2 (3.3–3.4): Credit policy persistence and DecisionEngine — no LLM required
  - Phase 3 (3.5–3.6): Bedrock config and agent tool functions
  - Phase 4 (3.7–3.11): LangGraph agent, Worker pipeline, result persistence, query endpoint, evaluation
- **Domain entity pattern:** All domain entities are `pydantic.BaseModel` v2; SQLAlchemy `DeclarativeBase` models confined to `infrastructure/persistence/`.
- **Asyncio throughout:** boto3 calls via `asyncio.to_thread()`; boto3 clients as module-level singletons (AD-17).

## Cross-Story Dependencies

- Stories 3.1 and 3.2 are independent of each other and of all Phase 2+ stories; they may be implemented in parallel.
- Story 3.4 (DecisionEngine) depends on 3.2's eligibility signal enum.
- Story 3.6 (tools) depends on 3.1, 3.2, and 3.3.
- Story 3.7 (LangGraph agent) depends on 3.5 and 3.6.
- Story 3.8 (Worker consumer) depends on 3.7 and (optionally) 3.4 being importable.
- Story 3.9 (result persistence) depends on 3.8 and the Alembic migrations for `agent_execution`, `agent_finding`, `audit_event`.
- Story 3.10 (query endpoint) depends on 3.9.
- Story 3.11 (evaluation) depends on 3.7, 3.8, 3.9.
- Epic 3 as a whole depends on Epic 1 (scaffold, config, health checks, auth middleware) and Epic 2 (proposal + analysis domain entities, outbox, SQS message published by relay).
