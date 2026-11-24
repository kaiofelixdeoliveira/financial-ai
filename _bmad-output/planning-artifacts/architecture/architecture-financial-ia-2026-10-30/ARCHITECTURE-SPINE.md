---
name: Financial AI Agent
type: architecture-spine
purpose: build-substrate
altitude: feature
paradigm: hexagonal
scope: Full system — API, Worker, Domain, Infrastructure, AI integration
status: final
created: 2026-10-30
updated: 2026-10-30
binds: [FR-01..FR-20, NFR-01..NFR-10, BR-01..BR-18]
sources:
  - _bmad-output/planning-artifacts/prds/prd-financial-ia-2026-10-30/prd.md
  - _bmad-output/planning-artifacts/prds/prd-financial-ia-2026-10-30/addendum.md
companions: []
---

# Architecture Spine — Financial AI Agent

## Design Paradigm

**Modular Monolith with Hexagonal Architecture (Ports & Adapters), Python.**

Outer layers depend on inner; inner layers have zero knowledge of outer. The domain is the stable core; infrastructure adapters are replaceable. Every cross-boundary call goes through a port (Python `Protocol` or `ABC`). Two independent deployable units share the same source tree: `api` (FastAPI) and `worker` (SQS consumer), each packaged as a separate Docker image.

```mermaid
graph TD
    subgraph api["api — primary adapter (HTTP)"]
        A1[FastAPI Routers]
        A2[Auth Middleware]
        A3[Outbox Relay Task]
    end
    subgraph worker["worker — primary adapter (SQS consumer)"]
        W1[SQS Listener]
        W2[AnalysisJobCoordinator]
    end
    subgraph application["application — use cases + ports"]
        AP1[Use Cases]
        AP2[Outbound Ports / Protocols]
    end
    subgraph domain["domain — entities + rules"]
        D1[Pydantic Domain Models]
        D2[DecisionEngine]
        D3[Calculators]
    end
    subgraph infra["infrastructure — secondary adapters"]
        I1[SQLAlchemy Repositories]
        I2[SQS Publisher / Outbox]
        I3[LangGraph Agent + Tools]
        I4[AuditAdapter]
    end

    api --> application
    worker --> application
    application --> domain
    infra --> application
```

Dependency rule: `api` → `application` → `domain` ← `infrastructure` → `application`. No arrow ever points from `application` or `domain` toward `infrastructure`.

---

## Invariants & Rules

### AD-1 — Hexagonal Dependency Direction

- **Binds:** all packages
- **Prevents:** domain or application importing SQLAlchemy, boto3, LangGraph, or any infrastructure type
- **Rule:** `domain` and `application` packages declare zero imports from `infrastructure`, `api`, or `worker`. All outbound calls from `application` go through `Protocol` abstractions defined in `application/ports/outbound.py`; `infrastructure` provides the concrete implementations.

---

### AD-2 — Two Independent Deployable Units

- **Binds:** deployment, scaling, FR-04, NFR-03
- **Prevents:** API and Worker forced to scale together; HTTP request path blocking or coupling to analysis execution
- **Rule:** `api/main.py` and `worker/main.py` are two distinct entry points packaged as two Docker images from the same source tree (`Dockerfile.api`, `Dockerfile.worker`). They share `domain`, `application`, and `infrastructure` as in-project packages. Neither entry point imports the other's `main.py` or its container-specific modules. Deployed as two ECS Fargate services.

---

### AD-3 — Package Structure

- **Binds:** all source organisation, FR-01..FR-20
- **Prevents:** domain logic in routers or listeners; infrastructure leaking into domain; two contributors placing the same concept in incompatible locations
- **Rule:** Six named packages with fixed responsibility boundaries — `domain`, `application`, `infrastructure`, `api`, `worker`, `tests` — as in Structural Seed. A module belongs in the innermost package that needs it and must never import from a package further out.

---

### AD-4 — Transactional Outbox Pattern

- **Binds:** FR-03, FR-04, NFR-02, BR-03
- **Prevents:** SQS message published without a durable database record; PENDING record stranded forever if the process crashes between DB write and SQS publish
- **Rule:**
  1. The **API use case** opens one SQLAlchemy transaction that writes `CreditProposal` (status `PENDING`), `CreditAnalysis` (status `PENDING`), and one `OutboxEvent` row — all three committed atomically.
  2. A background **Outbox Relay** coroutine (running inside the API process via FastAPI's `lifespan`) polls `OutboxEvent WHERE status = 'PENDING'` using `SELECT FOR UPDATE SKIP LOCKED`, publishes to SQS via boto3, then `UPDATE OutboxEvent SET status = 'PUBLISHED'`.
  3. The `OutboxEvent` payload contains only `{ analysisId, proposalId }` — no financial data.
  4. If the relay crashes before marking published, the event is redelivered on next poll; idempotency (AD-6) absorbs the duplicate.

```mermaid
sequenceDiagram
    participant Client
    participant API
    participant DB as PostgreSQL
    participant Relay as Outbox Relay
    participant SQS as Amazon SQS
    participant Worker

    Client->>API: POST /proposals
    API->>DB: BEGIN — INSERT proposal, analysis(PENDING), outbox_event(PENDING) — COMMIT
    API-->>Client: 202 Accepted { analysisId }
    Relay->>DB: SELECT outbox_event FOR UPDATE SKIP LOCKED
    Relay->>SQS: SendMessage { analysisId, proposalId }
    Relay->>DB: UPDATE outbox_event SET status='PUBLISHED'
    SQS-->>Worker: ReceiveMessage
    Worker->>DB: UPDATE analysis SET status='PROCESSING' WHERE status='PENDING'
    Worker->>Worker: Execute analysis
    Worker->>DB: BEGIN — UPDATE analysis(COMPLETED) + INSERT audit_events — COMMIT
    Worker->>SQS: DeleteMessage
```

---

### AD-5 — Idempotency at Worker Entry

- **Binds:** FR-04, BR-03, NFR-02
- **Prevents:** duplicate analyses from SQS redelivery (visibility timeout expiry, Outbox relay republish)
- **Rule:** The Worker's first DB operation is a conditional `UPDATE credit_analysis SET status = 'PROCESSING' WHERE analysis_id = :id AND status = 'PENDING'`. If zero rows are updated (status is already `PROCESSING`, `COMPLETED`, or `FAILED`), the Worker deletes the SQS message and exits — no analysis runs. Only a successful single-row update proceeds.

---

### AD-6 — LLM Authority Boundary

- **Binds:** FR-10, FR-11, BR-08, BR-09, NFR-06
- **Prevents:** LangGraph output setting or overriding the eligibility outcome
- **Rule:** The LangGraph graph returns a typed `AgentResult(findings: list[AgentFinding], recommendation: str)`. The `DecisionEngine` — a pure Python class with no LangGraph or boto3 dependency — receives the proposal data and calculator outputs, applies BR-06 thresholds, and returns `CreditDecision`. The `decision_outcome` field on `CreditAnalysis` is set **exclusively** by `DecisionEngine`. No code path connects `AgentResult` directly to `decision_outcome`.

---

### AD-7 — Financial Calculation Rule

- **Binds:** FR-05, FR-06, BR-04, BR-05, BR-17, NFR-06
- **Prevents:** floating-point errors, hallucinated values, LangGraph re-computation of financial figures
- **Rule:** `InstallmentCalculator` and `DebtRatioCalculator` are pure Python classes in `domain/calculator.py` using Python's `Decimal` with `ROUND_HALF_EVEN`. LangGraph tool functions delegate immediately to these classes; no arithmetic lives in the tool function body. Calculator outputs are persisted as independent fields; agent findings never reference a number produced by the LLM.

---

### AD-8 — Analysis State Machine

- **Binds:** FR-03, FR-04, FR-12, NFR-02
- **Prevents:** race conditions between concurrent Workers; API writing analysis state
- **Rule:** `CreditAnalysis.status` follows `PENDING → PROCESSING → COMPLETED | FAILED`. The API is the sole writer of `PENDING`. The Worker is the sole writer of `PROCESSING`, `COMPLETED`, and `FAILED`. State transitions use conditional `UPDATE … WHERE status = '{expected}'`; a zero-row result means another Worker already claimed it (AD-5).

```mermaid
stateDiagram-v2
    [*] --> PENDING : API (transaction with OutboxEvent)
    PENDING --> PROCESSING : Worker conditional UPDATE
    PROCESSING --> COMPLETED : DecisionEngine result persisted
    PROCESSING --> FAILED : Unrecoverable error or DLQ threshold
    COMPLETED --> [*]
    FAILED --> [*]
```

---

### AD-9 — Audit Immutability

- **Binds:** FR-15, BR-13, BR-15, NFR-07
- **Prevents:** audit trail tampering; retroactive result modification
- **Rule:**
  - `audit_event` table: INSERT-only. No UPDATE or DELETE operations are ever issued against it.
  - `credit_analysis` result columns (`decision_outcome`, `agent_findings`, `calculation_results`) are written once on the `PROCESSING → COMPLETED` transition and never updated.
  - `human_review` records are additive: each review is a new INSERT; no row is modified after insert.

---

### AD-10 — Policy Versioning Contract

- **Binds:** FR-07, BR-06, BR-08, BR-09, NFR-07
- **Prevents:** retroactive policy changes affecting historical analyses
- **Rule:** `CreditPolicy` rows are immutable after creation. A new policy version = a new row with a new `version_code`. Active policy at execution time = row where `effective_from ≤ NOW() < effective_to` (or `effective_to IS NULL`). `GetCreditPolicyTool` records `version_code` into `AgentExecution.policy_version_code`. No `UPDATE` is ever issued against a `credit_policy` row.

---

### AD-11 — LangGraph Tool Boundary

- **Binds:** FR-09, BR-10, NFR-01
- **Prevents:** agent invoking arbitrary code; bypassing calculators; unbounded tool execution
- **Rule:** The LangGraph `StateGraph` is constructed with exactly three `@tool`-decorated functions bound at graph creation time: `calculate_installment`, `analyze_debt_ratio`, `get_credit_policy`. No tool is added or removed at runtime. Each tool function validates inputs with Pydantic, delegates to a calculator or repository, and returns a typed `dict`. Maximum recursion steps is set via `graph.compile(recursion_limit=20)`.

---

### AD-12 — LangGraph Checkpointer Isolation

- **Binds:** FR-08, FR-15, NFR-05, NFR-07
- **Prevents:** LangGraph internal state leaking into business queries; business tables polluted by agent execution internals
- **Rule:** The LangGraph `PostgresSaver` checkpointer uses the same PostgreSQL instance but a **dedicated schema** (`langgraph`). No business use case, repository, or audit query touches `langgraph.*` tables. After the graph completes, the `AnalysisJobCoordinator` extracts `AgentResult` from the final graph state and writes exclusively to business tables. LangGraph checkpoint data is operational/debugging data, not the source of truth for any business query.

---

### AD-13 — Bedrock via LangGraph (No Direct SDK in Domain/Application)

- **Binds:** FR-08, NFR-05
- **Prevents:** boto3 Bedrock calls leaking into application or domain; LLM provider lock-in
- **Rule:** All LLM interaction goes through the LangGraph graph in `infrastructure/ai/`. No module in `domain` or `application` imports `boto3`, `langchain_aws`, or any Bedrock-specific type. Model selection (model ID, region) is configured via environment variables read exclusively in `infrastructure/ai/bedrock_config.py`.

---

### AD-14 — Auth Decoupling

- **Binds:** FR-01..FR-16, NFR-01
- **Prevents:** auth logic entangled with use cases; auth mechanism change requiring domain edits
- **Rule:** `X-API-Key` validation is enforced in a single FastAPI `HTTPBearer`-style dependency or middleware registered in `api/middleware/auth.py`. No use case or domain class receives or inspects an API key. The middleware is the single enforcement point for all routes.

---

### AD-15 — Worker DB Commit Before SQS Delete

- **Binds:** FR-04, FR-15, NFR-02
- **Prevents:** SQS message deleted before result is durably persisted; committed result missing its audit record
- **Rule:** The Worker opens one SQLAlchemy transaction that writes `CreditAnalysis` (terminal state + results) and all `AuditEvent` rows atomically. The boto3 `delete_message` call happens **only after** this transaction commits. On transaction failure, the message remains in SQS; AD-5 handles deduplication on redelivery.

---

### AD-16 — Pydantic Domain Models

- **Binds:** all domain entities, all API schemas, FR-01..FR-16
- **Prevents:** SQLAlchemy ORM models leaking into domain logic; validation rules scattered across layers
- **Rule:** `domain/` uses only Pydantic `BaseModel` (v2) for entities and value objects — zero SQLAlchemy imports. `infrastructure/persistence/` defines SQLAlchemy `DeclarativeBase` models separately; mappers convert between them. API request/response schemas are separate Pydantic models in `api/schemas/`, never the domain models directly.

---

### AD-17 — Async Concurrency Model

- **Binds:** NFR-03, NFR-04
- **Prevents:** blocking the FastAPI event loop with sync I/O; thread pool exhaustion from uncapped concurrent AWS calls; silent concurrency errors from mixed sync/async SQLAlchemy sessions
- **Rule:**
  1. `api/` and `worker/` use `asyncio`; all route handlers and Worker entry points are `async def`.
  2. SQLAlchemy sessions use the asyncio extension (`AsyncSession`, `create_async_engine`).
  3. boto3 SQS calls are dispatched with `await asyncio.to_thread(client.method, ...)`. `asyncio.to_thread` is the canonical Python 3.12+ idiom for offloading sync calls to the default `ThreadPoolExecutor`; no direct `run_in_executor` calls in application code.
  4. boto3 **clients** (not `Session` objects) are module-level singletons, created once at startup and reused across threads. boto3 clients are thread-safe; `boto3.Session` is not and must never be shared across coroutines.
  5. Concurrent LangGraph invocations are capped by an `asyncio.Semaphore` (default: 5) held in `AnalysisJobCoordinator`. `graph.ainvoke()` uses langchain-aws's default `ainvoke` implementation, which wraps the synchronous Bedrock call in a thread pool — each invocation occupies one thread for the duration of the LLM call. The semaphore prevents thread pool exhaustion when multiple SQS messages are consumed in parallel.
  6. The `ThreadPoolExecutor` max workers is set explicitly at app startup (default: `min(32, cpu_count + 4)` per Python stdlib); the semaphore in rule 5 acts as the effective concurrency ceiling for Bedrock calls.
  7. `aioboto3` is **not** used in MVP. Reassess only if load testing identifies SQS throughput as a bottleneck.

> **Note on `ChatBedrock.ainvoke`:** As of langchain-aws 1.x, `ChatBedrock` inherits LangChain's default `ainvoke`, which runs the synchronous `invoke()` in a thread pool. There is no native async Bedrock client underneath. `ChatBedrockConverse` (newer API) follows the same pattern. The semaphore in rule 5 is the mitigation.

---

### AD-18 — Terraform-Only Infrastructure Provisioning

- **Binds:** todos os recursos AWS; NFR-09; AR-16
- **Prevents:** criação manual de recursos em produção; drift de configuração entre ambientes; reprovisioning não rastreável
- **Rule:**
  1. Todo recurso AWS de produção é declarado em módulos Terraform organizados por responsabilidade: `bootstrap`, `networking`, `compute`, `database`, `messaging`, `iam`, `observability`.
  2. Nenhum recurso AWS é criado em produção fora de um `terraform apply` autorizado pelo pipeline.
  3. O módulo `infra/bootstrap/` é a única exceção: executado manualmente uma única vez por um operador autorizado usando credenciais temporárias AWS SSO. Após o bootstrap, todas as mudanças de infraestrutura passam pelo pipeline de CI/CD.
  4. Recursos de funcionalidades futuras não são provisionados até que a story que os demanda seja implementada.
  5. O desenvolvimento local (docker-compose + LocalStack) funciona sem qualquer `terraform apply`.

---

### AD-19 — OIDC-Based GitHub Actions Authentication

- **Binds:** workflows CI/CD; NFR-01; NFR-10
- **Prevents:** Access Keys permanentes em segredos do GitHub; comprometimento de credenciais por exposição de secrets; exfiltração de credenciais via PRs de forks
- **Rule:**
  1. GitHub Actions autentica na AWS exclusivamente via OIDC (`aws-actions/configure-aws-credentials`). Nenhuma Access Key permanente é armazenada como GitHub Secret.
  2. Três IAM roles com permissões mínimas distintas, trust policy restrita:

  | Role | Permissões | Condição de trust |
  |---|---|---|
  | `plan-role` | Leitura de recursos AWS + S3 state get/list + S3 lockfile put/delete | `repo:owner/repo:pull_request` (mesmo repositório) |
  | `apply-role` | Gerenciamento completo de infraestrutura | `repo:owner/repo:environment:production` |
  | `deploy-role` | Ações de push ECR (repos autorizados) + `ecs:UpdateService` + `ecs:RegisterTaskDefinition` + `ecs:DescribeTaskDefinition` + `ecs:DescribeServices` + S3 state read | `repo:owner/repo:ref:refs/heads/main` (job `build-and-push`) **ou** `repo:owner/repo:environment:production` (job `deploy`) |

  3. PRs de forks não recebem credenciais AWS: os jobs de infraestrutura têm condição `if: github.event.pull_request.head.repo.full_name == github.repository` no YAML do workflow. A IAM trust policy não é o mecanismo de proteção contra forks — o controle ocorre no pipeline.
  4. O bootstrap inicial (stories 6.1 e 6.2) usa AWS SSO com credenciais temporárias. Após o bootstrap, nenhuma credencial permanente é usada.

---

### AD-20 — Remote Terraform State with S3 Native Locking

- **Binds:** gerenciamento de state Terraform; NFR-09
- **Prevents:** corrupção de state por applies concorrentes; perda de state; acesso não autorizado; versionamento acidental de state no Git
- **Rule:**
  1. Terraform >= 1.10. Backend S3 com `use_lockfile = true` — locking nativo S3 sem DynamoDB.
  2. O bucket de state possui: versionamento habilitado, SSE-KMS, bloqueio total de acesso público.
  3. Dev e prod possuem buckets de state isolados em paths separados.
  4. O state é tratado como dado sensível. Nunca commitado no Git — coberto por `.gitignore`.
  5. Recuperação de state via `aws s3api get-object --version-id <id>` usando S3 Versioning. Procedimento documentado em `docs/RUNBOOK.md`.
  6. Permissões do `plan-role` para o S3 state: `s3:GetObject`, `s3:ListBucket` (leitura do state); `s3:PutObject`, `s3:DeleteObject` restrito a objetos `*.tflock` (locking — obrigatório em `terraform plan`). O plan-role não escreve state files.

---

## Consistency Conventions

| Concern | Convention |
|---|---|
| **Entity IDs** | UUID v4, generated by the application layer; stored as `UUID` column in PostgreSQL |
| **Timestamps** | `datetime` (UTC, `timezone.utc`) in Python; `TIMESTAMPTZ` in PostgreSQL; ISO-8601 in API responses |
| **Monetary values** | `Decimal` in Python; `NUMERIC(19,4)` in PostgreSQL; serialised as `string` in JSON to preserve precision |
| **Interest rate format** | Monthly decimal: `Decimal("0.02")` = 2%/month; validated at API boundary via Pydantic `Field(gt=0, lt=1)` |
| **Currency** | BRL implicit throughout MVP; no multi-currency support |
| **Domain model naming** | `snake_case` fields, `PascalCase` class names; SQLAlchemy column names mirror domain field names |
| **Port naming** | Outbound ports: `*Repository`, `*Publisher` Protocol classes in `application/ports/outbound.py` |
| **Event naming** | Past tense, `snake_case`: `proposal_registered`, `analysis_completed`, `human_review_recorded` |
| **Error shape** | `{ "error": { "code": "SCREAMING_SNAKE", "message": "…", "trace_id": "…" } }` on all 4xx/5xx |
| **Structured logging** | JSON via `structlog`; mandatory fields: `trace_id`, `analysis_id` (when in context), `level`, `event` |
| **Config** | All environment-specific values via environment variables; no secrets in code; loaded via `pydantic-settings` `BaseSettings` |
| **Package root** | `financial_ai` |
| **OpenTelemetry** | Traces and metrics exported via OTLP; `trace_id` propagated through all async boundaries |

---

## Stack

> Versions verified against web sources at spine authoring (2026-10-30). Pin exact patch in `pyproject.toml` after confirming on PyPI.

| Name | Version |
|---|---|
| Python | 3.12+ |
| FastAPI | 0.120.x |
| Pydantic | v2 (2.12.x) |
| pydantic-settings | 2.x |
| SQLAlchemy | 2.0.x (asyncio extension) |
| Alembic | 1.13+ |
| asyncpg | latest (async PostgreSQL driver) |
| LangGraph | 1.2.x |
| langgraph-checkpoint-postgres | 3.0.x |
| langchain-aws | latest (Bedrock integration for LangGraph) |
| boto3 | latest (SQS, S3) |
| OpenTelemetry Python SDK | 1.x |
| structlog | latest |
| pytest | latest |
| pytest-asyncio | latest |
| testcontainers | latest (PostgreSQL + LocalStack for SQS) |
| uv | (package manager — not a runtime dependency) |
| Docker | multi-stage builds |
| ECS Fargate | (deployment platform) |
| Terraform | >= 1.10 |
| GitHub Actions | (CI/CD platform) |
| Amazon ECR | (container registry) |

---

## Structural Seed

```text
financial-ai-agent/
  pyproject.toml              # uv; single project, two entry points (api, worker)
  Dockerfile.api              # multi-stage; entry: uvicorn financial_ai.api.main:app
  Dockerfile.worker           # multi-stage; entry: python -m financial_ai.worker.main
  docker-compose.yml          # local dev: postgres, localstack (SQS), api, worker
  alembic/                    # DB migrations (business schema only)
  src/
    financial_ai/
      domain/
        proposal.py           # CreditProposal, ProposalStatus
        analysis.py           # CreditAnalysis, AnalysisStatus, AgentFinding, CreditDecision
        policy.py             # CreditPolicy
        calculator.py         # InstallmentCalculator, DebtRatioCalculator (pure Decimal, no deps)
        engine.py             # DecisionEngine (pure Python, zero AI/infra imports)
        audit.py              # AuditEvent
        review.py             # HumanReview
      application/
        ports/
          outbound.py         # ProposalRepository, AnalysisRepository, PolicyRepository,
                              #   MessagePublisher, AuditRepository (Protocol ABCs)
        use_cases/
          register_proposal.py
          request_analysis.py
          query_analysis.py
          record_review.py
      infrastructure/
        persistence/
          models.py           # SQLAlchemy DeclarativeBase models
          repositories.py     # Concrete repository implementations
          outbox.py           # OutboxEvent model + relay coroutine
          session.py          # async_engine, AsyncSession factory
        messaging/
          sqs_publisher.py    # SQS publish via boto3 run_in_executor
          sqs_listener.py     # SQS long-poll (Worker-side)
        ai/
          graph.py            # LangGraph StateGraph definition
          tools.py            # calculate_installment, analyze_debt_ratio, get_credit_policy
          bedrock_config.py   # LangGraph ChatBedrock config from env vars
          checkpointer.py     # PostgresSaver setup (langgraph schema)
        audit/
          adapter.py          # insert-only AuditEvent writes
      api/
        routers/
          proposals.py
          analyses.py
          reviews.py
        schemas/              # Pydantic request/response models (separate from domain)
        middleware/
          auth.py             # X-API-Key FastAPI dependency
        main.py               # FastAPI app + lifespan (DB engine, outbox relay task)
      worker/
        coordinator.py        # AnalysisJobCoordinator (calls use cases + LangGraph)
        main.py               # asyncio entry point, SQS long-poll loop
  tests/
    unit/                     # domain, calculators, DecisionEngine, use cases (mocked ports)
    integration/              # Testcontainers PostgreSQL + LocalStack; full repo + SQS tests
    e2e/                      # Full analysis flow against local stack
  infra/
    bootstrap/                # bootstrap único: S3 state bucket + OIDC provider (apply manual)
    modules/
      networking/             # VPC, subnets, SGs, NAT Gateway, route tables
      compute/                # ECS Fargate services, ECR repos, ALB, task definitions
      database/               # RDS PostgreSQL, KMS, backup config
      messaging/              # SQS queue, DLQ
      iam/                    # IAM roles GitHub Actions (plan-role, apply-role, deploy-role)
      observability/          # CloudWatch log groups, alarms, dashboard, AWS Budget
    environments/
      dev/                    # dev.tfvars, backend-dev.hcl
      prod/                   # prod.tfvars, backend-prod.hcl
  .github/
    workflows/
      ci.yml                  # Python lint + pytest + terraform fmt/validate/plan (PRs, same-repo)
      cd-api.yml              # Docker build → ECR push → ECS API deploy (manual approval)
      cd-worker.yml           # Docker build → ECR push → ECS Worker deploy (manual approval)
  docs/
    RUNBOOK.md                # rollback, disaster recovery, bootstrap procedures
```

### System Context

```mermaid
graph LR
    Client((Client))
    API[API Container\nFastAPI + Outbox Relay]
    Worker[Worker Container\nSQS Consumer]
    SQS[(Amazon SQS)]
    DB[(PostgreSQL\nRDS / local)]
    Bedrock[(Amazon Bedrock\nClaude)]
    S3[(Amazon S3\nfuture: documents)]
    ECR[(Amazon ECR\ncontainer registry)]
    GHACTIONS[GitHub Actions\nCI/CD pipeline]

    Client -->|REST HTTP| API
    API -->|R/W + OutboxEvent| DB
    API -->|Outbox Relay| SQS
    SQS -->|Long-poll| Worker
    Worker -->|R/W| DB
    Worker -->|LangGraph| Bedrock
    GHACTIONS -->|push images OIDC| ECR
    GHACTIONS -->|update-service OIDC| API
    GHACTIONS -->|update-service OIDC| Worker
    ECR -->|pull on start| API
    ECR -->|pull on start| Worker
```

---

## Capability → Architecture Map

| Capability | Lives in | Governed by |
|---|---|---|
| FR-01 Register proposal | `api/routers` → `application/use_cases` → `infrastructure/persistence` | AD-3, AD-8, AD-4 |
| FR-03/04 Request + async processing | API writes OutboxEvent; Relay publishes; Worker consumes | AD-4, AD-5, AD-8 |
| FR-05 Installment calculation | `domain/calculator.InstallmentCalculator` | AD-7 |
| FR-06 Debt ratio calculation | `domain/calculator.DebtRatioCalculator` | AD-7 |
| FR-07 Policy query | `infrastructure/ai/tools.get_credit_policy` → `infrastructure/persistence` | AD-10, AD-11 |
| FR-08/09 Bedrock + tool calling | `infrastructure/ai/graph.py` + `tools.py` | AD-11, AD-13 |
| FR-10 Structured agent output | LangGraph `AgentResult` extracted by coordinator | AD-6 |
| FR-11 Decision Engine | `domain/engine.DecisionEngine` | AD-6 |
| FR-12 Query analysis status | `api/routers` → `application/use_cases` → `infrastructure/persistence` | AD-3 |
| FR-13/14 Risk findings + history | `infrastructure/persistence` | AD-9 |
| FR-15 Audit trail | `infrastructure/audit/adapter.py` | AD-9, AD-15 |
| FR-16 Human review | `api/routers` → `application/use_cases` → `infrastructure/persistence` | AD-9 |
| Auth | `api/middleware/auth.py` | AD-14 |
| Policy versioning | `infrastructure/persistence` + `domain/policy.py` | AD-10 |
| LangGraph state | `infrastructure/ai/checkpointer.py` (langgraph schema) | AD-12 |
| Observability | OpenTelemetry SDK; `structlog` JSON; trace_id propagated | Conventions |

---

## Deferred

| Decision | Reason it can wait |
|---|---|
| Bedrock model ID (Claude version/ARN) | Configured via env var; no structural impact |
| SQS queue parameters (visibility timeout, retention, DLQ threshold, redrive policy) | Infrastructure tuning; LocalStack defaults cover local dev |
| Outbox relay poll interval and batch size | Operational tuning; starts at 5s / batch 10 |
| ECS task sizing (CPU, memory) | Capacity planning post-MVP |
| RDS multi-AZ / connection pool sizing | Production hardening; single instance for MVP |
| S3 integration for document storage | FR-17 — Could tier |
| RAG for policy retrieval | FR-18 — Could tier |
| Multi-agent orchestration | FR-20 — Could tier |
| JWT/OAuth2 auth upgrade | AD-14 isolates the change to one middleware file |
| API versioning strategy | Single version in MVP; defer until first breaking change |
| aioboto3 adoption | `asyncio.to_thread` + semaphore chosen for MVP (AD-17); revisit only if load tests show SQS throughput as bottleneck |
| LangGraph 2.x migration | 2.0 still in milestone; migrate when GA and when breaking changes are understood |
| Terraform module registry versioning | Módulos inline suficientes para MVP; extrair para registry privado quando a base de infraestrutura escalar |
| ECS Blue/Green deployment strategy | Rolling update suficiente para MVP; adoptar quando SLA de produção exigir zero-downtime |
| RDS Multi-AZ deployment | Single-AZ para MVP; adicionar quando SLA de produção exigir alta disponibilidade |
| NAT Gateway multi-AZ redundancy | Single AZ para MVP; adicionar junto com ECS multi-AZ |
| Multi-region Terraform state replication | Single-region suficiente para MVP |
