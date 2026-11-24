# Epic 2 Context: Credit Proposal Registration & Status Tracking

<!-- Compiled from planning artifacts. Edit freely. Regenerate with compile-epic-context if planning docs change. -->

## Goal

Analysts can register a credit proposal and independently request a financial analysis for it. They can track the proposal's current status at any time. The Transactional Outbox Pattern guarantees the analysis message reaches SQS even if the relay restarts. No analysis processing occurs in this epic — the Worker logs unrecognised messages and leaves them to redeliver; E3 adds the actual consumer.

## Stories

- Story 2.1: Credit Proposal Domain Entity & Input Validation
- Story 2.2: Credit Proposal Persistence
- Story 2.3: Register Credit Proposal Endpoint (POST /proposals)
- Story 2.4: Query Proposal Status Endpoint (GET /proposals/{proposal_id})
- Story 2.5: Analysis Request & Outbox Domain Entities
- Story 2.6: Request Analysis Endpoint with Transactional Outbox (POST /proposals/{id}/analyses)
- Story 2.7: Outbox Relay Background Task

## Requirements & Constraints

- Registration (FR-01) and analysis request (FR-03) are independent operations — registering a proposal does NOT trigger analysis; the analyst explicitly calls POST /proposals/{id}/analyses as a separate step
- Every proposal gets a system-generated UUID v4 `proposal_id` (BR-01); every analysis links to exactly one proposal (BR-02)
- Idempotency key never processed twice (BR-03); concurrent analysis requests for the same proposal are serialised by a conditional UPDATE — exactly one succeeds, the other returns HTTP 409
- All monetary values use Python `Decimal` — never `float`; monetary columns in PostgreSQL are `NUMERIC(19,4)` (BR-17, BR-18)
- Domain entities use `pydantic.BaseModel` (frozen) — zero SQLAlchemy imports (AR-05, AD-16)
- SQLAlchemy `DeclarativeBase` models confined to `infrastructure/persistence/models/`; Pydantic API schemas confined to `api/schemas/`
- `correlation_id` UUID generated at registration time, stored on the proposal, propagated to every OutboxEvent and log entry (Story 1.8 contract)
- Auth (X-API-Key) enforced on all endpoints via E1 middleware; health endpoints exempt
- Error responses shape: `{"error": {"code": "SCREAMING_SNAKE", "message": "…", "trace_id": "…"}}` on all 4xx/5xx

## Technical Decisions

**Domain entity location and structure:**
- `CreditProposal` in `financial_ai/domain/entities/proposal.py` as frozen `pydantic.BaseModel`
- `CreditAnalysis` and `OutboxEvent` in `financial_ai/domain/entities/analysis.py` (Story 2.5)
- Domain package must not import infrastructure, application, api, or worker (AD-1)

**Transactional Outbox (AD-4):**
- Registration (POST /proposals) persists `CreditProposal` only; no analysis or outbox rows
- Analysis request (POST /proposals/{id}/analyses) writes three rows atomically in one DB transaction: `UPDATE credit_proposal SET status=ANALYSIS_REQUESTED WHERE status=PENDING` (rowcount=0 → HTTP 409), `INSERT INTO credit_analysis (status=PENDING)`, `INSERT INTO outbox_event (status=PENDING)`
- Relay uses `SELECT FOR UPDATE SKIP LOCKED` to lease events, publishes to SQS outside the transaction, then marks `PUBLISHED`; SQS payload contains only `analysisId + proposalId + correlationId`

**State machines (AD-8):**
- `CreditProposal.status`: `PENDING → ANALYSIS_REQUESTED` (E2), `→ ANALYSIS_IN_PROGRESS → ANALYSIS_COMPLETED | ANALYSIS_FAILED` (E3)
- `CreditAnalysis.status`: `PENDING → PROCESSING → COMPLETED | FAILED` (E3)
- `OutboxEvent.status`: `PENDING → PUBLISHED | FAILED`
- Transitions enforced via conditional UPDATE: `WHERE status = '{expected}'`; `rowcount == 0` = concurrent conflict

**Async pattern:**
- All use cases are `async def`; DB sessions via `async_sessionmaker` from E1
- Outbox relay is a background `asyncio.Task` inside FastAPI `lifespan`; SQS client is module-level singleton from E1

## Cross-Story Dependencies

- Story 2.1 (domain entity + validation) must be done before 2.2 (persistence) and 2.3 (use case)
- Story 2.2 (persistence) must be done before 2.3 and 2.4
- Story 2.5 (Analysis + Outbox domain entities) must be done before 2.6
- Story 2.6 (analysis endpoint) must be done before 2.7 (relay needs the OutboxEvent rows it creates)
- E1 (Stories 1.3, 1.4, 1.7) are prerequisites: config, DB engine, and auth middleware must be in place before any E2 story integrates
