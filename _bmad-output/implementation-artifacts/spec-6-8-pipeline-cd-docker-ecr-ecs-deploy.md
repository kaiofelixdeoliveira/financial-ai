---
title: 'Story 6.8 — Pipeline CD: Docker Build, ECR Push & ECS Deploy'
type: 'chore'
created: '2026-11-02'
status: 'done'
route: 'dispatch'
review_loop_iteration: 0
context: []
baseline_commit: 'NO_VCS'
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** No CD pipeline exists; Docker images are never built or pushed, and ECS services cannot be updated from CI/CD on a main-branch merge.

**Approach:** Create `.github/workflows/cd.yml` with two jobs — `build-and-push` (OIDC on main branch, builds `Dockerfile.api` and `Dockerfile.worker`, tags with git SHA, pushes to ECR) and `deploy` (OIDC via `environment:production`, downloads current ECS task definitions, updates image references, registers new revisions, deploys to API and Worker ECS services).

## Boundaries & Constraints

**Always:**
- Triggered exclusively on `push` to `main` branch. Never on PRs.
- Image tags are always `api-<git_sha>` and `worker-<git_sha>`. Never `:latest`.
- OIDC only — no permanent AWS Access Keys anywhere in the workflow YAML.
- `build-and-push` job uses deploy-role via `ref:refs/heads/main` OIDC trust (no `environment:` key).
- `deploy` job uses deploy-role via `environment:production` OIDC trust (GitHub Environment named `production`).
- `permissions: id-token: write` scoped to each job; workflow-level permission is `contents: read`.
- Role ARN, region, ECR repo name, ECS cluster, service names, and task definition families come from GitHub Variables (`vars.*`), never hardcoded.
- `wait-for-service-stability: true` on ECS deploy — the job fails if rollout fails.
- `concurrency: cancel-in-progress: false` — serializes deploys; no two CD runs overlap.
- DO NOT modify `ci.yml`, `src/`, `infra/modules/`, or `sprint-status.yaml`.

**Never:**
- No `terraform apply` in this workflow.
- No `docker pull` of the image before tagging (always build from source).
- No hardcoded AWS account IDs, region strings, role ARNs, or image URLs.
- No fork-protection condition needed — `on: push: branches: [main]` already excludes fork PRs.

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| Successful push to main | All checks pass, ECR repo exists, ECS services deployed | Both images pushed; both services updated; job green | N/A |
| Docker build failure | Syntax error in `Dockerfile.api` | `build-and-push` fails at build step; `deploy` never runs | Job exits non-zero; no partial push |
| OIDC auth failure (build) | Wrong `vars.DEPLOY_ROLE_ARN` or role not bootstrapped | `build-and-push` fails at credentials step | Job exits non-zero |
| ECS deploy timeout | Service rollout stalls > stability timeout | `deploy` fails at ECS deploy step | Job exits non-zero; prior revision still running (no data loss) |
| Deploy approval pending | GitHub Environment requires reviewer | `deploy` job pauses at environment gate | Job remains in `waiting` state until approved or rejected |
| Push to non-main branch | `on: push: branches: [main]` filter | Workflow does not trigger | N/A |

</frozen-after-approval>

## Code Map

- `Dockerfile.api` — multi-stage build; entry-point `financial-ai-api`; EXPOSE 8000; no changes needed
- `Dockerfile.worker` — multi-stage build; entry-point `financial-ai-worker`; no port exposure; no changes needed
- `.github/workflows/ci.yml` — existing CI workflow; DO NOT modify; reference for job structure and OIDC pattern
- `.github/workflows/cd.yml` — CREATE; does not exist; entire new file
- `infra/modules/compute/outputs.tf` — exports `ecr_repository_url`, `ecs_cluster_name`, `api_service_name`, `worker_service_name` — these inform the GitHub Variables operators must set

## Tasks & Acceptance

**Execution:**
- [x] `.github/workflows/cd.yml` — CREATE full two-job CD workflow — implements all Story 6.8 ACs

**Acceptance Criteria:**
- Given a commit is pushed to `main`, when the workflow runs, then both jobs appear in the Actions tab and `build-and-push` runs first.
- Given `build-and-push` succeeds, when `deploy` runs, then it waits for the GitHub Environment `production` gate before executing AWS steps.
- Given `vars.DEPLOY_ROLE_ARN` is set and deploy-role exists, when `build-and-push` runs, then it assumes deploy-role via OIDC with no permanent credentials in logs.
- Given all steps succeed, when the workflow completes, then both ECS services are running the new task definition revision whose container image is tagged with the triggering commit SHA.
- Given any step fails, when the job exits, then downstream steps and jobs do not run and the ECS services retain their previous task definition.
- Given the workflow YAML is inspected, then no `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, or hardcoded ARNs appear anywhere.
- Given a PR is opened (not a push to main), when a developer checks the Actions tab, then no CD run appears.

## Implementation Notes

Created `.github/workflows/cd.yml` with two jobs:
- `build-and-push`: checkout → OIDC (deploy-role via refs/heads/main) → ECR login → set image tag → docker build + push API → docker build + push Worker; passes `image-tag` output to deploy job.
- `deploy`: OIDC (deploy-role via environment:production) → ECR login → download API task def JSON → render API task def (updated image) → deploy API to ECS → download Worker task def JSON → render Worker task def → deploy Worker to ECS.

GitHub Variables required (operators must configure):
- `vars.DEPLOY_ROLE_ARN` — ARN of `financial-ai-deploy-role`
- `vars.AWS_REGION` — e.g. `us-east-1`
- `vars.ECR_REPOSITORY_NAME` — ECR repo name, e.g. `financial-ai-dev`
- `vars.ECS_CLUSTER` — ECS cluster name, e.g. `financial-ai-dev`
- `vars.ECS_SERVICE_API` — API service name, e.g. `financial-ai-dev-api`
- `vars.ECS_SERVICE_WORKER` — Worker service name, e.g. `financial-ai-dev-worker`
- `vars.ECS_TASK_DEFINITION_API` — API task definition family, e.g. `financial-ai-dev-api`
- `vars.ECS_TASK_DEFINITION_WORKER` — Worker task definition family, e.g. `financial-ai-dev-worker`

## Spec Change Log

## Review Triage Log

## Design Notes

**Two-job split for dual OIDC trust:** The deploy-role trust policy allows assumption under two conditions: `ref:refs/heads/main` (for build/push) OR `environment:production` (for deploy). Splitting into two jobs keeps each job's OIDC sub claim unambiguous. `build-and-push` runs on main with no `environment:` key (sub = `repo:<owner>/<repo>:ref:refs/heads/main`). `deploy` runs with `environment: production` (sub = `repo:<owner>/<repo>:environment:production`). This also enables the GitHub Environment approval gate on the deploy job without gating the image build.

**No checkout in deploy job:** The deploy job only needs AWS CLI + action wrappers. Skipping checkout saves ~10s and avoids pulling source code into a job that doesn't use it.

**Task definition download pattern:** `aws ecs describe-task-definition --query taskDefinition > task-def.json` downloads the current active revision. `amazon-ecs-render-task-definition@v1` replaces the named container's image and strips registration-incompatible fields before `amazon-ecs-deploy-task-definition@v2` registers the new revision and updates the service.

**`cancel-in-progress: false`:** Serializes CD runs. If two pushes land in rapid succession, the second waits until the first deploy stabilizes. Prevents conflicting ECS task registrations.

## Verification

**Manual checks:**
- Inspect `.github/workflows/cd.yml` — confirm no `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` present
- Confirm `id-token: write` appears only inside job-level `permissions` blocks, never at workflow level
- Confirm `build-and-push` job has NO `environment:` key
- Confirm `deploy` job has `environment: production`
- Confirm both jobs have `permissions: id-token: write` + `contents: read`
- Confirm image tags use `github.sha`, never `latest`
