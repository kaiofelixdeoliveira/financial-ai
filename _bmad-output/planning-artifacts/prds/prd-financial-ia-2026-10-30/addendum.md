# Addendum — Financial AI Agent PRD

> Technical decisions, implementation details, and depth that belongs in architecture/solution design.
> These items were captured during PRD authoring but do not belong in the requirements document itself.

---

## Technology Stack Decisions

| Layer | Choice | Rationale |
|---|---|---|
| Language | Java | Domain team familiarity; strong typing for financial calculations |
| Framework | Spring Boot | Mature ecosystem; Spring AI integration |
| AI Integration | Spring AI | Abstracts LLM provider; enables model/provider swap without domain changes |
| LLM Provider | Amazon Bedrock (Claude) | Managed infrastructure; no self-hosted model management |
| Async messaging | Amazon SQS | Managed queue; native retry + DLQ; scales independently |
| Database | PostgreSQL | Relational integrity for financial records; ACID guarantees |
| Document storage | Amazon S3 (future) | Financial documents stored externally; metadata in PostgreSQL |
| Infrastructure | AWS | Managed services reduce operational burden |

**Portability principle:** The architecture must allow substitution of the LLM model or provider (swap Bedrock for another provider) without touching business rules or domain logic.

---

## Proposed Data Model (Initial — Subject to Architect Review)

| Entity | Purpose |
|---|---|
| `CreditProposal` | The submitted credit request (input data, status, idempotency key) |
| `CreditAnalysis` | One analysis execution linked to a proposal (results, Decision Engine outcome) |
| `AgentExecution` | Agent run metadata: model version, prompt version, token usage, tools called |
| `AgentFinding` | Individual risk or finding produced by the agent (type, severity, description) |
| `CreditPolicy` | Versioned credit policy record (version, effective date, parameters) |
| `CreditDecision` | `DecisionEngine` output: ELIGIBLE / NOT_ELIGIBLE / REQUIRES_REVIEW + reason |
| `HumanReview` | Additive record: reviewer ID, decision, justification, timestamp |
| `AuditEvent` | Append-only audit log entry (event type, entity ID, timestamp, detail) |

*Validation and finalization of this model is delegated to the System Architect (Winston).*

---

## Financial Calculation Detail

**Price System (Tabela Price) — FR-05**

Standard amortization formula:

```
PMT = PV × [i × (1 + i)^n] / [(1 + i)^n − 1]
```

Where:
- `PV` = Present value (requested amount)
- `i` = Monthly interest rate (annual rate / 12)
- `n` = Number of installments

All values computed using `BigDecimal` with explicit rounding mode (HALF_EVEN).

**Income Commitment Ratio — FR-06**

```
commitment_ratio = (current_monthly_debt + new_installment) / net_monthly_income
```

Thresholds (BR-06):
- ≤ 30% → ELIGIBLE
- > 30% to ≤ 40% → REQUIRES_REVIEW
- > 40% → NOT_ELIGIBLE

Subsistence expenses (`monthly_subsistence_expenses`) are evaluated separately for financial capacity analysis; they feed agent findings but do not directly determine the eligibility bracket (BR-07).

**Currency & Precision**
- Default currency: BRL
- All monetary values: `BigDecimal`
- Interest rate: monthly decimal (e.g., `0.02` = 2% per month)
- Rounding mode: `HALF_EVEN` for financial calculations

---

## Product Evolution Roadmap (Post-MVP)

Items from original vision — deferred, not dropped:

1. **RAG for policy retrieval** — replace static PostgreSQL policies with vector-search over policy documents
2. **Financial document analysis** — upload and extract structured data from PDFs (payslips, bank statements)
3. **OCR and structured extraction** — multi-modal or dedicated extraction pipeline
4. **Specialized agent pool** — separate agents for income analysis, document verification, fraud detection
5. **Automated evaluation suite** — LLM-as-judge or deterministic scoring against golden datasets
6. **Advanced Human-in-the-Loop** — richer review interface, feedback loop into prompt improvement
7. **Monitoring dashboard** — operational metrics, cost per analysis, quality trends
8. **Multi-modality support** — auto credit, real estate, BNPL, payroll-deducted loans
9. **Advanced workflow orchestration** — multi-step agent graphs, conditional branching
10. **Reusable financial AI platform** — domain-agnostic agent framework for other financial products

---

## AWS Infrastructure Notes (MVP Local, Future Cloud)

In MVP, the system runs locally. For future cloud deployment:

- Bedrock: region `us-east-1` or `sa-east-1` (Claude model availability)
- SQS: standard queue with visibility timeout > max expected processing time
- RDS PostgreSQL: Multi-AZ for production; single-AZ for staging
- Secrets Manager: DB credentials, API keys
- IAM: task roles with least-privilege policies per component

No Terraform / CDK scope in MVP.
