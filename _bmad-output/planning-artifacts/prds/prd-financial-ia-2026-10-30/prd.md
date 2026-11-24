---
title: "Financial AI Agent — Intelligent Credit Analysis Platform"
status: final
created: 2026-10-30
updated: 2026-10-30
finalized: 2026-10-30
project: financial-ia
---

## Overview

The **Financial AI Agent** is an AI-powered financial analysis platform designed to automate and support credit proposal evaluation. It combines generative AI with deterministic business rules, versioned credit policies, and asynchronous processing to produce structured, fully traceable credit analysis reports.

The system is a **demonstrative project built with production-grade engineering standards**, using exclusively synthetic data. Its architecture is designed to evolve into real-world credit environments without structural rewrite.

**Form factor:** REST API (MVP). Web UI planned for a later phase.

---

## Problem Statement

Traditional credit analysis processes require analysts to manually review financial data, cross-reference multiple sources, apply eligibility criteria, run repetitive calculations, detect inconsistencies, and produce written reports — all before a credit decision can be made.

These activities are time-consuming, susceptible to individual inconsistency, and difficult to standardize at scale.

The Financial AI Agent reduces operational effort, standardizes analysis output, and delivers structured, auditable findings to the professionals responsible for final credit decisions.

**The platform does not replace human responsibility for financial decisions.**

---

## Target Users

### Primary

| Persona | Role | Primary interaction |
|---|---|---|
| Credit Analyst | Reviews AI-generated reports to evaluate proposals | Submits proposals, reads results, consults risk findings |
| Risk Specialist | Audits risk signals and financial inconsistencies | Drills into agent findings, reviews escalated cases |
| Credit Manager | Tracks outcomes and operational indicators | Monitors aggregated results and platform metrics |
| Administrator | Configures policies, parameters, and permissions | Manages credit policies, user access, system settings |

### Secondary

| Persona | Role |
|---|---|
| Developer / Operator | Monitors platform health, worker status, observability |
| Auditor | Consults historical analysis records and decision trails |

---

## User Journeys

**UJ-1 — Credit Analyst: Submit and Review a Proposal**

Ana is a credit analyst. A client applies for a personal loan. Ana opens the platform and submits a proposal: client income, monthly expenses, requested amount, interest rate, and installment count. She receives a proposal ID and an HTTP 202 response. After a few seconds she polls the status — it shows COMPLETED. She reads the structured report: installment value, income commitment ratio, risks identified, policy version consulted, and the system's recommendation. The Decision Engine returned REQUIRES_REVIEW; Ana records her decision and justification before closing the case.

**UJ-2 — Auditor: Trace a Past Analysis**

Carlos is an auditor. Compliance requests evidence that a specific proposal from six months ago was evaluated correctly. Carlos queries by proposal ID. He retrieves the complete audit trail: submission timestamp, model version, prompt version, policy version, tools called, calculation results, risks identified, Decision Engine outcome, and all human reviews recorded. No original result has been altered.

---

## Business Objectives

1. Automate repetitive steps in credit proposal analysis.
2. Reduce time-to-decision for credit proposals.
3. Standardize and improve consistency of financial analyses.
4. Identify risks and data inconsistencies more efficiently.
5. Increase traceability and auditability of every analysis produced.
6. Demonstrate a production-grade AI Engineering architecture for the financial domain (Senior/Staff-level reference project).
7. Enable future evolution toward multiple credit modalities and multi-agent orchestration without architectural rewrite.

---

## Success Metrics

| Metric | MVP Target |
|---|---|
| Financial calculation accuracy | 100% pass on reference test suite |
| Structured output validity | 100% of persisted responses pass structural validation |
| End-to-end success rate (synthetic scenario suite) | ≥ 95% |
| LLM-driven credit decisions | 0% — Decision Engine retains sole authority |
| Analysis processing time (P95, creation → completion) | ≤ 60 seconds |
| Analysis processing timeout (hard limit) | 120 seconds |
| Token cost per analysis | Baselined in MVP; target set after observability data |
| Agent failure rate (synthetic suite) | < 5% |
| Human review escalation rate | Measured; no MVP target |

**Counter-metrics:** No increase in untracked processing failures. No silent data loss on retry or DLQ paths.

---

## Scope

### MVP — Included

- Credit proposal registration and status tracking (REST API + Swagger/OpenAPI)
- Deterministic financial calculations: installments (Price formula) and income commitment ratio — Java components
- `CreditAnalysisAgent` with tool calling (`CalculateInstallmentTool`, `AnalyzeDebtRatioTool`, `GetCreditPolicyTool`)
- Amazon Bedrock integration via Spring AI with configurable model selection
- Structured output generation (risks, findings, recommendation)
- `DecisionEngine` producing ELIGIBLE / NOT_ELIGIBLE / REQUIRES_REVIEW
- Asynchronous processing: SQS + Worker
- Human review workflow (record decision + justification)
- Audit trail: proposal ID, analysis ID, model version, prompt version, policy version, tools called, results
- Automated test suite
- Basic observability (structured logs, token usage, error tracking)

### Out of MVP Scope

- Real credit decisions or live financial data
- Bureau integrations (Serasa, SPC, Dataprev, banking APIs)
- Real customer document processing or OCR
- Full web UI
- Multi-agent orchestration
- RAG for policy retrieval (static policies in MVP)
- Custom model training
- Autonomous financial decisions

---

## Functional Requirements

| ID | Requirement | Priority |
|---|---|---|
| FR-01 | Register a credit proposal with a unique system-generated identifier | Must |
| FR-02 | Query a proposal by ID and return its current status | Must |
| FR-03 | Request a financial analysis for a registered proposal | Must |
| FR-04 | Process analysis asynchronously: SQS message → Worker → result persisted | Must |
| FR-05 | Calculate installments using the Price formula (deterministic Java) | Must |
| FR-06 | Calculate income commitment ratio before and after new installment (deterministic Java) | Must |
| FR-07 | Query active credit policies, returning version and effective date | Must |
| FR-08 | Integrate `CreditAnalysisAgent` with Amazon Bedrock via Spring AI | Must |
| FR-09 | Execute tool calling: `CalculateInstallmentTool`, `AnalyzeDebtRatioTool`, `GetCreditPolicyTool` | Must |
| FR-10 | Generate structured analysis output: risks, findings, recommendation, policy version | Must |
| FR-11 | Apply deterministic eligibility rules via `DecisionEngine`; result not overridable by LLM | Must |
| FR-12 | Query analysis status and result by proposal ID | Must |
| FR-13 | Record identified risks and agent findings per analysis | Must |
| FR-14 | Maintain complete execution history per proposal (all analyses, retries, findings) | Must |
| FR-15 | Record full audit trail per analysis (see Auditability NFR) | Must |
| FR-16 | Submit a human review decision with justification; retrieve review history | Should |
| FR-17 | Query financial documents attached to a proposal | Could |
| FR-18 | RAG-based policy document retrieval | Could |
| FR-19 | Support multiple credit modalities | Could |
| FR-20 | Multi-agent orchestration with specialized agents | Could |

### Async Processing Flow (FR-04)

1. Client submits proposal → API validates input → returns HTTP 202 Accepted
2. System registers proposal and analysis record (status: PENDING)
3. System publishes message to SQS
4. Worker consumes message
5. Worker executes financial analysis components + `CreditAnalysisAgent`
6. `DecisionEngine` applies deterministic eligibility rules
7. Result persisted (status: COMPLETED or FAILED)
8. Client polls result via FR-12

Idempotency, retry with exponential backoff, and Dead Letter Queue apply at the Worker layer.

### Agent Tool Access Constraints (FR-09)

- Agent may only call the three registered tools; no arbitrary command execution
- Agent may not modify credit policies or access unauthorized resources
- LLM-generated values are inputs to the `DecisionEngine`, never its override

---

## Non-Functional Requirements

### NFR-01 Security
- Authentication on all API endpoints via static API key sent in the `X-API-Key` header
- API key configured via environment variable; never stored in source code
- Auth layer decoupled from domain logic to allow future evolution to JWT / OAuth2 without structural change
- Principle of least privilege for all system components
- Input and output validation at all system boundaries
- Financial data protected in transit and at rest
- GitHub Actions pipelines autenticam na AWS exclusivamente via OIDC (AD-19); nenhuma Access Key permanente armazenada como GitHub Secret

### NFR-02 Resilience
- Exponential backoff retry for transient failures (Bedrock, SQS, DB)
- Graceful degradation on Bedrock unavailability
- Dead Letter Queue for unprocessable messages
- Idempotency enforced: same proposal + same idempotency key never processed twice
- No duplicate analysis execution

### NFR-03 Scalability
- Workers scale independently from the API layer
- Concurrent processing limit configurable per deployment
- AWS managed infrastructure (SQS, RDS, Bedrock) provides elasticity

### NFR-04 Observability
- Structured JSON logging throughout
- Per-stage latency monitoring (API → SQS → Worker → Bedrock → DB)
- Error rate tracking by component
- Token consumption tracked per analysis (input + output tokens)
- Agent execution tracing (tools called, sequence, durations)
- Operational metrics exposed for monitoring

### NFR-05 Maintainability
- Hexagonal architecture: domain logic isolated from infrastructure adapters
- SOLID principles applied throughout
- Automated unit and integration tests
- Architectural documentation maintained alongside the codebase

### NFR-06 Financial Reliability
- All monetary calculations use `BigDecimal`; floating-point arithmetic prohibited for financial values
- LLM-computed values never used as financial source of truth
- All results validated before persistence
- Policy version history retained and linked to every analysis

### NFR-07 Auditability
- Every analysis traceable to: proposal ID, analysis ID, model version, prompt version, policy version, tools called, calculation results, risks found, `DecisionEngine` outcome, all human reviews
- Sensitive financial data excluded from operational logs unless necessary for audit records
- Original system results immutable after persistence; human reviews recorded as additive records

### NFR-08 Cost Control
- Token usage monitored and logged per analysis
- Per-analysis token limits configurable
- Unnecessary LLM calls avoided (tool results reused within a single execution)
- Execution timeouts and maximum tool-call limits enforced per analysis run

### NFR-09 Infrastructure as Code
- Toda infraestrutura AWS declarada e provisionada exclusivamente via Terraform (AD-18, AD-20); nenhum recurso criado manualmente em produção
- Módulos organizados por responsabilidade: `bootstrap`, `networking`, `compute`, `database`, `messaging`, `iam`, `observability`
- Terraform >= 1.10 com S3 native backend e `use_lockfile = true`; sem DynamoDB para locking
- Dev e prod possuem state Terraform isolado em buckets S3 separados
- State Terraform tratado como dado sensível; nunca commitado no Git
- Desenvolvimento local (docker-compose + LocalStack) funciona sem qualquer `terraform apply`; custos AWS gerados apenas por pipeline explicitamente autorizado

### NFR-10 CI/CD Automation
- GitHub Actions pipelines cobrem: (a) validação Python + pytest em todos os PRs; (b) `terraform fmt/validate/plan` por módulo modificado em PRs do mesmo repositório; (c) Docker multi-stage build com commit SHA como image tag; (d) ECR push; (e) deploy independente de API e Worker via `--task-definition <ARN_explícito>`; (f) aprovação manual obrigatória no GitHub environment `production` antes de qualquer `terraform apply` ou ECS service update
- Autenticação AWS via OIDC (AD-19); três IAM roles com permissões mínimas: `plan-role`, `apply-role`, `deploy-role`
- Deploy ECS usa Task Definition ARN explícito (nunca tag `latest`) para permitir rollback preciso
- Secrets da aplicação (DATABASE_URL, API_KEY) gerenciados via AWS Secrets Manager; referenciados em task definitions via `valueFrom`; nunca passados como variáveis de ambiente plaintext
- PRs de repositórios fork executam apenas validação Python; sem credenciais AWS fornecidas para workflows de fork

---

## Business Rules

| ID | Rule |
|---|---|
| BR-01 | Every proposal must have a unique system-generated UUID identifier |
| BR-02 | Every analysis must have its own identifier and be linked to exactly one proposal |
| BR-03 | A proposal must not be processed more than once for the same idempotency key |
| BR-04 | Installment calculations must use the Price formula implemented in Java |
| BR-05 | Income commitment ratio must be calculated deterministically in Java using: (current monthly debt + new installment) / net monthly income |
| BR-06 | Income commitment thresholds: ≤ 30% → ELIGIBLE; > 30% to ≤ 40% → REQUIRES_REVIEW; > 40% → NOT_ELIGIBLE |
| BR-07 | Subsistence expenses are evaluated separately for financial capacity analysis; they do not directly set the eligibility result but must be identified in agent findings |
| BR-08 | Credit policies must carry a version number, status, and effective date range; stored as versioned records in PostgreSQL |
| BR-09 | Every analysis must record the exact version of the credit policy consulted |
| BR-10 | The `CreditAnalysisAgent` must not approve or reject credit |
| BR-11 | The `DecisionEngine` is the sole authority for deterministic eligibility rules; its result cannot be overridden by the LLM |
| BR-12 | Missing or absent required fields must be explicitly identified in analysis output |
| BR-13 | Insufficient information must trigger a REQUIRES_REVIEW escalation |
| BR-14 | A human review decision must include a justification and the reviewer's identification |
| BR-15 | Original analysis results must remain permanently available for audit and must not be altered |
| BR-16 | All inputs and results must be validated before persistence |
| BR-17 | All monetary values use BRL as the default currency and `BigDecimal` for computation |
| BR-18 | Interest rate is expressed as a monthly decimal value (e.g., `0.02` = 2% per month) |

### Required Proposal Fields

A proposal is accepted only when all of the following are present:

| Field | Type | Notes |
|---|---|---|
| Net monthly income | BigDecimal | Client's liquid monthly income in BRL |
| Monthly subsistence expenses | BigDecimal | Basic living costs in BRL |
| Current monthly debt commitment | BigDecimal | Existing installments/obligations in BRL |
| Requested amount | BigDecimal | Loan amount requested in BRL |
| Monthly interest rate | BigDecimal | Decimal format: `0.02` = 2% per month |
| Number of installments | Integer | |
| Employment tenure | Integer | In months |

Client ID is system-generated (UUID). Client name is optional in MVP.

---

## Open Questions

All questions resolved.

| # | Question | Resolution |
|---|---|---|
| OQ-01 | Processing time SLA | P95 ≤ 60s (creation → completion); hard timeout 120s |
| OQ-02 | Authentication | Static API key via `X-API-Key` header; env var; decoupled for future JWT/OAuth2 |
| OQ-03 | Credit policy storage | Versioned records in PostgreSQL (not static files) |
| OQ-04 | Income commitment thresholds | ≤30% ELIGIBLE; 30–40% REQUIRES_REVIEW; >40% NOT_ELIGIBLE |
| OQ-05 | Required proposal fields | 7 fields required (see Business Rules); client name optional; UUID system-generated |

---

## Assumptions

- [ASSUMPTION] O desenvolvimento MVP ocorre inteiramente na máquina local via docker-compose e LocalStack; nenhum custo AWS é gerado durante o desenvolvimento. A infraestrutura AWS (ECS, RDS, SQS, ECR) é provisionada via Terraform (Epic 6) apenas quando um pipeline GitHub Actions é explicitamente disparado com aprovação manual. Os módulos Terraform existem no repositório sem gerar custos até que sejam aplicados.
- [ASSUMPTION] A single Claude model on Bedrock is used in MVP; model ID is configurable via application properties.
- [ASSUMPTION] Concurrent worker processing limit is configurable but not load-tested in MVP scope.
