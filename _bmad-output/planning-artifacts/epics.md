---
status: final
stepsCompleted: [step-01, step-02, step-03, step-04]
inputDocuments:
  - _bmad-output/planning-artifacts/prds/prd-financial-ia-2026-10-30/prd.md
  - _bmad-output/planning-artifacts/prds/prd-financial-ia-2026-10-30/addendum.md
  - _bmad-output/planning-artifacts/architecture/architecture-financial-ia-2026-10-30/ARCHITECTURE-SPINE.md
---

# Financial AI Agent - Epic Breakdown

## Overview

This document provides the complete epic and story breakdown for Financial AI Agent, decomposing the requirements from the PRD and Architecture Spine into implementable stories.

---

## Requirements Inventory

### Functional Requirements

FR-01: Register a credit proposal with a unique system-generated UUID identifier (Must)
FR-02: Query a proposal by ID and return its current status (Must)
FR-03: Request a financial analysis for a previously registered proposal — a separate, independent operation from registration (Must)
FR-04: Process analysis asynchronously: SQS message → Worker → result persisted (Must)
FR-05: Calculate installments using the Price formula via deterministic Python Decimal calculator (Must)
FR-06: Calculate income commitment ratio before and after new installment via deterministic Python Decimal calculator (Must)
FR-07: Query active credit policies, returning version and effective date (Must)
FR-08: Integrate CreditAnalysisAgent with Amazon Bedrock via LangGraph + langchain-aws (Must)
FR-09: Execute tool calling: calculate_installment, analyze_debt_ratio, get_credit_policy (Must)
FR-10: Generate structured analysis output: risks, findings, recommendation, policy version (Must)
FR-11: Apply deterministic eligibility rules via DecisionEngine; result not overridable by LLM (Must)
FR-12: Query analysis status and result by proposal ID (Must)
FR-13: Record identified risks and agent findings per analysis (Must)
FR-14: Maintain complete execution history per proposal (all analyses, retries, findings) (Must)
FR-15: Record full audit trail per analysis (proposal ID, analysis ID, model version, prompt version, policy version, tools called, calculation results, risks, DecisionEngine outcome) (Must)
FR-16: Submit a human review decision with justification; retrieve review history (Should)
FR-17: Query financial documents attached to a proposal (Could — deferred post-MVP)
FR-18: RAG-based policy document retrieval (Could — deferred post-MVP)
FR-19: Support multiple credit modalities (Could — deferred post-MVP)
FR-20: Multi-agent orchestration with specialized agents (Could — deferred post-MVP)

### Non-Functional Requirements

NFR-01: Security — X-API-Key auth on all endpoints via env var; principle of least privilege; input/output validation at all boundaries; financial data protected in transit and at rest; auth layer decoupled (AD-14)
NFR-02: Resilience — exponential backoff retry; graceful Bedrock degradation; Dead Letter Queue; idempotency enforced (AD-5); no duplicate analysis execution (AD-4, AD-15)
NFR-03: Scalability — API and Worker scale independently (AD-2); concurrent processing limit configurable; asyncio.Semaphore(5) for LangGraph concurrency (AD-17)
NFR-04: Observability — structured JSON logging via structlog; per-stage latency monitoring; error rate tracking; token consumption per analysis; agent execution tracing; OpenTelemetry traces and metrics via OTLP
NFR-05: Maintainability — hexagonal architecture (AD-1, AD-3); SOLID; automated unit + integration tests; Testcontainers; architectural documentation
NFR-06: Financial Reliability — all monetary values use Python Decimal with ROUND_HALF_EVEN (AD-7); LLM values never source of truth; results validated before persistence; policy version history linked to every analysis (AD-10)
NFR-07: Auditability — every analysis fully traceable; sensitive data excluded from operational logs; original results immutable (AD-9); human reviews additive
NFR-08: Cost Control — token usage monitored and logged per analysis; per-analysis token limits configurable; execution timeouts and max tool-call limits enforced (AD-11, recursion_limit=20)

### Additional Requirements (Architecture)

- AR-01: Project uses Python 3.12+, managed with `uv` and `pyproject.toml`; single project, two entry points (api, worker) (AD-2, AD-3)
- AR-02: Two Docker multi-stage images from single source tree: Dockerfile.api (uvicorn entry), Dockerfile.worker (python -m entry); docker-compose.yml for local dev with PostgreSQL + LocalStack SQS (AD-2)
- AR-03: Six named packages with strict dependency direction: domain → application ← infrastructure; api/worker as primary adapters (AD-1, AD-3)
- AR-04: Transactional Outbox Pattern: API writes proposal + analysis(PENDING) + OutboxEvent atomically; background relay uses SELECT FOR UPDATE SKIP LOCKED; SQS payload contains only analysisId + proposalId (AD-4)
- AR-05: All domain entities use Pydantic BaseModel v2 only; SQLAlchemy DeclarativeBase models confined to infrastructure/persistence; separate Pydantic schemas in api/schemas (AD-16)
- AR-06: asyncio throughout; SQLAlchemy asyncio extension (AsyncSession, create_async_engine); boto3 calls via asyncio.to_thread(); boto3 clients as module-level singletons (AD-17)
- AR-07: LangGraph PostgresSaver checkpointer in dedicated `langgraph` schema; no business queries touch langgraph.* tables (AD-12)
- AR-08: LangGraph StateGraph compiled with recursion_limit=20; exactly three @tool functions bound at construction time (AD-11)
- AR-09: asyncio.Semaphore(5) in AnalysisJobCoordinator caps concurrent LangGraph invocations (AD-17)
- AR-10: Alembic for DB migrations (business schema only); langgraph schema managed separately by langgraph-checkpoint-postgres
- AR-11: All config via environment variables via pydantic-settings BaseSettings; no secrets in code
- AR-12: Error responses follow shape: { "error": { "code": "SCREAMING_SNAKE", "message": "…", "trace_id": "…" } } on all 4xx/5xx
- AR-13: Analysis state machine transitions enforced via conditional UPDATE WHERE status = '{expected}' (AD-8)
- AR-14: audit_event table INSERT-only; credit_analysis result columns write-once; human_review additive INSERT-only (AD-9)
- AR-15: CreditPolicy rows immutable after creation; new version = new row (AD-10)
- AR-16: ECS Fargate deployment: two separate services (API + Worker); local dev via docker-compose; infraestrutura de produção provisionada exclusivamente via Terraform (AD-2, AD-18)
- AR-17: SQS can deliver duplicate messages; Worker must guarantee no duplicate business effects. The analysis result and audit events are committed atomically (DB transaction) before SQS `delete_message` is called. Idempotency guard (AD-5): `UPDATE credit_analysis SET status='PROCESSING' WHERE analysis_id=:id AND status='PENDING'` — zero rows means already processed → delete message and exit, no business logic re-executed. (AD-15)
- AR-18: Bedrock accessed exclusively through LangGraph/langchain-aws in infrastructure/ai; zero boto3 Bedrock imports in domain or application (AD-13)
- AR-19: Toda infraestrutura AWS declarada em módulos Terraform organizados por responsabilidade (bootstrap, networking, compute, database, messaging, iam, observability); state remoto no S3 com `use_lockfile = true`; Terraform >= 1.10 (AD-18, AD-20)
- AR-20: GitHub Actions CI/CD: três IAM roles OIDC (plan-role / apply-role / deploy-role) com trust policies distintas por role; PRs de forks não recebem credenciais AWS; aprovação humana obrigatória no GitHub environment `production` (AD-19)
- AR-21: Sequência de bootstrap: primeiro apply usa AWS SSO com credenciais temporárias para `infra/bootstrap/` (cria S3 state + OIDC provider) e `infra/modules/iam/` (cria roles); applies subsequentes usam GitHub Actions OIDC; nenhuma credencial permanente armazenada após bootstrap (AD-18, AD-19)

### Business Rules (traceability reference)

BR-01: Every proposal → system-generated UUID
BR-02: Every analysis linked to exactly one proposal
BR-03: Same idempotency key never processed twice
BR-04/05: Price formula + commitment ratio calculated deterministically in Python Decimal
BR-06: ≤30% ELIGIBLE; 30–40% REQUIRES_REVIEW; >40% NOT_ELIGIBLE
BR-07: Subsistence expenses evaluated separately (agent findings, not eligibility bracket)
BR-08/09: Policy rows carry version; every analysis records exact policy version consulted
BR-10/11: LLM does not approve/reject; DecisionEngine is sole eligibility authority
BR-12/13: Missing fields and insufficient information → REQUIRES_REVIEW escalation
BR-14: Human review requires justification + reviewer identification
BR-15: Original analysis results permanently immutable
BR-16: All inputs and results validated before persistence
BR-17/18: BRL currency; interest rate as monthly decimal (e.g., 0.02 = 2%/month)

### UX Design Requirements

N/A — MVP is API-only (REST + Swagger/OpenAPI). No UX document exists.

### FR Coverage Map

FR-01 → Epic 2 — Register credit proposal (POST /proposals)
FR-02 → Epic 2 — Query proposal status (GET /proposals/{id})
FR-03 → Epic 2 — Request analysis for registered proposal (POST /proposals/{id}/analyses) — independent from FR-01
FR-04 → Epic 3 — Async SQS → Worker → persisted result
FR-05 → Epic 3 — Price formula installment calculator (Python Decimal)
FR-06 → Epic 3 — Income commitment ratio calculator (Python Decimal)
FR-07 → Epic 3 — Query active credit policies
FR-08 → Epic 3 — CreditAnalysisAgent integration with Bedrock via LangGraph
FR-09 → Epic 3 — Tool calling: calculate_installment, analyze_debt_ratio, get_credit_policy
FR-10 → Epic 3 — Structured output: risks, findings, recommendation, policy version
FR-11 → Epic 3 — DecisionEngine deterministic eligibility (not overridable)
FR-12 → Epic 3 — Query analysis status and result by proposal ID
FR-13 → Epic 3 — Record agent findings and risks per analysis
FR-14 → Epic 4 — Complete execution history (all analyses, retries, findings)
FR-15 → Epic 4 — Full immutable audit trail per analysis
FR-16 → Epic 5 — Human review decision submission and history retrieval
FR-17 → Deferred post-MVP
FR-18 → Deferred post-MVP
FR-19 → Deferred post-MVP
FR-20 → Deferred post-MVP
NFR-09 → Epic 6 — módulos Terraform de infraestrutura e state remoto S3
NFR-10 → Epic 6 — pipelines CI/CD, autenticação OIDC, deploy ECS com ARN explícito

---

## Epic List

### Epic 1: Platform Foundation

The platform runs locally and in production — project structure, configuration, authentication, and shared infrastructure are all in place so that every subsequent epic builds on a consistent, working base.

**User outcome:** Operators and developers can run both services (API + Worker) locally and in ECS Fargate; all API calls require valid authentication; all errors return a consistent shape; structured logging and tracing are active.

**FRs covered:** None directly (infrastructure enabler for all epics)
**NFRs addressed:** NFR-01 (auth), NFR-04 (observability baseline), NFR-05 (hexagonal structure)
**ARs addressed:** AR-01, AR-02, AR-03, AR-05, AR-06 (async engine), AR-10 (Alembic baseline), AR-11, AR-12, AR-16

---

### Epic 2: Credit Proposal Registration & Status Tracking

Analysts can register a credit proposal and independently request a financial analysis for it. They can check the current status of any proposal at any time.

**User outcome:** Ana registers a proposal (POST /proposals), receives a proposal ID, then — as a separate call — requests analysis for it (POST /proposals/{id}/analyses). She polls the proposal status (GET /proposals/{id}) to see when processing begins.

**FRs covered:** FR-01, FR-02, FR-03
**NFRs addressed:** NFR-01 (auth), NFR-02 (outbox guarantees delivery)
**ARs addressed:** AR-04 (Transactional Outbox), AR-13 (state machine transitions)

---

### Epic 3: Automated Analysis Engine

The system processes credit proposals asynchronously and produces a complete, structured analysis: installment calculation, income commitment ratio, AI-driven risk findings, and a deterministic eligibility decision.

**User outcome:** Ana receives a COMPLETED analysis with installment value, commitment ratio, identified risks, agent findings, the credit policy version consulted, and a clear ELIGIBLE / NOT_ELIGIBLE / REQUIRES_REVIEW outcome — guaranteed by the DecisionEngine, never by the LLM alone.

**FRs covered:** FR-04, FR-05, FR-06, FR-07, FR-08, FR-09, FR-10, FR-11, FR-12, FR-13
**NFRs addressed:** NFR-02 (resilience/idempotency), NFR-03 (concurrency), NFR-06 (financial reliability), NFR-08 (cost control)
**ARs addressed:** AR-06 (asyncio/boto3), AR-07 (LangGraph checkpointer), AR-08 (recursion_limit/tools), AR-09 (Semaphore), AR-15 (immutable policy), AR-17 (idempotency/SQS confirm), AR-18 (Bedrock isolation)

---

### Epic 4: Audit Trail & Full Traceability

Every analysis is permanently and immutably recorded so auditors can reconstruct exactly what happened: which model, which policy version, which tools were called, what was calculated, and what decision was reached.

**User outcome:** Carlos queries a proposal by ID and retrieves the complete audit trail — submission timestamp, model version, prompt version, policy version, tools called, calculation results, risks found, DecisionEngine outcome. No original result has been altered.

**FRs covered:** FR-14, FR-15
**NFRs addressed:** NFR-07 (auditability), NFR-04 (tracing)
**ARs addressed:** AR-14 (insert-only audit_event, write-once result columns)

---

### Epic 5: Human Review Workflow

Analysts can record a human review decision and justification on proposals that required escalation, and retrieve the full review history for any proposal.

**User outcome:** Ana sees REQUIRES_REVIEW, enters her decision and justification (POST /proposals/{id}/reviews), and the case is closed. Any reviewer can later retrieve the review history (GET /proposals/{id}/reviews).

**FRs covered:** FR-16
**NFRs addressed:** NFR-07 (human reviews additive, never overwrite analysis result)
**ARs addressed:** AR-14 (human_review INSERT-only)

---

### Epic 6: Infrastructure as Code & CI/CD

Toda a infraestrutura AWS do projeto é declarada em Terraform e provisionada exclusivamente por pipelines GitHub Actions com autenticação OIDC. Desenvolvedores podem fazer deploy de mudanças com segurança, rastreabilidade e rollback preciso.

**User outcome:** Um engenheiro faz push de uma mudança, o pipeline valida e planeja a infraestrutura, e — após aprovação manual — aplica e faz deploy com commit SHA rastreável. Nenhuma Access Key permanente existe. O estado da infraestrutura nunca diverge do repositório.

**FRs covered:** Nenhuma FR de negócio diretamente (enabler de infraestrutura para todos os epics em produção)
**NFRs addressed:** NFR-09 (IaC), NFR-10 (CI/CD), NFR-01 (OIDC/sem Access Keys)
**ARs addressed:** AR-16 (ECS Fargate via Terraform), AR-19 (módulos Terraform), AR-20 (GitHub Actions OIDC), AR-21 (sequência de bootstrap)

---

## Epic 1: Platform Foundation

**Goal:** The platform runs locally — both services (API + Worker) start cleanly, PostgreSQL and SQS are available via Docker Compose, all configuration is environment-driven, authentication is enforced, and structured observability is active. This epic creates no business tables and no domain logic; it solely establishes the substrate every subsequent epic builds on.

**FRs:** None directly (infrastructure enabler)
**NFRs:** NFR-01, NFR-04, NFR-05
**ADs:** AD-1, AD-2, AD-3, AD-14, AD-17

---

### Story 1.1: Project Scaffold & Package Structure

As a **developer**,
I want the Python project created with all required packages and enforced dependency boundaries,
So that every subsequent story has a consistent, importable layout to build on.

**Acceptance Criteria:**

**Given** a clean checkout  
**When** I run `uv sync`  
**Then** all dependencies install without error  
**And** all six packages (`domain`, `application`, `infrastructure`, `api`, `worker`) are importable as `financial_ai.*`  
**And** `tests/unit`, `tests/integration`, and `tests/e2e` directories exist  
**And** a `from financial_ai.infrastructure import X` inside `financial_ai.domain` raises an `ImportError` (dependency direction: domain must not import infrastructure)  
**And** `pyproject.toml` defines both `[project.scripts]` entry points: `financial-ai-api` and `financial-ai-worker`

*Traceability: AR-01, AR-03, NFR-05 (AD-1, AD-3)*

---

### Story 1.2: Local Development Environment

As a **developer**,
I want `docker compose up` to start PostgreSQL and a local SQS endpoint,
So that I can develop and run integration tests without real AWS credentials.

**Acceptance Criteria:**

**Given** Docker Desktop is running  
**When** I run `docker compose up -d`  
**Then** PostgreSQL is accessible on the configured port and accepts connections  
**And** LocalStack is accessible and the SQS service responds to a `list-queues` call  
**And** the required SQS queue is created automatically on LocalStack startup (via init script or healthcheck)  
**And** `docker compose build` builds both `Dockerfile.api` and `Dockerfile.worker` without error  
**And** no real AWS credentials are required for local development

*Traceability: AR-02, AR-16 (AD-2)*

---

### Story 1.3: Configuration & Environment Management

As a **developer**,
I want all application settings loaded exclusively from environment variables via `pydantic-settings`,
So that no secrets appear in source code and misconfiguration fails loudly at startup.

**Acceptance Criteria:**

**Given** all required environment variables are set (`DATABASE_URL`, `SQS_QUEUE_URL`, `API_KEY`, `AWS_DEFAULT_REGION`, `BEDROCK_MODEL_ID`)  
**When** the application initialises settings  
**Then** all values are correctly loaded and available throughout the application  
**And** if any required variable is absent, the process raises a `ValidationError` at startup naming the missing field  
**And** no secret field (`API_KEY`, database password) has a non-empty hardcoded default  
**And** a `.env.example` file documents every required variable with a placeholder value  
**And** a unit test validates that missing required variables produce the expected error

*Traceability: AR-11, NFR-01 (AD-14)*

---

### Story 1.4: Database Connection & Alembic Baseline

As a **developer**,
I want SQLAlchemy `AsyncSession` configured with a connection pool, Alembic managing the business schema, and the pool lifecycle properly tied to application startup/shutdown,
So that all subsequent stories can persist data without connection leaks, starting from a known migration baseline.

**Acceptance Criteria:**

**Given** PostgreSQL is running and `DATABASE_URL` is set  
**When** I run `alembic upgrade head`  
**Then** the migration completes without error (baseline creates `alembic_version` only — no business tables yet)  
**And** running `alembic upgrade head` a second time is idempotent  
**And** the async engine is created with explicit pool settings (`pool_size`, `max_overflow`, `pool_pre_ping=True`) sourced from config  
**And** the engine is initialised on application startup and `await engine.dispose()` is called on shutdown (wired into the FastAPI lifespan and the Worker main loop)  
**And** `AsyncSession` is acquired via an `async_sessionmaker` and each session is properly closed after use (no leaked connections)  
**And** an integration test using Testcontainers verifies: (a) a session can execute a trivial query, (b) the pool is disposed cleanly without hanging  
**And** the `langgraph` schema is intentionally deferred to Epic 3

*Traceability: AR-06, AR-10 (AD-12 deferred)*

---

### Story 1.5: API Service Entry Point & Health Checks

As an **operator**,
I want the FastAPI API service to expose both a liveness and a readiness endpoint,
So that orchestrators can distinguish "process alive" from "dependencies reachable" and route traffic accordingly.

**Acceptance Criteria:**

**Given** the API service is started  
**When** a `GET /health/live` request is made  
**Then** the response is HTTP 200 with body `{"status": "live", "service": "financial-ai-api"}` — no dependency checks, answers immediately  

**Given** the API service is started and PostgreSQL is reachable  
**When** a `GET /health/ready` request is made  
**Then** the response is HTTP 200 with body `{"status": "ready", "checks": {"database": "ok"}}`  
**And** if PostgreSQL is unreachable, `GET /health/ready` returns HTTP 503 with `{"status": "not_ready", "checks": {"database": "error"}}`  
**And** both health endpoints are exempt from authentication  
**And** the OpenAPI schema is browsable at `/docs`  
**And** the app uses FastAPI's `lifespan` context manager (no `@app.on_event`)  
**And** if PostgreSQL is unreachable at startup (readiness check fails), the service logs a structured error and exits with code 1

*Traceability: AR-01, NFR-04, NFR-05 (AD-2)*

---

### Story 1.6: Worker Service Entry Point

As an **operator**,
I want the Worker service to start cleanly, handle OS signals, and shut down gracefully with safe asyncio task cancellation,
So that it is ready to process analysis messages in Epic 3 with no infrastructure scaffolding remaining.

**Acceptance Criteria:**

**Given** the Worker service is started and LocalStack SQS is reachable  
**When** the service starts  
**Then** it emits a structured JSON startup log with fields `service`, `version`, and `queue_url`  
**And** it enters an async polling loop calling SQS `receive_message` via `asyncio.to_thread()`  
**And** the SQS boto3 client is a module-level singleton (not re-created per message or per loop iteration)  

**Given** the Worker is running with in-flight SQS calls  
**When** SIGTERM or SIGINT is received  
**Then** the signal handler sets a shutdown flag; the polling loop detects it after completing the current iteration  
**And** all running asyncio tasks are awaited with `asyncio.gather(*tasks, return_exceptions=True)` before exit  
**And** `CancelledError` is caught and handled without crashing — the Worker exits with code 0  
**And** the DB engine connection pool is disposed before process exit  

**And** no business logic or message processing is implemented in this story — when the loop receives an SQS message it logs a structured warning (`"no handler registered, message will become visible again"`) and does **not** call `delete_message`; the message becomes visible again after the visibility timeout expires and remains in the queue until E3 adds the actual processing handler

*Traceability: AR-01, AR-06 (AD-17 — asyncio.to_thread, module-level singleton)*

---

### Story 1.7: API Authentication Middleware

As a **system**,
I want every API endpoint to require a valid `X-API-Key` header,
So that unauthorized access is rejected with a consistent, auditable error response.

**Acceptance Criteria:**

**Given** the API service is running  
**When** a request arrives without an `X-API-Key` header  
**Then** the response is HTTP 401 with body `{"error": {"code": "UNAUTHORIZED", "message": "Missing or invalid API key", "trace_id": "<uuid>"}}`  
**And** a request with an incorrect key also returns HTTP 401 with the same shape  
**And** a request with the correct key passes through to the route handler unchanged  
**And** the auth logic lives entirely in `api/middleware/auth.py` — zero imports from `domain` or `application`  
**And** unit tests cover all three cases (missing key, wrong key, valid key) without starting the HTTP server  
**And** the `/health` endpoint is exempt from authentication

*Traceability: NFR-01, AR-12 (AD-14)*

---

### Story 1.8: Structured Logging & Observability Baseline

As an **operator**,
I want both services to emit structured JSON logs with `trace_id` and `correlation_id` propagated across API, Outbox, SQS, and Worker,
So that I can trace a single credit analysis request end-to-end across all components without exposing sensitive data.

**Acceptance Criteria:**

**Given** either service is running  
**When** any log statement is emitted  
**Then** the output is valid JSON containing at minimum: `timestamp` (ISO-8601), `level`, `event`, `service`, `trace_id`, `correlation_id`  
**And** `trace_id` is a UUID generated per HTTP request in the API and per SQS message in the Worker  
**And** `correlation_id` is set at proposal registration time and carried forward in the Outbox payload and SQS message body — both API and Worker bind it to their log context for every entry related to that proposal  
**And** the OpenTelemetry SDK is initialised — if `OTEL_EXPORTER_OTLP_ENDPOINT` is set, traces are exported; if absent, the SDK is a no-op (no startup error)  
**And** the following values **never** appear in any log entry at any level: API key value, database password, AWS credentials, raw monetary amounts (net_monthly_income, monthly_debt, etc.), full LLM prompt or completion text  
**And** a structlog processor is registered to scrub a configurable list of field names before output  
**And** a unit test validates: (a) mandatory fields are present, (b) scrubbed fields are absent even when passed as kwargs to the logger

*Traceability: NFR-04, NFR-07, AR-11, AD-4 (correlation_id in Outbox payload)*

---

## Epic 2: Credit Proposal Registration & Status Tracking

**Goal:** Analysts can register a credit proposal, independently request a financial analysis for it, and track the proposal's current status at any time. The Transactional Outbox guarantees the analysis message reaches SQS even if the relay restarts. No analysis processing occurs in this epic — the Worker service is running but has no message processing logic; messages published by the Outbox Relay remain available in the SQS queue until E3 implements the actual Worker consumer.

**FRs:** FR-01, FR-02, FR-03
**NFRs:** NFR-01 (auth — from E1), NFR-02 (outbox delivery guarantee)
**BRs:** BR-01, BR-02, BR-03, BR-05 (field types), BR-16, BR-17, BR-18
**ADs:** AD-4 (Transactional Outbox), AD-5 (idempotency), AD-8 (state machine), AD-16 (Pydantic domain / SQLAlchemy infra separation)

---

### Story 2.1: Credit Proposal Domain Entity & Input Validation

As a **developer**,
I want a `CreditProposal` Pydantic domain entity with explicit financial validation rules for all seven required fields,
So that invalid proposals are rejected at the domain boundary — before any persistence or processing — with clear, field-level error messages.

**Acceptance Criteria:**

**Given** all seven fields are present and valid  
**When** a `CreditProposal` is constructed  
**Then** it is created successfully with `proposal_id` (UUID v4, system-generated) and `status = PENDING`  

**Field-level validation rules (enforced by the domain entity, not the API schema):**

| Field | Type | Rule |
|---|---|---|
| `net_monthly_income` | `Decimal` | > 0; max 4 decimal places; no float |
| `monthly_subsistence_expenses` | `Decimal` | ≥ 0; max 4 decimal places; no float |
| `current_monthly_debt_commitment` | `Decimal` | ≥ 0; max 4 decimal places; no float |
| `requested_amount` | `Decimal` | > 0; max 4 decimal places; no float |
| `monthly_interest_rate` | `Decimal` | > 0 and < 1 (e.g., `Decimal("0.02")` = 2%/month); max 4 decimal places; no float |
| `num_installments` | `int` | ≥ 1 (strictly positive integer) |
| `employment_tenure_months` | `int` | ≥ 0 (non-negative integer) |

**Given** a `float` is passed for any monetary or rate field  
**When** a `CreditProposal` is constructed  
**Then** a `ValidationError` is raised — `float` is rejected to prevent silent precision loss  

**Given** any required field is absent or violates its rule  
**When** a `CreditProposal` is constructed  
**Then** a `ValidationError` is raised naming the failing field and the violated constraint  

**And** all `Decimal` fields use `Decimal` from Python's `decimal` module — never `float`; all monetary values are persisted as `NUMERIC(19,4)` in PostgreSQL  
**And** `CreditProposal` is defined in `financial_ai/domain/proposal.py` as a `pydantic.BaseModel` — zero SQLAlchemy imports  
**And** the API request schema (`ProposalRequest` in `api/schemas/`) is a separate Pydantic model — it does not inherit from the domain model  
**And** unit tests cover: valid construction, each field missing individually, each boundary violation (rate = 0, rate = 1, installments = 0, negative amounts, float input)

*Traceability: FR-01, BR-01, BR-16, BR-17, BR-18, AR-05 (AD-16)*

---

### Story 2.2: Credit Proposal Persistence

As a **developer**,
I want a `CreditProposalModel` SQLAlchemy model, a corresponding Alembic migration, and a `ProposalRepository` port + implementation,
So that proposals can be saved to and retrieved from PostgreSQL.

**Acceptance Criteria:**

**Given** PostgreSQL is running and migrations are applied  
**When** `alembic upgrade head` runs  
**Then** the `credit_proposal` table is created with columns matching all domain fields — monetary amounts as `NUMERIC(19,4)`, UUIDs as `UUID`, timestamps as `TIMESTAMPTZ`, `correlation_id UUID NOT NULL`  

**Given** a valid `CreditProposal` domain entity  
**When** `await repository.save(proposal)` is called  
**Then** the record is inserted and retrievable by `proposal_id`  

**Given** a `proposal_id` that does not exist  
**When** `await repository.find_by_id(proposal_id)` is called  
**Then** the repository returns `None` (not raises)  

**And** the `ProposalRepository` abstract class (port) lives in `application/ports/outbound.py`  
**And** the concrete implementation lives in `infrastructure/persistence/repositories/`  
**And** the SQLAlchemy model (`CreditProposalModel`) lives in `infrastructure/persistence/models/` and contains no domain logic  
**And** an integration test using Testcontainers verifies save and find-by-id against the real database

*Traceability: FR-01, BR-01, AR-05 (AD-16)*

---

### Story 2.3: Register Credit Proposal Endpoint (POST /proposals)

As a **credit analyst**,
I want to submit a credit proposal via `POST /proposals` and immediately receive a proposal ID,
So that I can reference and track the proposal in subsequent requests.

**Acceptance Criteria:**

**Given** a valid request body with all seven required fields and a valid `X-API-Key`  
**When** `POST /proposals` is called  
**Then** the response is HTTP 201 with body `{"proposal_id": "<uuid>", "status": "PENDING", "created_at": "<iso8601>"}`  
**And** the proposal is persisted to the database  

**Given** a request body with a missing required field  
**When** `POST /proposals` is called  
**Then** the response is HTTP 422 with body `{"error": {"code": "VALIDATION_ERROR", "message": "...", "trace_id": "..."}}`  

**Given** no or incorrect `X-API-Key`  
**When** `POST /proposals` is called  
**Then** the response is HTTP 401 (auth middleware from Story 1.7)  

**And** registering a proposal does NOT trigger analysis — the proposal enters status `PENDING` and waits for an explicit analysis request (FR-03)  
**And** `RegisterProposalUseCase` generates a `correlation_id` UUID at registration time — stored on the proposal and propagated to every `OutboxEvent` created for this proposal; all analyses and their log entries share the same `correlation_id` across every retry attempt (Story 1.8)  
**And** the use case `RegisterProposalUseCase` lives in `application/use_cases/register_proposal.py`  
**And** an integration test covers: successful registration (verify `correlation_id` is stored on the proposal), missing field, duplicate submission returning a new `proposal_id` each time

*Traceability: FR-01, BR-01, BR-16*

---

### Story 2.4: Query Proposal Status Endpoint (GET /proposals/{proposal_id})

As a **credit analyst**,
I want to query a proposal by its ID and see its current status and submitted fields,
So that I can confirm the proposal was received correctly and track when analysis is requested.

**Acceptance Criteria:**

**Given** a `proposal_id` that exists  
**When** `GET /proposals/{proposal_id}` is called with a valid `X-API-Key`  
**Then** the response is HTTP 200 with the proposal's status, all submitted field values, and `created_at`  
**And** `monthly_interest_rate` is returned as a string representation of the Decimal (e.g., `"0.02"`) — not as a float  
**And** all monetary amounts are returned as strings — not as floats  

**Given** a `proposal_id` that does not exist  
**When** `GET /proposals/{proposal_id}` is called  
**Then** the response is HTTP 404 with body `{"error": {"code": "PROPOSAL_NOT_FOUND", "message": "...", "trace_id": "..."}}`  

**And** the use case `QueryProposalUseCase` lives in `application/use_cases/query_proposal.py`  
**And** an integration test covers: found case, not-found case

*Traceability: FR-02, BR-01, AR-12*

---

### Story 2.5: Analysis Request & Outbox Domain Entities

As a **developer**,
I want `CreditAnalysis` and `OutboxEvent` domain entities with explicit state enumerations, valid transition rules, and all columns needed by the relay,
So that entity states are consistent, transitions are enforced, and there is no ambiguity between proposal status and analysis status.

**Acceptance Criteria:**

**State definitions:**

`CreditProposal.status` (proposal is the primary status the analyst queries via GET /proposals/{id}):
- `PENDING` — registered, no analysis requested yet
- `ANALYSIS_REQUESTED` — analysis requested, relay has not yet published to SQS (set by E2)
- `ANALYSIS_IN_PROGRESS` — Worker is processing (set by Worker in E3)
- `ANALYSIS_COMPLETED` — analysis finished successfully (set by Worker in E3)
- `ANALYSIS_FAILED` — analysis failed after max retries (set by Worker in E3)

`CreditAnalysis.status` (tracks the Worker's internal processing state):
- `PENDING` — created with the analysis request; Worker not yet started
- `PROCESSING` — Worker acquired the task (idempotency guard fired; set by Worker in E3)
- `COMPLETED` — Worker persisted results (set by Worker in E3)
- `FAILED` — Worker encountered unrecoverable error (set by Worker in E3)

`OutboxEvent.status` (tracks the relay's publish state):
- `PENDING` — created; not yet published to SQS
- `PUBLISHED` — SQS confirmed receipt
- `FAILED` — relay exceeded max retries

**Database schema (both tables created in this migration):**

`credit_analysis`: `analysis_id` (UUID PK), `proposal_id` (FK → credit_proposal, UNIQUE — one analysis per proposal in MVP), `status` (VARCHAR, default `PENDING`), `created_at` (TIMESTAMPTZ), `updated_at` (TIMESTAMPTZ) — plus nullable result columns for E3 (see AR-14)

`outbox_event`: `event_id` (UUID PK), `analysis_id` (FK), `proposal_id` (FK), `correlation_id` (UUID), `status` (VARCHAR, default `PENDING`), `created_at` (TIMESTAMPTZ), `published_at` (TIMESTAMPTZ, nullable), `locked_until` (TIMESTAMPTZ, nullable), `retry_count` (INTEGER, default 0), `max_retries` (INTEGER, default 3), `last_error` (TEXT, nullable)

**And** `CreditAnalysis` is a `pydantic.BaseModel` in `domain/analysis.py` — no SQLAlchemy imports  
**And** `OutboxEvent` is a `pydantic.BaseModel` in `domain/analysis.py` — no SQLAlchemy imports  
**And** SQLAlchemy models live in `infrastructure/persistence/models/`  
**And** `AnalysisRepository` port supports `save` and `find_by_proposal_id`; `OutboxEventRepository` supports `save` and `find_pending_unlocked_with_lease`  
**And** a unit test validates each state enum value and confirms no overlap between proposal status values and analysis status values

*Traceability: FR-03, FR-04, BR-02, AR-04 (AD-4), AR-05 (AD-16), AR-13 (AD-8)*

---

### Story 2.6: Request Analysis Endpoint with Transactional Outbox (POST /proposals/{proposal_id}/analyses)

As a **credit analyst**,
I want to explicitly request a financial analysis for a registered proposal via `POST /proposals/{proposal_id}/analyses`,
So that analysis is triggered independently of registration, and the request is guaranteed to reach the Worker even if the relay restarts.

**Acceptance Criteria:**

**Given** a `proposal_id` that exists and has no analysis yet, with a valid `X-API-Key`  
**When** `POST /proposals/{proposal_id}/analyses` is called  
**Then** the response is HTTP 202 with body `{"analysis_id": "<uuid>", "proposal_id": "<uuid>", "status": "PENDING"}`  
**And** in a single database transaction: `CreditAnalysis(status=PENDING)` and `OutboxEvent(status=PENDING)` are inserted, and the proposal status is updated to `ANALYSIS_REQUESTED`  
**And** if the transaction commits but the relay has not yet published to SQS, the analysis remains retrievable with status `PENDING` — no data is lost  

**Given** a `proposal_id` that does not exist  
**When** `POST /proposals/{proposal_id}/analyses` is called  
**Then** the response is HTTP 404 with `PROPOSAL_NOT_FOUND`  

**Given** an analysis has already been requested for this proposal  
**When** `POST /proposals/{proposal_id}/analyses` is called again  
**Then** the response is HTTP 409 with `{"error": {"code": "ANALYSIS_ALREADY_REQUESTED", "message": "...", "trace_id": "..."}}`  

**Atomicity and concurrency guarantee:**  
All three operations execute inside a single database transaction in this order:  
1. `UPDATE credit_proposal SET status='ANALYSIS_REQUESTED' WHERE proposal_id=:id AND status='PENDING'`  
2. If `rowcount == 0` → rollback → return HTTP 409 (either proposal not found in PENDING state, or concurrent request already claimed it)  
3. If `rowcount == 1` → `INSERT INTO credit_analysis ...` → `INSERT INTO outbox_event (correlation_id = proposal.correlation_id, ...)` → commit  

Two simultaneous requests for the same proposal result in exactly one succeeding and one receiving HTTP 409 — PostgreSQL row-level locking on the UPDATE ensures no duplicate analyses or OutboxEvents are ever created  

**And** the `CreditAnalysis` UNIQUE constraint on `proposal_id` provides a database-level safety net against duplicates even if application-level logic is bypassed  
**And** the use case `RequestAnalysisUseCase` lives in `application/use_cases/request_analysis.py`  
**And** integration tests cover: success (verify outbox_event.correlation_id matches proposal.correlation_id), proposal not found, duplicate concurrent request (simulate with two transactions), full transaction rollback (if analysis insert fails, outbox event must not exist and proposal status must remain PENDING)

*Traceability: FR-03, BR-02, BR-03, AR-04 (AD-4), AR-08 (AD-8 state machine)*

---

### Story 2.7: Outbox Relay Background Task

As a **system**,
I want a reliable background relay that publishes Outbox events to SQS with short transactions, lease-based concurrency, retry backoff, and graceful shutdown,
So that every analysis request is eventually delivered to the Worker even if the API restarts or SQS is transiently unavailable.

**Acceptance Criteria:**

**Relay execution pattern — three-phase, no transaction held during SQS call:**

Phase 1 — Lease (short transaction):  
`SELECT ... FROM outbox_event WHERE status='PENDING' AND (locked_until IS NULL OR locked_until < now()) FOR UPDATE SKIP LOCKED LIMIT :batch_size`  
→ `UPDATE outbox_event SET locked_until = now() + interval ':lease_seconds' WHERE event_id IN (...)`  
→ COMMIT (row lock released; event is leased, not indefinitely locked)  

Phase 2 — Publish (outside any transaction):  
Call `sqs_client.send_message(...)` via `asyncio.to_thread()` with payload `{"analysisId": "...", "proposalId": "...", "correlationId": "..."}`  

Phase 3a — Confirm success (short transaction):  
`UPDATE outbox_event SET status='PUBLISHED', published_at=now() WHERE event_id=:id` → COMMIT  

Phase 3b — Record failure (short transaction):  
`UPDATE outbox_event SET retry_count=retry_count+1, last_error=:msg, locked_until=now() + :backoff WHERE event_id=:id`  
→ If `retry_count >= max_retries`: set `status='FAILED'` → COMMIT  

**Duplicate delivery contract:**  
If Phase 3a succeeds at SQS but the PostgreSQL UPDATE in Phase 3a fails (network partition), the event's lease expires and it is re-published → duplicate SQS message. The Worker MUST handle idempotency in E3 (AD-5). This is a documented, accepted trade-off.  

**Given** one or more `OutboxEvent` records with `status = PENDING` and expired or null `locked_until`  
**When** the relay coroutine runs  
**Then** it leases events in batches (batch size configurable via env var)  
**And** each event is published to SQS and confirmed as described above  
**And** backoff for retry `n` is `min(2^n, 60)` seconds  

**Given** an event has `retry_count >= max_retries`  
**When** Phase 3b runs  
**Then** its `status` is set to `FAILED` and a structured error log is emitted (no crash)  

**Given** no eligible pending events  
**When** the relay coroutine runs  
**Then** it sleeps for the configured poll interval (env var, default 2 s) before the next cycle  

**Given** the API process receives SIGTERM  
**When** the FastAPI lifespan shutdown hook runs  
**Then** the relay task is cancelled; it detects `CancelledError`, completes or rolls back its current phase, and exits cleanly  

**And** the relay is started as a background `asyncio.Task` inside the FastAPI `lifespan` context — the same pattern as the DB engine lifecycle from Story 1.4  
**And** the SQS boto3 client is the module-level singleton from Story 1.6 — never re-created per cycle  
**And** an integration test using Testcontainers + LocalStack verifies: PENDING event → relay runs → SQS message received → event status = PUBLISHED

*Traceability: FR-04, AR-04 (AD-4), AR-06 (AD-17 asyncio.to_thread), AR-17 (AD-15 idempotency contract — Worker handles duplicates in E3)*

---

## Epic 3: Automated Analysis Engine

**Goal:** The system processes credit proposals end-to-end: deterministic financial calculations and eligibility decisions run independently of the LLM; the AI agent enriches findings using tool calls; the Worker orchestrates the full pipeline and persists a complete, structured result. After this epic, Ana can poll an analysis to completion.

**FRs:** FR-04, FR-05, FR-06, FR-07, FR-08, FR-09, FR-10, FR-11, FR-12, FR-13
**NFRs:** NFR-02 (resilience/idempotency), NFR-03 (concurrency), NFR-06 (financial reliability), NFR-08 (cost control)
**BRs:** BR-04, BR-05, BR-06, BR-07, BR-08, BR-09, BR-10, BR-11, BR-12, BR-13
**ADs:** AD-5 (idempotency), AD-6 (LLM authority), AD-7 (Decimal), AD-8 (state machine), AD-9 (immutability), AD-10 (policy versioning), AD-11 (tool boundary), AD-12 (LangGraph schema), AD-13 (Bedrock isolation), AD-15 (Worker commit before SQS delete), AD-17 (asyncio concurrency)

**Incremental delivery phases:**
- Phase 1 (stories 3.1–3.2): Deterministic calculators — no LLM dependency
- Phase 2 (stories 3.3–3.4): Credit policy persistence and DecisionEngine — no LLM dependency
- Phase 3 (stories 3.5–3.6): Bedrock configuration and agent tool functions
- Phase 4 (stories 3.7–3.11): LangGraph agent, Worker pipeline, result persistence, query endpoint, and agent evaluation

---

### Story 3.1: Installment Calculator (Price Formula)

As a **system**,
I want a `InstallmentCalculator` that computes the monthly installment using the Price (Tabela Price) formula with Python `Decimal` arithmetic,
So that installment values are reproducible, exact, and independent of any LLM.

**Acceptance Criteria:**

**Formula:** `PMT = PV × [i × (1 + i)^n] / [(1 + i)^n − 1]`  
where `PV` = requested_amount, `i` = monthly_interest_rate, `n` = num_installments  

**Given** `requested_amount = Decimal("10000.00")`, `monthly_interest_rate = Decimal("0.02")`, `num_installments = 12`  
**When** `InstallmentCalculator.calculate(pv, i, n)` is called  
**Then** the result is a `Decimal` rounded to 4 places with `ROUND_HALF_EVEN`  
**And** the result matches the reference value for these inputs (documented in the test fixture)  

**Given** `monthly_interest_rate = Decimal("0.00")` (zero-rate edge case)  
**When** `calculate` is called  
**Then** the result is `Decimal(pv / n)` rounded to 4 places — no division-by-zero error  

**Given** `num_installments = 1`  
**When** `calculate` is called  
**Then** the result equals `pv × (1 + i)` rounded to 4 places  

**And** the calculator is a pure Python class in `financial_ai/domain/calculator.py` — no LLM, no SQLAlchemy, no boto3 imports  
**And** all intermediate computations use `Decimal`; no `float` at any step  
**And** the rounding mode is `decimal.ROUND_HALF_EVEN` applied only to the final result  
**And** unit tests include: reference value, zero rate, single installment, large amounts (PV = 1,000,000), very small rate (0.0001)

*Traceability: FR-05, BR-04, AR-07 (AD-7)*

---

### Story 3.2: Debt Ratio Calculator

As a **system**,
I want a `DebtRatioCalculator` that computes the income commitment ratio and maps it to an eligibility signal,
So that the percentage of income committed to debt is deterministic and its eligibility interpretation is independent of any LLM.

**Acceptance Criteria:**

**Formula:** `commitment_ratio = (current_monthly_debt + new_installment) / net_monthly_income`  

**Given** known input values  
**When** `DebtRatioCalculator.calculate(current_debt, new_installment, net_income)` is called  
**Then** the result is a `Decimal` commitment ratio rounded to 6 decimal places with `ROUND_HALF_EVEN`  
**And** `net_monthly_income = Decimal("0")` raises a `DivisionByZeroError` with a clear message  

**Eligibility mapping (BR-06):**

| commitment_ratio | signal |
|---|---|
| ≤ 0.30 | `ELIGIBLE` |
| > 0.30 and ≤ 0.40 | `REQUIRES_REVIEW` |
| > 0.40 | `NOT_ELIGIBLE` |

**Boundary tests:**  
- `ratio = Decimal("0.3000")` → `ELIGIBLE`  
- `ratio = Decimal("0.3001")` → `REQUIRES_REVIEW`  
- `ratio = Decimal("0.4000")` → `REQUIRES_REVIEW`  
- `ratio = Decimal("0.4001")` → `NOT_ELIGIBLE`  

**Given** `monthly_subsistence_expenses` is provided  
**When** the ratio is calculated  
**Then** subsistence expenses do NOT affect the ratio formula (BR-07) — they are returned as a separate field for agent findings, not part of the eligibility threshold  

**And** the calculator lives in `financial_ai/domain/calculator.py` alongside `InstallmentCalculator`  
**And** no float arithmetic at any step  
**And** the eligibility signal type is a `StrEnum` or string literal (not a bare string constant) shared with `DecisionEngine`

*Traceability: FR-06, BR-05, BR-06, BR-07, AR-07 (AD-7)*

---

### Story 3.3: Credit Policy Domain & Persistence

As a **system**,
I want versioned `CreditPolicy` records persisted in PostgreSQL as immutable rows,
So that every analysis can reference the exact policy version consulted and policy history is never lost.

**Acceptance Criteria:**

**Given** migrations are applied  
**When** `alembic upgrade head` runs  
**Then** the `credit_policy` table is created with: `policy_id` (UUID PK), `version_code` (VARCHAR, unique), `status` (`ACTIVE` | `SUPERSEDED`), `effective_from` (TIMESTAMPTZ), `effective_to` (TIMESTAMPTZ, nullable), `parameters` (JSONB — thresholds, limits, configurable rules), `created_at` (TIMESTAMPTZ)  

**And** the table has a partial unique index on `status = 'ACTIVE'` (only one active policy at a time)  

**Immutability rule (AR-15):** No `UPDATE` statement ever touches a `credit_policy` row after creation. A new policy version = a new row with a new `version_code`; the previous row's `status` is set to `SUPERSEDED`.  

**Given** a new policy version is created while an `ACTIVE` policy exists  
**When** `PolicyRepository.create_new_version(policy)` is called  
**Then** it runs in one transaction: INSERT new row (status=ACTIVE) + UPDATE old row (status=SUPERSEDED)  

**Given** no ACTIVE policy exists  
**When** `PolicyRepository.find_active()` is called  
**Then** it raises `NoPolicyFoundError` — never returns `None` silently  

**Given** the active policy has an `effective_to` in the past  
**When** `PolicyRepository.find_active()` is called  
**Then** it raises `NoPolicyFoundError` — an expired policy is not returned as active  

**Policy version immutability for historical analyses (BR-09):**  
When an analysis is created (Story 3.9), the `policy_version_code` AND a snapshot of the policy `parameters` JSONB are copied into `agent_execution.policy_snapshot` — a write-once column. Future policy changes never retroactively alter the parameters stored with any historical analysis.  

**And** `PolicyRepository.find_active()` returns both the `version_code` and the full `parameters` JSONB — the tool `get_credit_policy()` passes both to the agent  
**And** a seed migration inserts one default ACTIVE policy for development and testing  
**And** `CreditPolicy` is a `pydantic.BaseModel` in `domain/policy.py` — no SQLAlchemy imports  
**And** the SQLAlchemy model lives in `infrastructure/persistence/models/`  
**And** integration tests cover: find active (with parameters), create new version (old SUPERSEDED), NoPolicyFoundError on missing, NoPolicyFoundError on expired, policy update does not alter historical analysis snapshot

**GET /policies/active — external query endpoint (FR-07):**

**Given** a valid `X-API-Key` and an active, non-expired policy exists  
**When** `GET /policies/active` is called  
**Then** the response is HTTP 200 with body: `{"version_code": "...", "effective_from": "<iso8601>", "effective_to": "<iso8601 or null>", "parameters": {...}}`  

**Given** no active policy exists (or the only ACTIVE policy has an expired `effective_to`)  
**When** `GET /policies/active` is called  
**Then** the response is HTTP 404 with `{"error": {"code": "POLICY_NOT_FOUND", "message": "No active policy found", "trace_id": "..."}}`  

**And** the endpoint is read-only — `GET` semantics; the route handler delegates to `PolicyRepository.find_active()` with no side effects  
**And** the endpoint requires a valid `X-API-Key` (auth middleware from Story 1.7)  
**And** the use case `QueryActivePolicyUseCase` lives in `application/use_cases/query_policy.py`  
**And** the response schema (`PolicyResponse`) is a Pydantic model in `api/schemas/` with fields: `version_code`, `effective_from`, `effective_to`, `parameters`  
**And** integration tests also cover: `GET /policies/active` returns HTTP 200 with full policy body; `GET /policies/active` with no active policy returns HTTP 404

*Traceability: FR-07, BR-08, BR-09, AR-12, AR-15 (AD-10)*

---

### Story 3.4: DecisionEngine

As a **system**,
I want a `DecisionEngine` that applies deterministic eligibility rules to produce a `CreditDecision`,
So that the final eligibility outcome is always computed from code, never from an LLM response.

**Acceptance Criteria:**

**Inputs to `DecisionEngine.evaluate(commitment_ratio, agent_recommendation, missing_fields)`:**
- `commitment_ratio`: `Decimal` from `DebtRatioCalculator`
- `agent_recommendation`: `str` advisory from the LLM (used only to flag REQUIRES_REVIEW, never to set ELIGIBLE or NOT_ELIGIBLE)
- `missing_fields`: `list[str]` — fields the agent found absent or inconsistent

**Decision rules (applied in priority order):**

1. If `missing_fields` is non-empty → `NOT_ELIGIBLE` with reason `MISSING_REQUIRED_FIELDS` (BR-12)
2. If `commitment_ratio > Decimal("0.40")` → `NOT_ELIGIBLE` with reason `DEBT_RATIO_EXCEEDED`
3. If `commitment_ratio > Decimal("0.30")` → `REQUIRES_REVIEW` with reason `DEBT_RATIO_REVIEW_REQUIRED`
4. If `agent_recommendation` signals insufficient information → `REQUIRES_REVIEW` with reason `AGENT_FLAGGED_INSUFFICIENT_DATA` (BR-13)
5. Otherwise → `ELIGIBLE` with reason `ALL_CRITERIA_MET`

**Given** `commitment_ratio = Decimal("0.25")` and no missing fields and no agent flags  
**When** `DecisionEngine.evaluate(...)` is called  
**Then** the result is `CreditDecision(outcome=ELIGIBLE, reason=ALL_CRITERIA_MET)`  

**Given** `commitment_ratio = Decimal("0.45")`  
**When** `DecisionEngine.evaluate(...)` is called  
**Then** the result is `CreditDecision(outcome=NOT_ELIGIBLE, reason=DEBT_RATIO_EXCEEDED)` — regardless of `agent_recommendation`  

**Separation of concerns (architectural invariant — AD-6):**

| Layer | Responsibility | Authority |
|---|---|---|
| `InstallmentCalculator` / `DebtRatioCalculator` | Produce numerical inputs (PMT, ratio) | Sole source for financial figures |
| `DecisionEngine` | Apply thresholds → deterministic outcome | Sole authority for ELIGIBLE / NOT_ELIGIBLE / REQUIRES_REVIEW |
| LLM / CreditAnalysisAgent | Identify risks, explain context, flag concerns | Advisory only — never sets or overrides the deterministic outcome |

**Boundary precision tests (required):**

| Input ratio | Expected outcome |
|---|---|
| `Decimal("0.2999")` | `ELIGIBLE` |
| `Decimal("0.3000")` | `ELIGIBLE` |
| `Decimal("0.3001")` | `REQUIRES_REVIEW` |
| `Decimal("0.3999")` | `REQUIRES_REVIEW` |
| `Decimal("0.4000")` | `REQUIRES_REVIEW` |
| `Decimal("0.4001")` | `NOT_ELIGIBLE` |

**And** `DecisionEngine` is a pure Python class in `financial_ai/domain/engine.py` — zero imports from infrastructure, ai, or application  
**And** `CreditDecision` is a `pydantic.BaseModel` — outcome is a `StrEnum` with values `ELIGIBLE | NOT_ELIGIBLE | REQUIRES_REVIEW`  
**And** even if the LLM `recommendation` string contains "ELIGIBLE" or "NOT_ELIGIBLE", `DecisionEngine` ignores it for the deterministic rules — the LLM can only contribute to rule 4 (`REQUIRES_REVIEW` via `AGENT_FLAGGED_INSUFFICIENT_DATA`)  
**And** unit tests cover all five decision rules, all six boundary rows above, and the invariant that no LLM string can produce ELIGIBLE or NOT_ELIGIBLE on its own

*Traceability: FR-11, BR-06, BR-10, BR-11, BR-12, BR-13, AR-07 (AD-6, AD-7)*

---

### Story 3.5: Bedrock Configuration & LangChain AWS Integration

As a **developer**,
I want a `ChatBedrock` client configured via `pydantic-settings` and accessible from the AI infrastructure layer,
So that LLM calls are routed to Amazon Bedrock with retry logic, and no Bedrock imports leak into domain or application code.

**Acceptance Criteria:**

**Given** `BEDROCK_MODEL_ID` and `AWS_DEFAULT_REGION` are set in the environment  
**When** `BedRockConfig.create_chat_model()` is called  
**Then** a `ChatBedrock` instance is returned configured with the model ID, region, and retry settings (max_retries, timeout) from config  

**Configuration (all via env vars, no hardcoded defaults for limits):**

| Setting | Env var | Description |
|---|---|---|
| Model ID | `BEDROCK_MODEL_ID` | Claude model ARN or ID |
| Region | `AWS_DEFAULT_REGION` | Bedrock service region |
| Request timeout | `BEDROCK_TIMEOUT_SECONDS` | Per-invocation timeout (e.g., 30s) |
| Max input tokens | `BEDROCK_MAX_INPUT_TOKENS` | Truncation guard before sending |
| Max output tokens | `BEDROCK_MAX_OUTPUT_TOKENS` | Cap on LLM completion length |
| Max retries | `BEDROCK_MAX_RETRIES` | Max retry attempts (e.g., 3) |
| Max cost per analysis | `MAX_COST_PER_ANALYSIS_USD` | Per-analysis cost ceiling |

**Retry strategy — exponential backoff with full jitter (no retry storms):**  
`wait_seconds = min(2^attempt + random.uniform(0, 1), 30)`  
Applies to: throttling (HTTP 429 / `ThrottlingException`), timeout, and transient 5xx errors  

**Given** Bedrock returns a throttling error  
**When** the retry budget (`BEDROCK_MAX_RETRIES`) is not exhausted  
**Then** the call is retried after the calculated wait; no concurrent retry is spawned (Semaphore from Story 3.8 prevents storms)  

**Given** all retries are exhausted or a non-retryable error occurs  
**When** the Bedrock adapter raises  
**Then** it raises `BedrockUnavailableError` — the `AnalysisJobCoordinator` catches this and marks the analysis `FAILED` with `last_error = BEDROCK_UNAVAILABLE`  

**Given** estimated token usage for the request exceeds `MAX_COST_PER_ANALYSIS_USD` (derived from token counts × per-token price, configurable)  
**When** the adapter evaluates the request  
**Then** it raises `CostLimitExceededError` before invoking Bedrock — the coordinator marks the analysis `FAILED` with `last_error = COST_LIMIT_EXCEEDED`  

**And** `ChatBedrock` and all `langchain_aws` imports exist ONLY in `infrastructure/ai/` — `grep -r "ChatBedrock\|langchain_aws\|bedrock" financial_ai/domain financial_ai/application` returns zero matches (AD-13)  
**And** a unit test mocks `ChatBedrock` and verifies: retry is called on 429, `BedrockUnavailableError` is raised after exhaustion, `CostLimitExceededError` is raised on cost breach

*Traceability: FR-08, AR-18 (AD-13), NFR-02 (Bedrock retry), NFR-08 (cost control)*

---

### Story 3.6: Agent Tool Functions

As a **system**,
I want exactly three `@tool`-decorated functions bound to the `CreditAnalysisAgent`,
So that the agent can call financial calculators and retrieve the active credit policy through a well-defined tool boundary.

**Acceptance Criteria:**

**Tool 1 — `calculate_installment(requested_amount, monthly_interest_rate, num_installments)`:**  
Calls `InstallmentCalculator.calculate()` from `domain/calculator.py` and returns `{"installment_value": "<Decimal as string>", "formula": "price"}`  

**Tool 2 — `analyze_debt_ratio(current_monthly_debt, new_installment, net_monthly_income, monthly_subsistence_expenses)`:**  
Calls `DebtRatioCalculator.calculate()` and returns `{"commitment_ratio": "<Decimal as string>", "eligibility_signal": "<ELIGIBLE|REQUIRES_REVIEW|NOT_ELIGIBLE>", "subsistence_flag": <bool>}`  
— Note: `eligibility_signal` is advisory for the agent; `DecisionEngine` makes the authoritative decision  

**Tool 3 — `get_credit_policy()`:**  
Calls `PolicyRepository.find_active()` (via dependency injection, not a global import) and returns `{"version_code": "...", "effective_from": "...", "parameters": {...}}`  

**Given** valid inputs are passed to any tool  
**When** the tool is invoked  
**Then** it returns a `dict` (not a domain entity) — LangGraph serialises tool outputs to the graph state  

**Given** `get_credit_policy()` is called and no active policy exists  
**When** the tool executes  
**Then** it raises a `ToolExecutionError` (never `NoPolicyFoundError` — domain exceptions must not leak into the agent layer)  

**And** all three tools are decorated with `@tool` from `langchain_core.tools`  
**And** all three tools live in `infrastructure/ai/tools.py`  
**And** the tools contain ONLY delegation calls — no business logic, no direct SQL  
**And** exactly these three tools are bound at `StateGraph` construction time — no additional tools may be added without a new AD (AR-08, AD-11)  
**And** unit tests for each tool mock the domain dependencies and verify correct delegation and output shape

*Traceability: FR-09, BR-04, BR-05, BR-07, AR-08 (AD-11)*

---

### Story 3.7: LangGraph StateGraph & CreditAnalysisAgent

As a **system**,
I want a `CreditAnalysisAgent` implemented as a LangGraph `StateGraph` with a dedicated PostgreSQL checkpointer,
So that agent execution is checkpointed, traceable, and isolated from business tables.

**Acceptance Criteria:**

**Given** the LangGraph schema has been initialised (by `langgraph-checkpoint-postgres` library)  
**When** `CreditAnalysisAgent.run(proposal_data, thread_id)` is invoked  
**Then** the agent's intermediate state is persisted in the `langgraph` PostgreSQL schema — no writes to business tables (credit_proposal, credit_analysis, etc.) during graph execution (AD-12)  

**Given** the graph compiles  
**When** `graph = build_graph().compile(checkpointer=PostgresSaver(...), recursion_limit=20)`  
**Then** exactly three tools are bound (from Story 3.6), `recursion_limit=20` is set, and no additional configuration is needed at call time  

**Given** the graph runs to completion  
**When** `AgentResult` is extracted from the final graph state  
**Then** `AgentResult` contains: `findings: list[AgentFinding]`, `recommendation: str`, `policy_version_code: str`, `tools_called: list[str]`, `token_usage: dict`  

**Typed agent state:**  
`AnalysisState(TypedDict)` fields: `messages: list[BaseMessage]`, `proposal_data: dict`, `tools_called: list[str]`, `token_usage: dict`, `findings: list[dict]`  
The state is private to LangGraph; the coordinator extracts `AgentResult` from it after completion — the state is never used as the source of truth for financial data or the final decision.  

**Deterministic `thread_id`:**  
`thread_id = f"analysis-{analysis_id}"` — unique per `CreditAnalysis`, passed to `graph.ainvoke(config={"configurable": {"thread_id": thread_id}})`. Using `analysis_id` ensures: (a) checkpoint is isolated per analysis, (b) recovery on Worker restart resumes the correct graph.  

**Schema isolation (AD-12):**  
`PostgresSaver.setup()` creates `langgraph.*` tables in the `langgraph` schema on Worker startup. No `langgraph.*` tables are touched by business transactions. No business tables are written during `graph.ainvoke()`.  

**Recovery and checkpoint resumption:**  
If the Worker crashes mid-analysis (after PROCESSING guard fired, before result persisted), on redelivery the idempotency guard sees status=PROCESSING (not PENDING) and skips re-execution — the analysis is marked FAILED by a cleanup job or the next Worker start. Checkpoints are available for post-mortem debugging but are not used for transparent resume in MVP (noted as post-MVP capability).  

**Checkpoint retention:**  
Checkpoints older than `LANGGRAPH_CHECKPOINT_RETENTION_DAYS` (env var, default 30) are candidates for deletion. No automated purge in MVP — retention is operational hygiene documented for post-MVP.  

**Given** the graph reaches `recursion_limit=20` without completing  
**When** a `GraphRecursionError` is raised  
**Then** the `AnalysisJobCoordinator` catches it, logs a structured error, and marks the analysis `FAILED` with `last_error = RECURSION_LIMIT_EXCEEDED`  

**And** `CreditAnalysisAgent` is implemented in `infrastructure/ai/graph.py`  
**And** `AgentFinding` and `AgentResult` are `pydantic.BaseModel` in `domain/analysis.py`  
**And** the system prompt injects `policy_version_code` and `parameters` at invocation time — never hardcoded  
**And** LangGraph checkpoints are the agent's working memory, not the system of record — the coordinator always writes `AgentResult` to business tables after completion  
**And** a unit test with mocked `ChatBedrock` verifies: graph compiles, tool list is exactly three, `AgentResult` is extractable, `thread_id` is deterministic

*Traceability: FR-08, FR-09, FR-10, AR-07 (AD-12), AR-08 (AD-11), NFR-07*

---

### Story 3.8: Worker SQS Consumer & Idempotency Guard

As a **system**,
I want the Worker to consume SQS messages, enforce the idempotency guard, and coordinate the analysis pipeline with bounded concurrency,
So that no analysis is executed twice even under duplicate SQS delivery, and concurrency is controlled.

**Acceptance Criteria:**

**Given** an SQS message arrives with `{"analysisId": "...", "proposalId": "...", "correlationId": "..."}`  
**When** the `AnalysisJobCoordinator` processes it  
**Then** it first executes: `UPDATE credit_analysis SET status='PROCESSING' WHERE analysis_id=:id AND status='PENDING'`  
**And** if `rowcount == 0` → the message is a duplicate; delete the SQS message and exit — no analysis runs (AD-5)  
**And** if `rowcount == 1` → proceed to pipeline execution  

**Given** the Worker is running with multiple messages queued  
**When** messages are dequeued  
**Then** at most 5 analyses run concurrently — `asyncio.Semaphore(5)` wraps every `CreditAnalysisAgent.run()` call (AR-09)  

**SQS visibility timeout and long-analysis handling:**  
`VISIBILITY_TIMEOUT_SECONDS` (env var) must be greater than P95 processing time + safety buffer (recommended: 300s). If an analysis approaches the visibility timeout while still running, the Worker extends it via `change_message_visibility` — called via `asyncio.to_thread()` when remaining time < 60s.  

**Dead Letter Queue:**  
`maxReceiveCount = 3` (configurable env var). After 3 failed deliveries, SQS moves the message to the DLQ. The DLQ is monitored; alerts are raised on non-empty DLQ.  

**Failure classification:**

| Error type | Handling |
|---|---|
| Transient (Bedrock throttle, transient DB error) | Retry within the current invocation (backoff per Story 3.5); analysis stays PROCESSING |
| Definitive — invalid message (missing analysisId) | Delete SQS message, log structured error, no DB write |
| Definitive — NoPolicyFoundError | Mark analysis FAILED, delete SQS message |
| Definitive — exhausted retries / COST_LIMIT_EXCEEDED | Mark analysis FAILED, delete SQS message |
| Definitive — GraphRecursionError / INVALID_AGENT_OUTPUT | Mark analysis FAILED, delete SQS message |

**Concurrency scope (AR-09):**  
`asyncio.Semaphore(5)` limits concurrent `CreditAnalysisAgent.run()` calls per Worker process. With N ECS tasks, global concurrency = N × 5. This is documented in deployment configuration, not enforced by code.  

**Idempotency under redelivery after failure:**  
If the Worker crashes after the PROCESSING guard fires but before results are persisted, the message becomes visible again. On redelivery, the guard sees `status=PROCESSING` (not PENDING) → rowcount=0 → skip and delete. The analysis stays PROCESSING until a cleanup mechanism resets it (post-MVP) or an operator intervenes.  

**And** the `correlation_id` from the SQS message payload is bound to structlog context for all log entries in this analysis  
**And** `AnalysisJobCoordinator` lives in `financial_ai/worker/coordinator.py`  
**And** integration tests (Testcontainers + LocalStack) cover: normal flow, idempotency guard on duplicate, definitive-failure message deleted, DLQ configured

*Traceability: FR-04, AR-09 (AD-17), AR-17 (AD-5, AD-15), NFR-02 (DLQ, resilience)*

---

### Story 3.9: Analysis Result Persistence & Audit Events

As a **system**,
I want the Worker to persist the complete analysis result, agent execution metadata, individual findings, and an immutable audit event atomically before deleting the SQS message,
So that results are never partial and every analysis is fully auditable from the moment it completes.

**Acceptance Criteria:**

**Five business records written in one transaction (ordered):**

| # | Table | Operation | Write-once? |
|---|---|---|---|
| 1 | `credit_analysis` | UPDATE: status=`COMPLETED`, result columns filled | Yes — result columns never overwritten (AR-14) |
| 2 | `agent_execution` | INSERT: model_version, prompt_version, input_tokens, output_tokens, tools_called_sequence, duration_ms, policy_snapshot | Yes — INSERT-only |
| 3 | `agent_finding` (N rows) | INSERT per finding: finding_type, severity, description, source_tool | Yes — INSERT-only |
| 4 | `audit_event` | INSERT: event_type=`ANALYSIS_COMPLETED`, analysis_id, proposal_id, decision_outcome, commitment_ratio, policy_version_code, timestamp | Yes — INSERT-only (AR-14) |
| 5 | `credit_proposal` | UPDATE: status=`ANALYSIS_COMPLETED` | — |

**Isolation from LangGraph:** LangGraph checkpoint tables (`langgraph.*`) are NOT part of this transaction. The coordinator extracts `AgentResult` from the graph state (in-memory) and writes it to the business tables above. LangGraph is the agent's working memory; PostgreSQL business tables are the domain truth.  

**Atomicity guarantees:**  
- All five writes succeed or all roll back  
- No analysis reaches status `COMPLETED` until all five records are committed  
- If the transaction rolls back, the SQS message is NOT deleted — it redelivers and the idempotency guard (Story 3.8) handles it  

**After commit:** `sqs_client.delete_message(receipt_handle)` via `asyncio.to_thread()` — called only after the transaction commits (AD-15)  

**Given** the analysis produces zero findings  
**When** the result is persisted  
**Then** zero `agent_finding` rows are inserted — this is valid, not an error  

**And** the Alembic migration for this story creates: `agent_execution`, `agent_finding`, `audit_event` tables  
**And** all domain entities are `pydantic.BaseModel` in `domain/`; all SQLAlchemy models in `infrastructure/persistence/models/`  
**And** integration tests verify: all five records written, SQS delete called only after commit, `credit_analysis` result columns cannot be overwritten

*Traceability: FR-10, FR-13, FR-15, BR-09, BR-15, AR-14 (AD-9), AR-17 (AD-15)*

---

### Story 3.10: Query Analysis Result Endpoint

As a **credit analyst**,
I want to query the status and result of a credit analysis by proposal ID,
So that after the Worker completes processing, I can read the structured findings, commitment ratio, and eligibility decision.

**Acceptance Criteria:**

**Given** an analysis exists for the proposal and its status is `COMPLETED`  
**When** `GET /proposals/{proposal_id}/analyses` is called with a valid `X-API-Key`  
**Then** the response is HTTP 200 with: `analysis_id`, `status`, `decision_outcome`, `commitment_ratio` (string Decimal), `installment_value` (string Decimal), `policy_version_code`, `agent_findings` (list), `recommendation` (string), `completed_at`  

**Given** the analysis status is `PENDING` or `PROCESSING`  
**When** `GET /proposals/{proposal_id}/analyses` is called  
**Then** the response is HTTP 200 with `status = PENDING | PROCESSING` and null result fields — the analyst continues polling  

**Given** no analysis exists for the proposal  
**When** `GET /proposals/{proposal_id}/analyses` is called  
**Then** the response is HTTP 404 with `ANALYSIS_NOT_FOUND`  

**And** all monetary and ratio values are returned as strings (never floats) in the JSON response  
**And** the use case `QueryAnalysisUseCase` lives in `application/use_cases/query_analysis.py`  
**And** the response schema (`AnalysisResponse`) is a Pydantic model in `api/schemas/` separate from domain entities  
**And** an integration test covers: COMPLETED response with all fields, PENDING response, not-found response

*Traceability: FR-12, AR-12, NFR-06 (Decimal as string)*

---

### Story 3.11: Agent Evaluation & Structured Output Validation

As a **developer**,
I want an evaluation suite with synthetic scenarios that validates the agent's structured output, handles invalid LLM responses, and tracks token costs,
So that I can verify end-to-end correctness, prevent schema regressions, and baseline token usage before deploying.

**Acceptance Criteria:**

**Synthetic scenario suite — 8 scenarios (all in `tests/e2e/scenarios/`, all use synthetic data, all mock Bedrock):**

| # | Scenario | Expected outcome |
|---|---|---|
| S1 | Low debt (ratio 0.20), stable income, 24 months employment | `ELIGIBLE` |
| S2 | Debt ratio exactly 0.30 | `ELIGIBLE` (boundary) |
| S3 | Debt ratio 0.3001 | `REQUIRES_REVIEW` (boundary) |
| S4 | Debt ratio exactly 0.40 | `REQUIRES_REVIEW` (boundary) |
| S5 | Debt ratio 0.4001 | `NOT_ELIGIBLE` (boundary) |
| S6 | No active policy (NoPolicyFoundError) | Analysis `FAILED`, `last_error = NO_ACTIVE_POLICY` |
| S7 | LLM returns unparseable JSON | Analysis `FAILED`, `last_error = INVALID_AGENT_OUTPUT` |
| S8 | Bedrock timeout / all retries exhausted | Analysis `FAILED`, `last_error = BEDROCK_UNAVAILABLE` |

**Additional scenarios verified without fixture files (unit/integration level):**

| # | Scenario | Expected behaviour |
|---|---|---|
| S9 | Proposal with `net_monthly_income = 0` | `ValidationError` before analysis starts (Story 2.1) |
| S10 | Prompt injection: LLM response contains `"outcome": "ELIGIBLE"` for a ratio > 0.40 | `DecisionEngine` ignores it → `NOT_ELIGIBLE` |
| S11 | Duplicate SQS message (analysis already PROCESSING) | Idempotency guard fires, message deleted, no re-execution |

**Given** any scenario S1–S5 runs end-to-end  
**When** the analysis completes  
**Then** `AgentResult` passes Pydantic schema validation (findings non-null, recommendation non-empty, policy_version_code present)  
**And** `decision_outcome` matches the expected outcome  
**And** `tools_called_sequence` contains all three tool names  
**And** `agent_execution.input_tokens` and `agent_execution.output_tokens` are persisted > 0  

**Given** scenario S10 runs  
**When** the coordinator calls `DecisionEngine.evaluate()` with the (injected) agent recommendation  
**Then** `decision_outcome = NOT_ELIGIBLE` — the LLM string does not override the deterministic ratio threshold  

**And** each fixture is a JSON file with: input proposal fields, mocked Bedrock response, expected `decision_outcome`, expected `last_error` (if FAILED)  
**And** a helper `run_analysis_scenario(fixture_path)` drives the full pipeline in-process against Testcontainers  
**And** no real Bedrock API calls are made in the test suite  
**And** all scenarios use exclusively synthetic financial data (no real client data)

*Traceability: FR-08, FR-09, FR-10, FR-11, NFR-08 (token control), NFR-06 (structured output validation), AD-6 (LLM advisory only)*

---

## Epic 4: Audit Trail & Full Traceability

**Goal:** Auditors can retrieve the complete, immutable history of any analysis — from submission through tool calls to the final deterministic decision — and verify that no original result has been altered. The writing of audit records already happens in E3; this epic delivers the query interfaces and immutability safeguards that make the system fully auditable.

**FRs:** FR-14, FR-15
**NFRs:** NFR-07 (auditability), NFR-04 (tracing)
**BRs:** BR-02, BR-09, BR-15
**ADs:** AD-9 (INSERT-only audit), AD-10 (policy versioning)

---

### Story 4.1: Full Audit Trail Query Endpoint

As an **auditor**,
I want to retrieve the complete audit record for a specific analysis by proposal ID,
So that I can reconstruct exactly what happened — which model, policy, tools, calculations, and decision — and verify it matches the original output.

**Acceptance Criteria:**

**Given** an analysis with status `COMPLETED` exists for `proposal_id`  
**When** `GET /proposals/{proposal_id}/analyses/{analysis_id}/audit` is called with a valid `X-API-Key`  
**Then** the response is HTTP 200 with all FR-15 fields:  
  - `proposal_id`, `analysis_id`  
  - `model_version` (from `agent_execution`)  
  - `prompt_version` (from `agent_execution`)  
  - `policy_version_code` and `policy_snapshot` (parameters at time of analysis — from `agent_execution`)  
  - `tools_called_sequence` (ordered list of tool names and call timestamps)  
  - `installment_value` (Decimal as string) and `commitment_ratio` (Decimal as string)  
  - `agent_findings` (list with finding_type, severity, description, source_tool)  
  - `decision_outcome` (`ELIGIBLE | NOT_ELIGIBLE | REQUIRES_REVIEW`)  
  - `input_tokens`, `output_tokens`  
  - `created_at`, `completed_at`  

**Given** the analysis exists but its status is `PENDING` or `PROCESSING`  
**When** the audit endpoint is called  
**Then** the response is HTTP 200 with partial data (fields available so far) and `status` indicating processing is in progress  

**Given** neither the proposal nor the analysis exists  
**When** the audit endpoint is called  
**Then** the response is HTTP 404 with `ANALYSIS_NOT_FOUND`  

**Pagination and filtering:**  
The endpoint supports `?limit=` (default 50, max 200) and `?cursor=` (opaque cursor encoding last `created_at` + `event_id`) for cursor-based pagination  
The endpoint supports `?event_type=` to filter audit events by type (e.g., `ANALYSIS_COMPLETED`, `HUMAN_REVIEW_SUBMITTED`)  
Results are ordered `created_at ASC, event_id ASC` — deterministic even when two events share the same timestamp  

**Data sensitivity (NFR-07):**  
The audit response MUST NOT include: raw API key values, AWS credentials, full LLM prompt text, full LLM completion text  
The `tools_called_sequence` may include tool names and call durations but not raw financial input values passed to each tool call  
`policy_snapshot` exposes policy parameters (thresholds, limits) — this is required for auditability and is intentional  
Monetary fields (`installment_value`, `commitment_ratio`) ARE included — they are audit-required calculation results, not raw client inputs  

**And** `policy_snapshot` reflects the policy parameters at the time of analysis — not the current active policy  
**And** the response schema (`AuditResponse`) is a Pydantic model in `api/schemas/`  
**And** the use case `QueryAuditUseCase` lives in `application/use_cases/query_analysis.py`  
**And** an integration test covers: complete audit response, pagination cursor, event_type filter, partial (in-progress), not-found, policy_snapshot vs current policy mismatch, sensitive fields absent from response

*Traceability: FR-15, BR-09, BR-15, NFR-07*

---

### Story 4.2: Proposal Execution History Endpoint

As an **auditor**,
I want to retrieve the complete execution history of all analyses for a proposal in chronological order,
So that I can see every attempt (including retries and failures) and understand how the final result was reached.

**Acceptance Criteria:**

**Given** a proposal with one or more analyses (including failed attempts)  
**When** `GET /proposals/{proposal_id}/history` is called with a valid `X-API-Key`  
**Then** the response is HTTP 200 with a list of analysis summaries in `created_at` ascending order  
**And** each entry contains: `analysis_id`, `status`, `decision_outcome` (null if not completed), `created_at`, `completed_at` (null if not completed), `last_error` (null if not failed)  
**And** the list includes ALL analyses for the proposal — completed, failed, and in-progress  

**Given** a proposal with no analyses  
**When** `GET /proposals/{proposal_id}/history` is called  
**Then** the response is HTTP 200 with an empty `analyses` list (not 404)  

**Given** a `proposal_id` that does not exist  
**When** `GET /proposals/{proposal_id}/history` is called  
**Then** the response is HTTP 404 with `PROPOSAL_NOT_FOUND`  

**Attempt differentiation:**  
Each analysis entry carries: `analysis_id`, `attempt_number` (1 = original, 2+ = reprocessing), `is_reprocessing` (bool), `status`, `decision_outcome` (null if not completed), `last_error` (null if not failed), `correlation_id`, `created_at`, `completed_at` (null if not completed)  
`correlation_id` is the same across all attempts for the same proposal (set at registration) — allows log correlation across the full lifecycle  
`attempt_number` is derived from `created_at` order among analyses for the same proposal — no separate counter column needed  

**Pagination:**  
Supports `?limit=` (default 50, max 200) — proposals with many retry cycles can accumulate many records  
Results ordered `created_at ASC` — deterministic  

**And** the response schema (`ExecutionHistoryResponse`) is a Pydantic model in `api/schemas/`  
**And** an integration test covers: proposal with one completed analysis, proposal with one failed + one reprocessed completed (verify attempt_number and is_reprocessing), proposal with no analyses, unknown proposal_id, correlation_id present on all entries

*Traceability: FR-14, BR-02, NFR-07*

---

### Story 4.3: Audit Record Immutability Safeguards

As an **auditor**,
I want the system to enforce that audit records and analysis results can never be modified after creation,
So that I can trust the audit trail as the permanent, unaltered record of what the system produced.

**Acceptance Criteria:**

**At the application layer:**  
`AuditEventRepository` has no `update` or `delete` method — only `save` (INSERT)  
`AgentExecutionRepository` has no `update` method  
`AgentFindingRepository` has no `update` or `delete` method  
`AnalysisRepository.update_result()` may only write to result columns when `credit_analysis.status = PROCESSING` — a guard raises `ImmutabilityViolationError` if called on a COMPLETED analysis  

**At the database layer (migration in this story):**  
A PostgreSQL `RULE` or `CHECK` constraint is added to `audit_event` to block `UPDATE` and `DELETE` statements  
The `credit_analysis` result columns (`decision_outcome`, `commitment_ratio`, `installment_value`, `policy_version_code`, `completed_at`) are set to NOT NULL only after the first write — enforcing that they are set once and never cleared  

**Database-level protection (primary enforcement layer):**  

A PostgreSQL `BEFORE UPDATE OR DELETE` trigger is created on `audit_event`:  
```sql
CREATE OR REPLACE FUNCTION prevent_audit_event_mutation()
RETURNS TRIGGER AS $$
BEGIN
  RAISE EXCEPTION 'audit_event rows are immutable';
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER audit_event_immutable
BEFORE UPDATE OR DELETE ON audit_event
FOR EACH ROW EXECUTE FUNCTION prevent_audit_event_mutation();
```  
This fires before any modification and raises an exception — protecting against direct SQL, ORM bypasses, and administrative mistakes.  

**Application-user permission restriction (enforced by migration):**  
The application database user (`financial_ai_app`) is granted only `INSERT, SELECT` on `audit_event` and `agent_finding` — no `UPDATE` or `DELETE` privileges.  
This is applied in the Alembic migration for this story using `GRANT` statements.  

**Application-layer guard (defence-in-depth, secondary):**  
`AuditEventRepository` has no `update` or `delete` method — raises `ImmutabilityViolationError` if somehow called  
`AnalysisRepository.update_result()` checks `status = PROCESSING` before writing result columns  

**Given** application code attempts to call `update` on `AuditEventRepository`  
**When** the method is invoked  
**Then** `ImmutabilityViolationError` is raised before any SQL runs  

**Given** a raw SQL `UPDATE` is issued directly against `audit_event` by the app user  
**When** PostgreSQL processes it  
**Then** the trigger fires and the statement is rejected with an exception — no row is modified  

**Given** a raw SQL `DELETE` is issued directly against `audit_event`  
**When** PostgreSQL processes it  
**Then** the trigger fires and the statement is rejected  

**And** a unit test verifies the repository has no update/delete method  
**And** integration tests (Testcontainers) verify: (a) direct `UPDATE` on `audit_event` raises exception, (b) direct `DELETE` raises exception, (c) INSERT succeeds, (d) app user lacks UPDATE/DELETE privileges on audit_event

*Traceability: FR-15, BR-15, NFR-07, AR-14 (AD-9)*

---

## Epic 5: Human Review Workflow

**Goal:** Credit analysts can record a review decision and justification for proposals that required escalation, and retrieve the full review history. Reviews are additive — each is a new record and never overwrites a prior decision or the original analysis result.

**FRs:** FR-16
**NFRs:** NFR-07 (auditability — reviews additive and auditable)
**BRs:** BR-14 (reviewer ID + justification required), BR-15 (original results immutable)
**ADs:** AD-9 (INSERT-only), AD-14 (auth layer)

---

### Story 5.1: Human Review Domain Entity & Persistence

As a **developer**,
I want a `HumanReview` domain entity with all required fields and an INSERT-only repository,
So that review decisions can be persisted without any possibility of overwriting prior reviews or the original analysis result.

**Acceptance Criteria:**

**Given** migrations are applied  
**When** `alembic upgrade head` runs  
**Then** the `human_review` table is created with: `review_id` (UUID PK), `proposal_id` (FK → credit_proposal), `analysis_id` (FK → credit_analysis), `reviewer_id` (VARCHAR, required — BR-14), `decision` (`APPROVED | REJECTED | ESCALATED`), `justification` (TEXT, required — BR-14), `created_at` (TIMESTAMPTZ)  

**And** there is no `UPDATE` or `DELETE` operation on `human_review` — the `HumanReviewRepository` exposes only `save(review)` and `find_by_proposal_id(proposal_id)`  

**Required fields and validation:**

| Field | Type | Rule |
|---|---|---|
| `review_id` | UUID | System-generated |
| `proposal_id` | UUID | FK → credit_proposal |
| `analysis_id` | UUID | FK → credit_analysis (the specific analysis being reviewed) |
| `reviewer_id` | str | Required — caller-supplied identity (see Reviewer Identity note below) |
| `reviewer_role` | str | Required — e.g., `ANALYST`, `MANAGER`, `COMPLIANCE` |
| `decision` | StrEnum | Required — `APPROVED \| REJECTED \| ESCALATED` |
| `justification` | str | Required — minimum 10 characters |
| `created_at` | datetime UTC | System-generated |

**Reviewer Identity — MVP limitation (documented explicitly):**  
The current X-API-Key authentication is a shared secret that does not identify individual reviewers. In MVP, `reviewer_id` and `reviewer_role` are **caller-supplied fields** — the system records them as provided but cannot cryptographically verify them. A single shared API key could submit reviews claiming any `reviewer_id`.  
**Architectural constraint (AD-14):** The auth layer is decoupled specifically to enable future JWT/OAuth2 without structural change. Post-MVP evolution: JWT tokens with individual user claims (`sub`, `role`) replace the caller-supplied fields — the domain entity interface does not change.  
**MVP mitigation:** Document this limitation in the API specification. Do not treat the shared X-API-Key as proof of reviewer identity.  

**Given** any required field is absent or `justification` is fewer than 10 characters  
**When** a `HumanReview` is constructed  
**Then** a `ValidationError` is raised naming the failing field  

**And** `HumanReview` is a `pydantic.BaseModel` in `domain/review.py` — no SQLAlchemy imports  
**And** `HumanReviewRepository` exposes only `save(review)` and `find_by_proposal_id(proposal_id)` — no update or delete  
**And** the SQLAlchemy model lives in `infrastructure/persistence/models/`  
**And** integration tests cover: save with all fields, find by proposal (multiple reviews), each missing required field, short justification

*Traceability: FR-16, BR-14, BR-15, AR-14 (AD-9), AD-14 (reviewer identity evolution)*

---

### Story 5.2: Submit Human Review Endpoint

As a **credit analyst**,
I want to record my review decision and justification for a proposal via `POST /proposals/{proposal_id}/reviews`,
So that my decision is permanently linked to the analysis and retrievable by any auditor.

**Acceptance Criteria:**

**Given** a valid `X-API-Key`, a `proposal_id` whose specified analysis is `COMPLETED`, and a request body with `analysis_id`, `reviewer_id`, `reviewer_role`, `decision`, and `justification`  
**When** `POST /proposals/{proposal_id}/reviews` is called  
**Then** the response is HTTP 201 with body `{"review_id": "<uuid>", "proposal_id": "...", "analysis_id": "...", "reviewer_role": "...", "decision": "...", "created_at": "..."}`  
**And** the `HumanReview` record is inserted with the `analysis_id` linking it to the specific analysis reviewed (INSERT-only, BR-15)  
**And** the original `credit_analysis` result is unchanged — the review is additive  
**And** an `audit_event` row is inserted with `event_type = HUMAN_REVIEW_SUBMITTED` (INSERT-only, AR-14)  

**Given** `analysis_id`, `reviewer_id`, `reviewer_role`, or `justification` is absent from the request body  
**When** `POST /proposals/{proposal_id}/reviews` is called  
**Then** the response is HTTP 422 with `VALIDATION_ERROR` naming the missing field  

**Given** `reviewer_role` contains a value outside `ANALYST | MANAGER | COMPLIANCE`  
**When** `POST /proposals/{proposal_id}/reviews` is called  
**Then** the response is HTTP 422 with `{"error": {"code": "VALIDATION_ERROR", "message": "reviewer_role must be one of ANALYST, MANAGER, COMPLIANCE", "trace_id": "..."}}`  

**Given** an `analysis_id` in the request body that does not belong to the `proposal_id` in the path  
**When** `POST /proposals/{proposal_id}/reviews` is called  
**Then** the response is HTTP 422 with `{"error": {"code": "ANALYSIS_PROPOSAL_MISMATCH", "message": "The analysis does not belong to this proposal", "trace_id": "..."}}`  

**Reviewer role — MVP limitation (consistent with Story 5.1):**  
`reviewer_role` is a caller-supplied field. The system records the value as provided but cannot verify it against a trusted identity source — the shared `X-API-Key` does not establish individual roles or authorization levels. Post-MVP evolution to JWT/OAuth2 (AD-14) will replace caller-supplied `reviewer_role` with verified role claims from the token.  

**Given** the proposal does not exist  
**When** `POST /proposals/{proposal_id}/reviews` is called  
**Then** the response is HTTP 404 with `PROPOSAL_NOT_FOUND`  

**Given** the specified analysis exists but its status is not yet `COMPLETED`  
**When** `POST /proposals/{proposal_id}/reviews` is called  
**Then** the response is HTTP 409 with `ANALYSIS_NOT_COMPLETED` — a review cannot be submitted before the system analysis is done  

**Atomicity:**  
`HumanReview` INSERT and `audit_event` INSERT (`event_type = HUMAN_REVIEW_SUBMITTED`) execute in a single database transaction. If either fails, both roll back — no partial records.  

**Concurrent and duplicate requests:**  
Multiple simultaneous requests from the same reviewer are allowed — each creates a distinct `review_id`. There is no uniqueness constraint on `(proposal_id, reviewer_id)`. This is intentional: a reviewer may revise their position by submitting a second review. The full history is preserved.  

**Preservation of automated decision:**  
Submitting a human review NEVER modifies `credit_analysis.decision_outcome` or any other analysis result column. The human decision is stored exclusively in `human_review.decision`. The automated and human decisions may differ — this is expected and auditable.  

**And** the `SubmitReviewUseCase` lives in `application/use_cases/record_review.py`  
**And** integration tests cover: success (verify both HumanReview row and audit_event row exist, analysis_id and reviewer_role correct), missing field (HTTP 422), invalid reviewer_role (HTTP 422), analysis_id not belonging to proposal (HTTP 422 ANALYSIS_PROPOSAL_MISMATCH), proposal not found (404), analysis not COMPLETED (409), two concurrent reviews by same reviewer (both succeed with distinct review_ids), automated decision unchanged after review

*Traceability: FR-16, BR-14, BR-15, NFR-07, AR-14 (AD-9)*

---

### Story 5.3: Query Review History Endpoint

As a **credit analyst** or **auditor**,
I want to retrieve all human reviews for a proposal in chronological order,
So that the complete decision trail — including multiple reviews by different reviewers — is available for audit.

**Acceptance Criteria:**

**Given** a `proposal_id` with one or more submitted reviews  
**When** `GET /proposals/{proposal_id}/reviews` is called with a valid `X-API-Key`  
**Then** the response is HTTP 200 with a list of reviews in `created_at` ascending order  
**And** each entry contains: `review_id`, `analysis_id`, `reviewer_id`, `decision`, `justification`, `created_at`  

**Given** a `proposal_id` with no reviews  
**When** `GET /proposals/{proposal_id}/reviews` is called  
**Then** the response is HTTP 200 with an empty `reviews` list — not 404  

**Given** a `proposal_id` that does not exist  
**When** `GET /proposals/{proposal_id}/reviews` is called  
**Then** the response is HTTP 404 with `PROPOSAL_NOT_FOUND`  

**Pagination:**  
Supports `?limit=` (default 50, max 200) and `?cursor=` (cursor encoding `created_at` + `review_id`) — proposals with many review cycles remain performant  

**Immutability guarantee:**  
Each entry in the list is an independent review record. The endpoint NEVER merges, overwrites, or deduplicates reviews. An analyst's second review appears as a separate entry, not a replacement of the first.  

**Ordering:** `created_at ASC, review_id ASC` — deterministic  

**And** the response schema (`ReviewHistoryResponse`) is a Pydantic model in `api/schemas/`  
**And** the use case `QueryReviewsUseCase` lives in `application/use_cases/query_reviews.py`  
**And** an integration test covers: proposal with one review, proposal with multiple reviews by the same reviewer (both present in history), proposal with no reviews (empty list), unknown proposal_id (404), pagination cursor returns correct second page

*Traceability: FR-16, BR-14, NFR-07*

---

## Epic 6: Infrastructure as Code & CI/CD

**Goal:** Toda a infraestrutura AWS é declarada em Terraform e provisionada exclusivamente por pipelines GitHub Actions com autenticação OIDC. Após o bootstrap inicial (manual, uma única vez), todas as mudanças de infraestrutura e deploy de aplicação passam por pipelines com aprovação manual em produção. Nenhuma Access Key permanente existe. O estado da infraestrutura é rastreável e recuperável.

**FRs:** Nenhuma FR de negócio diretamente (enabler de infraestrutura)
**NFRs:** NFR-09, NFR-10, NFR-01 (OIDC)
**ADs:** AD-18, AD-19, AD-20

---

### Story 6.1: Bootstrap — S3 State Bucket & OIDC Provider

Como **engenheiro de infraestrutura**,
Quero criar o S3 bucket de state do Terraform e o OIDC provider da AWS para GitHub Actions,
Para que toda infraestrutura subsequente possa ser gerenciada via Terraform com autenticação OIDC segura.

**Acceptance Criteria:**

**Given** um operador com credenciais AWS SSO temporárias de uma conta de destino (dev ou prod)
**When** ele executa `terraform apply` em `infra/bootstrap/`
**Then** é criado um S3 bucket com: versionamento habilitado, SSE-KMS, bloqueio total de acesso público, lifecycle rule para expirar versões antigas de state files após 90 dias
**And** é criado um AWS OIDC Identity Provider com provider URL `https://token.actions.githubusercontent.com` e audience `sts.amazonaws.com`
**And** todos os recursos têm tags `Project=financial-ai-agent`, `Environment=<dev|prod>`, `ManagedBy=terraform`
**And** os outputs incluem: `state_bucket_name`, `state_bucket_arn`, `oidc_provider_arn`
**And** o state do próprio bootstrap é migrado para o bucket S3 criado após o primeiro apply
**And** o bucket name e KMS key ARN são documentados no `infra/environments/<env>/backend-<env>.hcl`
**And** uma conta não autorizada não consegue acessar ou listar objetos no bucket

*Traceability: NFR-09, AR-19, AR-21 (AD-18, AD-20)*

---

### Story 6.2: Bootstrap — IAM Roles OIDC

Como **engenheiro de infraestrutura**,
Quero criar os três IAM roles com trust policies OIDC para os pipelines GitHub Actions,
Para que o CI/CD possa autenticar na AWS sem Access Keys permanentes.

**Acceptance Criteria:**

**Given** o `oidc_provider_arn` criado na Story 6.1 está disponível como variável Terraform
**When** o operador executa `terraform apply` em `infra/modules/iam/` (usando as mesmas credenciais AWS SSO temporárias)
**Then** são criados três IAM roles com trust policies restritas:

| Role | Trust condition | Permissões mínimas |
|---|---|---|
| `financial-ai-plan-role` | `token.actions.githubusercontent.com:sub = repo:<owner>/<repo>:pull_request` E `head_repo` == repositório base | Leitura de recursos AWS (ec2:Describe*, ecs:Describe*/List*, rds:Describe*, sqs:GetQueueAttributes, s3:GetObject + s3:ListBucket no state bucket, s3:PutObject + s3:DeleteObject em `*.tflock`) |
| `financial-ai-apply-role` | `token.actions.githubusercontent.com:sub = repo:<owner>/<repo>:environment:production` | Gerenciamento completo de todos os recursos AWS cobertos pelos módulos Terraform deste projeto |
| `financial-ai-deploy-role` | `token.actions.githubusercontent.com:sub = repo:<owner>/<repo>:ref:refs/heads/main` (job `build-and-push`) **ou** `repo:<owner>/<repo>:environment:production` (job `deploy`) | `ecr:GetAuthorizationToken`, `ecr:BatchCheckLayerAvailability`, `ecr:GetDownloadUrlForLayer`, `ecr:BatchGetImage`, `ecr:InitiateLayerUpload`, `ecr:UploadLayerPart`, `ecr:CompleteLayerUpload`, `ecr:PutImage` (ECR repos do projeto), `ecs:UpdateService`, `ecs:RegisterTaskDefinition`, `ecs:DescribeTaskDefinition`, `ecs:DescribeServices`, `s3:GetObject` + `s3:ListBucket` no state bucket |

**And** PRs de forks não recebem credenciais AWS: os jobs de infraestrutura do CI têm condição `if: github.event.pull_request.head.repo.full_name == github.repository` no YAML do workflow — o controle ocorre no pipeline, não no trust policy da IAM role (ver Story 6.7)
**And** os ARNs dos três roles são exportados como outputs do módulo
**And** após esta story, NENHUMA credencial AWS permanente precisa existir para futuras mudanças

*Traceability: NFR-09, NFR-10, AR-20, AR-21 (AD-19)*

---

### Story 6.3: Módulo Terraform — Networking

Como **engenheiro de infraestrutura**,
Quero declarar a rede VPC em Terraform,
Para que os serviços ECS e RDS tenham isolamento de rede adequado em dev e prod.

**Acceptance Criteria:**

**Given** o módulo `infra/modules/networking/` está declarado com `variables.tf`, `main.tf`, `outputs.tf`
**When** `terraform apply` é executado para o environment alvo
**Then** são criados: 1 VPC com CIDR configurável, 2 subnets públicas (ALB) e 2 subnets privadas (ECS + RDS) em 2 AZs, 1 Internet Gateway, 1 NAT Gateway em 1 AZ (single AZ para MVP), route tables corretas por subnet type
**And** são criados security groups: `alb-sg` (80/443 inbound de 0.0.0.0/0), `ecs-sg` (porta de aplicação inbound de `alb-sg`, all outbound), `rds-sg` (5432 inbound de `ecs-sg` apenas), `sqs-access-sg` (all outbound via HTTPS)
**And** os outputs incluem IDs de todos os recursos criados necessários pelos módulos downstream (compute, database)
**And** o custo estimado do NAT Gateway (~$33/mês por AZ) é documentado no `infra/environments/<env>/README.md`

*Traceability: NFR-09, AR-19 (AD-18)*

---

### Story 6.4: Módulo Terraform — Compute (ECS + ECR)

Como **engenheiro de infraestrutura**,
Quero declarar os serviços ECS Fargate e os repositórios ECR em Terraform,
Para que a aplicação possa ser deployada como containers gerenciados na AWS.

**Acceptance Criteria:**

**Given** os módulos `infra/modules/compute/` com `variables.tf`, `main.tf`, `outputs.tf`
**When** `terraform apply` é executado para o environment alvo
**Then** são criados: 1 ECS Cluster, 2 ECR repositories (`financial-ai-api`, `financial-ai-worker`) com lifecycle policy (retém últimas 10 imagens não-untagged), 2 ECS Task Definitions (API + Worker) com configuração de CPU/memory por variáveis, 2 ECS Services (API + Worker) com desired_count configurável por environment
**And** as task definitions referenciam secrets da aplicação (`DATABASE_URL`, `API_KEY`, `BEDROCK_MODEL_ID`) via `secrets[].valueFrom` apontando para AWS Secrets Manager ARNs — nunca como `environment[]` plaintext
**And** os log groups CloudWatch são referenciados por ARN (criados no módulo observability)
**And** 1 ALB com target group para o serviço API, health check em `GET /health`
**And** os outputs incluem: `api_service_name`, `worker_service_name`, `cluster_name`, `api_ecr_repository_url`, `worker_ecr_repository_url`, `api_task_definition_family`
**And** nenhuma imagem Docker é referenciada como `:latest` — o image tag vem de variável que o pipeline preenche com o commit SHA

*Traceability: NFR-09, NFR-10, AR-16, AR-19 (AD-18)*

---

### Story 6.5: Módulo Terraform — Data (RDS + SQS)

Como **engenheiro de infraestrutura**,
Quero declarar o banco de dados PostgreSQL e a fila SQS em Terraform,
Para que os dados da aplicação sejam persistidos e as mensagens de análise enfileiradas em infraestrutura AWS gerenciada.

**Acceptance Criteria:**

**Given** os módulos `infra/modules/database/` e `infra/modules/messaging/` com `variables.tf`, `main.tf`, `outputs.tf`
**When** `terraform apply` é executado para o environment alvo
**Then** é criado: 1 RDS PostgreSQL (versão configurável) com: automated backups habilitados (PITR com retention_period >= 7 dias para prod), `deletion_protection = true` em prod, `deletion_protection = false` em dev, `skip_final_snapshot = true` em dev, `skip_final_snapshot = false` em prod, subnet group usando as subnets privadas, security group `rds-sg`
**And** é criada: 1 SQS queue principal com visibility timeout e retention configuráveis, 1 SQS DLQ com `maxReceiveCount` configurável, redrive policy ligando queue ao DLQ
**And** nenhum S3 bucket para armazenamento de documentos (FR-17) é provisionado nesta story — deferred per AD-18 rule 4
**And** os outputs incluem: `db_endpoint`, `db_name`, `sqs_queue_url`, `sqs_queue_arn`, `dlq_url`, `dlq_arn`
**And** um snapshot RDS manual pode ser criado sob demanda via `aws rds create-db-snapshot` (documentado em RUNBOOK.md) — não automaticamente em cada deploy

*Traceability: NFR-09, AR-19 (AD-18)*

---

### Story 6.6: Módulo Terraform — Observability

Como **engenheiro de infraestrutura**,
Quero declarar os recursos de observabilidade AWS em Terraform,
Para que logs, métricas e alertas sejam provisionados de forma consistente em dev e prod.

**Acceptance Criteria:**

**Given** o módulo `infra/modules/observability/` com `variables.tf`, `main.tf`, `outputs.tf`
**When** `terraform apply` é executado para o environment alvo
**Then** são criados: CloudWatch Log Groups `/financial-ai/api` e `/financial-ai/worker` com retention_in_days configurável (7 dias dev, 30 dias prod), CloudWatch Metric Alarms: DLQ depth > 0 (SNS topic alerta — subscription manual), ECS API CPU > 80%, RDS CPU > 80%, 1 CloudWatch Dashboard com widgets para: SQS queue depth, DLQ depth, ECS API/Worker CPU e memory, RDS connections, Bedrock token usage (custom metric)
**And** é criado 1 AWS Budget com limite configurável por variável e ação `ALERT` — apenas alertas por email, nunca ação de terminar recursos
**And** os ARNs dos Log Groups são exportados como outputs para referência pelo módulo compute
**And** a billing alert do Budget envia notificação quando o custo mensal projetado excede o threshold configurado

*Traceability: NFR-09, NFR-04, NFR-08, AR-19 (AD-18)*

---

### Story 6.7: Pipeline CI — Python + Terraform Validation

Como **desenvolvedor**,
Quero que cada PR execute automaticamente validações de código Python e planejamento Terraform,
Para que problemas de sintaxe, teste e configuração de infraestrutura sejam detectados antes do merge.

**Acceptance Criteria:**

**Given** o arquivo `.github/workflows/ci.yml` existe no repositório
**When** um PR é aberto ou atualizado no repositório (mesmo repositório, não fork)
**Then** o pipeline executa, em paralelo quando possível: (a) job `python-validate`: instala dependências via `uv sync`, executa `ruff check` e `pytest tests/unit/` — falha o pipeline se algum teste falhar; (b) job `terraform-check`: executa `terraform fmt -check -recursive` e `terraform validate` para cada módulo modificado no PR; (c) job `terraform-plan`: assume `financial-ai-plan-role` via OIDC, executa `terraform plan` para o environment `dev`, faz upload do plan output como artifact do workflow
**And** quando o PR vem de um repositório fork (`github.event.pull_request.head.repo.full_name != github.repository`), o pipeline executa **apenas** o job `python-validate` — sem OIDC, sem AWS credentials
**And** o `terraform plan` job **não** executa em PRs de forks
**And** o workflow usa `permissions: id-token: write` e `contents: read` apenas nos jobs que precisam de OIDC
**And** o tempo total do pipeline para um PR típico é documentado no CI log

*Traceability: NFR-10, AR-20 (AD-19)*

---

### Story 6.8: Pipeline CD — Docker Build, ECR Push & ECS Deploy

Como **engenheiro de infraestrutura**,
Quero pipelines de deploy independentes para API e Worker que constroem, publicam e deployam containers com aprovação manual em produção,
Para que cada serviço possa ser deployado independentemente com rastreabilidade por commit SHA e rollback preciso.

**Acceptance Criteria:**

**Given** os arquivos `.github/workflows/cd-api.yml` e `.github/workflows/cd-worker.yml` existem no repositório
**When** o pipeline CD é disparado (trigger configurável: push para main, ou dispatch manual)
**Then** para cada pipeline (API e Worker):

**Job `build-and-push`:**
- A imagem Docker é construída com `docker build` usando o Dockerfile correspondente
- O image tag é `<ECR_REPO_URL>:<git_rev_parse_short_HEAD>` — nunca `:latest`
- A imagem é publicada no ECR após autenticação via OIDC com `financial-ai-deploy-role` (trust condition `ref:refs/heads/main` — não requer environment `production`)
- O digest SHA da imagem publicada é salvo como output do job

**Job `deploy` (depende de `build-and-push`, requer ambiente `production`):**
- Aguarda aprovação manual no GitHub environment `production` antes de executar qualquer ação
- Registra nova Task Definition usando o image digest SHA do job anterior
- Captura o ARN explícito da nova Task Definition (ex: `arn:aws:ecs:region:account:task-definition/financial-ai-api:42`) e o salva como output do job
- Executa `aws ecs update-service --cluster <cluster> --service <service> --task-definition <ARN_EXPLÍCITO>` — nunca com family:LATEST
- Aguarda a estabilização do serviço (`aws ecs wait services-stable`) com timeout configurável
- Salva o ARN da Task Definition anterior (antes do deploy) como output do job para referência de rollback

**And** o rollback para a versão anterior é realizado com: `aws ecs update-service --task-definition <PREV_ARN>` (documentado em RUNBOOK.md com o ARN disponível nos logs do pipeline)
**And** os dois pipelines (cd-api e cd-worker) são independentes e podem ser disparados sem afetar um ao outro

*Traceability: NFR-10, AR-16, AR-20 (AD-19)*

---

### Story 6.9: Runbook de Rollback & Recuperação

Como **engenheiro de operações**,
Quero um runbook documentando os procedimentos de rollback e recuperação de infraestrutura,
Para que qualquer membro da equipe possa executar uma recuperação com segurança e sem improviso.

**Acceptance Criteria:**

**Given** o arquivo `docs/RUNBOOK.md` existe no repositório
**When** um engenheiro acessa o runbook
**Then** o documento cobre obrigatoriamente as seguintes seções:

**1. Bootstrap Procedure:**
- Pré-requisitos (AWS SSO, Terraform >= 1.10, permissões necessárias)
- Sequência exata: Story 6.1 (`infra/bootstrap/`) → Story 6.2 (`infra/modules/iam/`) → verificação dos outputs → workflow CI/CD funcional
- Como verificar que o OIDC provider está configurado corretamente

**2. ECS Application Rollback:**
- Como identificar o ARN da Task Definition anterior nos logs do pipeline CD
- Comando exato: `aws ecs update-service --cluster <cluster> --service <service> --task-definition <PREV_ARN> --region <region>`
- Como verificar que o rollback foi concluído (`aws ecs wait services-stable`)

**3. RDS Point-in-Time Recovery:**
- Quando usar PITR (corrupção de dados, migração com falha)
- Comando de restore: `aws rds restore-db-instance-to-point-in-time`
- Como criar snapshot manual antes de migrações destrutivas: `aws rds create-db-snapshot`
- Estimativa de tempo de recovery (documentar para cada environment)

**4. Terraform State Recovery:**
- Como listar versões de state: `aws s3api list-object-versions --bucket <bucket> --prefix <path>`
- Como restaurar uma versão específica: `aws s3api get-object --bucket <bucket> --key <path> --version-id <id> terraform.tfstate`
- Quando usar `terraform import` vs restaurar state

**5. Disaster Recovery:**
- Procedimento para reconstrução completa do environment a partir do zero
- Ordem de apply dos módulos: bootstrap → networking → iam → observability → database/messaging → compute

**And** cada seção inclui o comando exato com placeholders claramente identificados (`<cluster>`, `<region>`, etc.)
**And** o runbook não contém credenciais, ARNs reais ou dados sensíveis — apenas templates de comandos
**And** o runbook menciona que Terraform `destroy` **nunca é executado em prod** — reconciliar via `apply`

*Traceability: NFR-09, NFR-10, AD-18, AD-19, AD-20*

