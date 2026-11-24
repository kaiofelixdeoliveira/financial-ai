---
title: 'Story 6.7 — Pipeline CI: Python + Terraform Validation'
type: 'chore'
created: '2026-11-01'
status: 'done'
route: 'dispatch'
review_loop_iteration: 0
context: []
baseline_commit: 'NO_VCS'
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** No CI pipeline exists; PRs can merge broken Python code or invalid/un-validated Terraform modules with no automated gate.

**Approach:** Create `.github/workflows/ci.yml` with three parallel jobs — `python-validate` (always), `terraform-check` (same-repo only), and `terraform-plan` (same-repo + OIDC) — triggered on every pull_request event. Fork protection is enforced exclusively via YAML `if` condition, not IAM trust policy.

## Boundaries & Constraints

**Always:**
- Fork protection: `if: github.event.pull_request.head.repo.full_name == github.repository` in YAML on both `terraform-check` and `terraform-plan` — this is the sole mechanism (AD-19 rule 3).
- Only `plan-role` (`vars.PLAN_ROLE_ARN`) is used in CI; `apply-role` and `deploy-role` are CD-only.
- `uv sync --system-certs` for Python dependency installation.
- `permissions: id-token: write` + `contents: read` scoped to `terraform-plan` job only; workflow-level permission is `contents: read`.
- `terraform plan` targets dev environment only; plan output uploaded as workflow artifact.
- Terraform >= 1.10 (`hashicorp/setup-terraform@v3` with `terraform_version: ">=1.10"`).
- Role ARN and region come from GitHub Variables (`vars.PLAN_ROLE_ARN`, `vars.AWS_REGION`), never hardcoded.

**Never:**
- No `terraform apply` in CI — apply is CD-only (Story 6.8).
- No AWS credentials in `python-validate` or `terraform-check` jobs.
- No modification of `infra/`, `src/`, `docker-compose.yml`, `Dockerfile.*`, `pyproject.toml`, or `sprint-status.yaml`.
- No permanent Access Keys (OIDC only).

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| Same-repo PR, all valid | PR from `github.repository`, passing tests and valid TF | All 3 jobs green; plan artifact uploaded | — |
| Fork PR | `head.repo.full_name != github.repository` | Only `python-validate` runs; terraform jobs skipped (`if` evaluates false) | `terraform-check` and `terraform-plan` show as skipped |
| Python test failure | Broken unit or integration test | `python-validate` fails; PR cannot merge | Job exits non-zero |
| Ruff lint error | Import or style violation | `python-validate` fails at lint step | Job exits non-zero |
| TF fmt violation | `.tf` file not formatted | `terraform-check` fails at fmt step | Job exits non-zero |
| TF validate error | Invalid module syntax | `terraform-check` fails at validate step | Job exits non-zero |
| OIDC auth failure | Wrong `vars.PLAN_ROLE_ARN` or role not bootstrapped | `terraform-plan` fails at credentials step | Job exits non-zero; earlier jobs unaffected |
| `infra/` not yet present | No TF files in repo | `terraform fmt` and `find` produce empty output; both TF jobs succeed (no modules to validate) | `find` returns 0; no-op |

</frozen-after-approval>

## Code Map

- `.github/workflows/ci.yml` — CREATE; does not exist; entire new file
- `infra/modules/*/` — target of `terraform validate` per-module; created by Stories 6.1/6.3/6.4/6.5/6.6 (parallel sessions); handle absence gracefully
- `infra/bootstrap/` — also validated alongside modules
- `infra/environments/dev/backend-dev.hcl` — backend config for `terraform init` in plan job
- `infra/environments/dev/dev.tfvars` — var file for `terraform plan` in plan job
- `pyproject.toml` — defines uv project; `tests/unit` and `tests/integration` are pytest targets; no mypy/ruff in deps (use `uvx`/`uv run --with`)
- `tests/unit/`, `tests/integration/` — test directories invoked by pytest

## Tasks & Acceptance

**Execution:**
- [x] `.github/workflows/ci.yml` — CREATE full three-job CI workflow — implements all Story 6.7 ACs

**Acceptance Criteria:**
- Given a PR is opened from the same repository, when the workflow runs, then all three jobs execute in parallel and each job's result is visible in the PR checks.
- Given a PR is opened from a fork, when the workflow runs, then only `python-validate` executes; `terraform-check` and `terraform-plan` are skipped (not failed).
- Given all Python tests pass and code is lint-clean, when `python-validate` runs, then the job succeeds with exit code 0.
- Given a `.tf` file has a formatting violation, when `terraform-check` runs, then the job fails at the `terraform fmt -check` step.
- Given a `.tf` file has a syntax error, when `terraform-check` runs, then the job fails at the `terraform validate` step for that module.
- Given `vars.PLAN_ROLE_ARN` is set and plan-role exists, when `terraform-plan` runs on a same-repo PR, then the plan output is uploaded as a workflow artifact named `terraform-plan-dev`.
- Given `infra/` does not exist yet, when either terraform job runs, then the `find` command finds no modules and both jobs succeed (no-op path).
- Given the workflow file exists, when any job runs, then no AWS credentials appear in job logs and no Access Keys are present in the workflow YAML.

## Implementation Notes

Created `.github/workflows/ci.yml` with three jobs: `python-validate` (always), `terraform-check` (same-repo only), `terraform-plan` (same-repo + OIDC plan-role). Review pass applied three patches: (1) `--ignore-missing-imports` on mypy invocation to prevent failures on untyped third-party packages; (2) workflow-level concurrency group with `cancel-in-progress: true` and terraform-plan job-level serialization with `cancel-in-progress: false` to prevent S3 lock conflicts; (3) terraform version constraint changed from `>=1.10` to `~> 1.10` (pessimistic constraint). Deferred: terraform-plan working-directory assumes root module at `infra/` — needs verification once parallel module sessions (6.1, 6.3, 6.6) complete.

## Spec Change Log

## Review Triage Log

- BH-4 (while loop exit codes swallowed): **false** — GitHub Actions runs bash with `-e -o pipefail`; a failed `terraform validate` inside the while loop exits the script immediately. Exit codes are not swallowed.
- BH-6 (no branches filter): **false** — Story AC does not restrict to specific branches; running CI on all PRs is intentional.
- ECH-C (tests/unit absent): **false** — Story 1.1 (status: done) created `tests/unit` and `tests/integration` as part of the project scaffold.
- ECH-E (init/validate no &&): **false** — bash -e means init failure exits the script before validate runs. Explicit `&&` would be cosmetic only.
- BH-3 (unpinned ruff via uvx): **low** — future ruff releases could change default rules. Rejected: unlikely to be hit in early project development; pinning requires researching current version (adds non-trivial complexity).
- BH-7 (fires on draft PRs): **low** — draft PRs triggering CI gives useful feedback to authors. Rejected: the "defect" is desirable behavior.
- BH-8 + ECH-D (mypy without --ignore-missing-imports): **high** — boto3, langchain_aws, langgraph, structlog, and opentelemetry lack bundled type stubs; every PR would fail type-check immediately. Patched: added `--ignore-missing-imports` flag.
- BH-1 + ECH-B (no concurrency group; S3 lock conflict): **medium** — without workflow concurrency, stale runs waste CI minutes; without job-level concurrency on terraform-plan, two concurrent PRs will produce S3 lock errors on the plan step. Patched: added workflow-level `cancel-in-progress: true` and terraform-plan job-level `cancel-in-progress: false` concurrency groups.
- BH-2 (terraform_version ">=1.10" allows future majors): **low** — pessimistic constraint `~> 1.10` is the standard Terraform version constraint idiom and prevents accidental major-version upgrades. Patched: changed both occurrences to `~> 1.10`.
- BH-5 + ECH-A (terraform-plan working-directory assumes root main.tf at infra/; infra-ready check doesn't verify root .tf exists): **low** — both point to the same acknowledged design assumption documented in spec Design Notes. Deferred: the infra module structure is being built by parallel sessions (6.1, 6.3, 6.6); the working-directory can be adjusted when the root module location is finalized.

## Design Notes

**Job-level permissions override workflow-level:** Setting `permissions: contents: read` at workflow level and `permissions: id-token: write; contents: read` at job level for `terraform-plan` follows the principle of least privilege — only the job that authenticates with AWS has OIDC token write access.

**`uvx` for ruff; `uv run --with mypy` for type checking:** Neither ruff nor mypy is in `pyproject.toml` dev dependencies. `uvx ruff` installs ruff ephemerally via uv's tool cache. `uv run --with mypy mypy` adds mypy to the project's virtual env transiently, giving mypy access to all installed types. This avoids modifying `pyproject.toml` (out of scope for this story).

**Graceful handling of absent `infra/`:** Stories 6.1, 6.3, 6.6 are building Terraform modules in parallel. The CI workflow is created before those modules exist. The `find` command with `2>/dev/null` and a guard produces a no-op when `infra/modules` doesn't exist yet, preventing false failures on early PRs.

**Terraform plan working directory:** Plan runs from `infra/` with `-backend-config=environments/dev/backend-dev.hcl` and `-var-file=environments/dev/dev.tfvars`. This assumes a root `main.tf` at `infra/` that calls all modules. If the final structure uses `infra/environments/dev/` as root, the `working-directory` step needs adjustment.

## Verification

**Commands:**
- Open a draft PR from the same repository — expected: all 3 jobs appear in PR checks
- Open a draft PR from a fork — expected: only `python-validate` appears; terraform jobs show "skipped"
- Introduce a `ruff` violation (unused import) — expected: `python-validate` fails at lint step
- Introduce a terraform fmt violation — expected: `terraform-check` fails at fmt step

**Manual checks (if no CLI):**
- Verify no `AWS_ACCESS_KEY_ID` or `AWS_SECRET_ACCESS_KEY` appear anywhere in `ci.yml`
- Verify `id-token: write` permission appears ONLY inside the `terraform-plan` job block, not at workflow level
- Verify both `terraform-check` and `terraform-plan` jobs have the `if: github.event.pull_request.head.repo.full_name == github.repository` condition
