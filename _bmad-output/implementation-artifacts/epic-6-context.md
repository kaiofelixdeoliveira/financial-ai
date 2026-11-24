# Epic 6 Context: Infrastructure as Code & CI/CD

## Epic Goal

All AWS infrastructure is declared in Terraform and provisioned exclusively by GitHub Actions pipelines with OIDC authentication. After a one-time manual bootstrap (Stories 6.1–6.2), all subsequent infrastructure changes and application deploys go through pipelines with mandatory human approval in production. No permanent Access Keys exist anywhere.

## Scope

**FRs:** None directly (infrastructure enabler)
**NFRs:** NFR-09 (IaC), NFR-10 (CI/CD), NFR-01 (OIDC/no Access Keys)
**ADs:** AD-18 (Terraform-only provisioning), AD-19 (OIDC auth), AD-20 (remote state S3)

## Stories Summary

| Story | Goal | Status |
|---|---|---|
| 6.1 | Bootstrap — S3 State Bucket & OIDC Provider | in progress |
| 6.2 | Bootstrap — IAM Roles OIDC (plan/apply/deploy) | — |
| 6.3 | Terraform Module — Networking (VPC, subnets, SGs) | in progress |
| 6.4 | Terraform Module — Compute (ECS Fargate, ECR) | — |
| 6.5 | Terraform Module — Data (RDS PostgreSQL + SQS) | — |
| 6.6 | Terraform Module — Observability (CloudWatch, Budget) | in progress |
| 6.7 | Pipeline CI — Python + Terraform Validation | current |
| 6.8 | Pipeline CD — Docker Build, ECR Push & ECS Deploy | — |
| 6.9 | Runbook — Rollback & Recovery | — |

## Key Architectural Constraints (from AD-18, AD-19, AD-20)

### Three IAM Roles (AD-19)

| Role | Trust Condition | CI/CD Use |
|---|---|---|
| `financial-ai-plan-role` | `repo:<owner>/<repo>:pull_request` | CI only (Story 6.7) |
| `financial-ai-apply-role` | `repo:<owner>/<repo>:environment:production` | CD apply (Story 6.8) |
| `financial-ai-deploy-role` | `ref:refs/heads/main` (build) OR `environment:production` (deploy) | CD deploy (Story 6.8) |

### Fork Protection (AD-19 rule 3)

PRs from forks do NOT receive AWS credentials. The protection mechanism is the YAML condition:
```
if: github.event.pull_request.head.repo.full_name == github.repository
```
This is the **only** fork protection mechanism. It is NOT enforced in the IAM trust policy.

### Terraform State (AD-20)

- Terraform >= 1.10
- S3 backend with `use_lockfile = true` (no DynamoDB)
- `plan-role` S3 permissions: GetObject + ListBucket (state read) + PutObject/DeleteObject on `*.tflock` (locking for terraform plan)
- Backend configs at `infra/environments/dev/backend-dev.hcl` and `infra/environments/prod/backend-prod.hcl`

### Module Structure (AD-18, AR-19)

```
infra/
  bootstrap/           # one-time manual apply (Story 6.1)
  modules/
    networking/        # VPC, subnets, SGs, NAT GW (Story 6.3)
    compute/           # ECS Fargate, ECR (Story 6.4)
    database/          # RDS PostgreSQL (Story 6.5)
    messaging/         # SQS + DLQ (Story 6.5)
    iam/               # IAM roles (Story 6.2)
    observability/     # CloudWatch, Budget (Story 6.6)
  environments/
    dev/               # dev.tfvars, backend-dev.hcl
    prod/              # prod.tfvars, backend-prod.hcl
```

### CI Workflow (Story 6.7)

Three jobs run in parallel on each PR:
1. `python-validate` — always runs (no OIDC), even for fork PRs
2. `terraform-check` — same-repo PRs only, no OIDC; runs fmt + validate per module
3. `terraform-plan` — same-repo PRs only, OIDC plan-role; runs plan for dev environment

### CD Pipelines (Story 6.8 — future)

Two independent pipelines (`cd-api.yml`, `cd-worker.yml`), triggered on push to main. Never `:latest` image tags — always commit SHA. Manual approval required for `production` environment.

## Dependency on Bootstrap

Bootstrap (6.1+6.2) must complete before CI/CD pipelines can authenticate with AWS. The CI workflow file (Story 6.7) can be committed before bootstrap; terraform-plan and terraform-check jobs will only succeed once plan-role ARN is configured in GitHub Variables (`vars.PLAN_ROLE_ARN`, `vars.AWS_REGION`).

## Python Stack Context (relevant to CI)

- Package manager: uv
- Test runner: `uv run pytest`
- Test directories: `tests/unit/`, `tests/integration/`, `tests/e2e/`
- Linting: ruff (via uvx)
- Type checking: mypy (via uv run --with)
- Source root: `src/financial_ai/`
- System certs flag required: `uv sync --system-certs` (GitHub-hosted runner certificate store)
