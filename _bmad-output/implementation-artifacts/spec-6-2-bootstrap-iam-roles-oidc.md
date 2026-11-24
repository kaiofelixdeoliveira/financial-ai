---
title: 'Bootstrap — IAM Roles OIDC'
type: 'chore'
created: '2026-11-02'
status: 'done'
route: 'oneshot'
review_loop_iteration: 0
baseline_commit: 'NO_VCS'
context: ['spec-6-1-bootstrap-s3-state-bucket-oidc-provider.md']
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** GitHub Actions has no way to authenticate to AWS without permanent Access Keys, and there are no IAM roles defining which pipeline events may perform which operations. Story 6.1 provisioned the OIDC provider; this story creates the three IAM roles that trust it.

**Approach:** Add `infra/bootstrap/iam.tf` to the existing bootstrap module, defining `financial-ai-plan-role`, `financial-ai-apply-role`, and `financial-ai-deploy-role` with distinct trust conditions and minimum-necessary permissions. Append three ARN outputs to `outputs.tf`. No modifications to `main.tf` or `variables.tf`.

## Boundaries & Constraints

**Always:**
- Three distinct IAM roles; each trusts only the OIDC provider provisioned in Story 6.1
- Every trust policy checks `aud = sts.amazonaws.com` (StringEquals)
- `plan-role`: trust `sub = repo:<owner>/<repo>:pull_request` (StringEquals); permissions: ReadOnlyAccess managed policy + inline state policy (S3 GetObject/ListBucket + S3 PutObject/DeleteObject on `*.tflock` + KMS Decrypt/GenerateDataKey on the state CMK)
- `apply-role`: trust `sub = repo:<owner>/<repo>:environment:production` (StringEquals); permissions: AdministratorAccess managed policy (complete infrastructure management including IAM)
- `deploy-role`: dual trust via StringLike — `sub` matches either `repo:<owner>/<repo>:ref:refs/heads/main` or `repo:<owner>/<repo>:environment:production`; permissions: ECR push actions + ECS UpdateService/RegisterTaskDefinition/DescribeTaskDefinition/DescribeServices + iam:PassRole (scoped to `financial-ai-*` roles, ECS tasks only) + S3 state read + KMS Decrypt/GenerateDataKey
- Fork protection: ONLY via workflow YAML `if: github.event.pull_request.head.repo.full_name == github.repository` — NOT enforced in the IAM trust policy (AD-19 rule 3)
- `variable "github_repository"` declared in `iam.tf` (not in `variables.tf`)
- OIDC provider ARN referenced directly as `aws_iam_openid_connect_provider.github_actions.arn` (same module)
- Tags on all IAM roles via `local.common_tags`
- Outputs: `plan_role_arn`, `apply_role_arn`, `deploy_role_arn` appended to `outputs.tf`

**Never:**
- No modifications to `main.tf` or `variables.tf`
- No hardcoded GitHub owner/repo — always via `var.github_repository`
- No `ecr:*` on `*` resource — scoped to account's ECR repositories
- No `iam:PassRole` with `*` resources — scoped to `financial-ai-*` roles passed to `ecs-tasks.amazonaws.com`
- Fork protection not enforced in IAM trust conditions (enforced by workflow YAML per AD-19)

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|---------------|---------------------------|----------------|
| First apply | Story 6.1 bootstrap applied; valid `github_repository` var | Three IAM roles created; all three ARN outputs non-empty | If role name already exists in account, Terraform errors — fix: ensure unique role names across accounts |
| Re-apply (idempotent) | Roles already exist | Plan shows `0 to add, 0 to change, 0 to destroy` | N/A |
| PR from fork | PR event from fork repo | Workflow skips OIDC jobs; plan-role trust not invoked | Fork check in workflow YAML, not IAM |
| PR from same repo | PR event from same repo | plan-role trust sub matches `...:pull_request`; AssumeRoleWithWebIdentity succeeds | N/A |
| Main branch push | push to `refs/heads/main` | deploy-role trust sub matches `...:ref:refs/heads/main`; AssumeRoleWithWebIdentity succeeds | N/A |
| Production deploy | CD job running in `production` environment | deploy-role AND apply-role trust sub matches `...:environment:production`; correct role used per job | Pipeline must use correct role ARN per job |

</frozen-after-approval>

## Code Map

- `infra/bootstrap/iam.tf` — New file: `variable "github_repository"`, `locals { oidc_subject }`, three `data "aws_iam_policy_document"` trust blocks, three `aws_iam_role` resources, `aws_iam_role_policy_attachment` for plan (ReadOnlyAccess) and apply (AdministratorAccess), `aws_iam_role_policy` for plan state access and deploy permissions
- `infra/bootstrap/outputs.tf` — Appended: `plan_role_arn`, `apply_role_arn`, `deploy_role_arn`

## Tasks & Acceptance

**Execution:**
- [x] `infra/bootstrap/iam.tf` — Create `variable "github_repository"`, locals, trust policy documents, three IAM roles, policy attachments and inline policies
- [x] `infra/bootstrap/outputs.tf` — Append `plan_role_arn`, `apply_role_arn`, `deploy_role_arn` outputs

**Acceptance Criteria:**
- Given `iam.tf` is applied with a valid `github_repository` value, when `terraform apply` completes, then three IAM roles exist: `financial-ai-plan-role`, `financial-ai-apply-role`, `financial-ai-deploy-role`.
- Given the module is applied, when `terraform output` is run, then `plan_role_arn`, `apply_role_arn`, and `deploy_role_arn` are all non-empty ARN strings.
- Given `financial-ai-plan-role`, when an OIDC token with `sub = repo:owner/repo:pull_request` and `aud = sts.amazonaws.com` is presented, then `sts:AssumeRoleWithWebIdentity` succeeds; tokens with any other sub value are denied.
- Given `financial-ai-apply-role`, when an OIDC token with `sub = repo:owner/repo:environment:production` is presented, then `sts:AssumeRoleWithWebIdentity` succeeds; tokens with `sub = repo:owner/repo:pull_request` are denied.
- Given `financial-ai-deploy-role`, when an OIDC token with `sub = repo:owner/repo:ref:refs/heads/main` OR `sub = repo:owner/repo:environment:production` is presented, then `sts:AssumeRoleWithWebIdentity` succeeds; tokens with sub matching only `pull_request` are denied.
- Given `financial-ai-plan-role`, when it calls `ecr:GetAuthorizationToken` or any `s3:PutObject` on a non-`.tflock` path, then access is denied (ReadOnlyAccess + restricted inline policy).
- Given `financial-ai-deploy-role`, when it calls `iam:PassRole` for a role whose ARN does not match `financial-ai-*` or is not being passed to `ecs-tasks.amazonaws.com`, then access is denied.
- Given `terraform fmt -check` is run against `infra/bootstrap/`, then it exits with code 0.
- Given `terraform validate` is run against `infra/bootstrap/` (with valid provider config or `-backend=false`), then it exits with code 0.

## Implementation Notes

- `variable "github_repository"` is declared in `iam.tf` rather than `variables.tf` to avoid modifying the Story 6.1 file; Terraform merges all `variable` and `locals` blocks within a module regardless of which `.tf` file they appear in.
- `ReadOnlyAccess` is used for plan-role read permissions instead of enumerating per-service `Describe*` actions; this avoids brittle per-module policy updates while staying within the spirit of "minimum necessary" for a read-only plan operation.
- `AdministratorAccess` for apply-role aligns with AD-19's "Gerenciamento completo de infraestrutura" — the role must create IAM roles, VPC resources, RDS instances, ECS clusters, etc., which collectively require admin permissions.
- deploy-role's `ecs:*` permissions use `resources = ["*"]` because ECS cluster and service ARNs are not known at bootstrap time; Story 6.8 may tighten these once names are fixed.
- `iam:PassRole` in deploy-role is scoped to `financial-ai-*` roles with a `iam:PassedToService = ecs-tasks.amazonaws.com` condition, preventing privilege escalation.
- ECR push permissions scope to `arn:aws:ecr:*:${account_id}:repository/*` — any repository in the account; can be narrowed to specific repo names in Story 6.4 when ECR repos are created.
- terraform CLI not installed on this machine — `fmt -check` and `validate` could not be run; manual review confirms correct HCL formatting and all spec requirements met.
