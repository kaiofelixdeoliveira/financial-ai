---
title: 'Bootstrap — S3 State Bucket & OIDC Provider'
type: 'chore'
created: '2026-11-01'
status: 'done'
route: 'dispatch'
review_loop_iteration: 0
baseline_commit: 'NO_VCS'
context: []
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** No Terraform remote state backend exists and GitHub Actions has no way to authenticate to AWS without permanent Access Keys. Every subsequent infrastructure module depends on both being in place before any CI/CD pipeline can run safely.

**Approach:** Create `infra/bootstrap/` as a one-time manually-applied Terraform module that provisions the S3 state bucket (versioning, SSE-KMS with a new CMK, public access block, lifecycle rule) and the GitHub Actions OIDC Identity Provider. After first apply, migrate bootstrap's own state from local to the new S3 bucket.

## Boundaries & Constraints

**Always:**
- Terraform >= 1.10; `backend "s3"` block with `use_lockfile = true` (no DynamoDB)
- S3 bucket: versioning enabled, SSE-KMS with a new CMK (not the AWS-managed `aws/s3` key), all four `block_public_*` settings set to `true`
- Lifecycle rule: expire non-current object versions after 90 days
- OIDC provider: URL `https://token.actions.githubusercontent.com`, audience `sts.amazonaws.com`
- Tags on every resource: `Project = "financial-ai-agent"`, `Environment = var.environment`, `ManagedBy = "terraform"`
- Outputs: `state_bucket_name`, `state_bucket_arn`, `oidc_provider_arn`, `kms_key_arn`
- No IAM roles in this module — those belong to Story 6.2

**Never:**
- No DynamoDB table — `use_lockfile = true` replaces DynamoDB locking
- No `force_destroy = true` on the state bucket (protects against accidental state deletion)
- No IAM trust conditions on the OIDC provider resource itself — trust restrictions live in IAM role trust policies (Story 6.2)
- No permanent AWS credentials — module applied with AWS SSO temporary credentials only

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|---------------|---------------------------|----------------|
| First apply | Fresh account, AWS SSO creds | S3 bucket + CMK + OIDC provider created; all four outputs non-empty | If bucket name already globally taken, Terraform errors with `BucketAlreadyExists` — fix: use account-ID suffix in `bucket_name_prefix` |
| Re-apply (idempotent) | Bucket + OIDC provider already exist | Plan shows `0 to add, 0 to change, 0 to destroy` | N/A |
| State migration | Local `terraform.tfstate` after first apply | `terraform init -migrate-state` uploads state to S3 bucket | Requires `s3:PutObject` on the new bucket; included in bootstrap applier's AWS SSO permissions |
| Anonymous S3 access | No credentials | `AccessDenied` (403) on any bucket operation | Public access block enforced by S3 |

</frozen-after-approval>

## Code Map

- `infra/bootstrap/main.tf` — New file: `aws_kms_key` + `aws_kms_alias`, `aws_s3_bucket` + `aws_s3_bucket_versioning` + `aws_s3_bucket_server_side_encryption_configuration` + `aws_s3_bucket_public_access_block` + `aws_s3_bucket_lifecycle_configuration`, `aws_iam_openid_connect_provider`; uses `data.aws_caller_identity.current` for account-ID suffix in bucket name and KMS key policy
- `infra/bootstrap/variables.tf` — New file: `environment` (string, validation: `dev|prod`), `aws_region` (string), `bucket_name_prefix` (string, default `"financial-ai-tfstate"`)
- `infra/bootstrap/outputs.tf` — New file: `state_bucket_name`, `state_bucket_arn`, `oidc_provider_arn`, `kms_key_arn`
- `infra/bootstrap/README.md` — New file: operator runbook for this module (prerequisites, apply commands, state migration command, post-verify steps, how to populate backend HCL)
- `infra/environments/dev/backend-dev.hcl` — New file: S3 backend config template for dev; `key = "dev/bootstrap/terraform.tfstate"`, placeholder values for `bucket` and `kms_key_id` (operator fills after apply)
- `infra/environments/prod/backend-prod.hcl` — New file: same structure for prod; `key = "prod/bootstrap/terraform.tfstate"`

## Tasks & Acceptance

**Execution:**
- [x] `infra/bootstrap/main.tf` — Create KMS CMK + alias, S3 bucket with all security sub-resources, and OIDC provider — the three logical units of bootstrap infrastructure
- [x] `infra/bootstrap/variables.tf` — Define `environment` (validation: `["dev", "prod"]`), `aws_region`, `bucket_name_prefix` with defaults
- [x] `infra/bootstrap/outputs.tf` — Export `state_bucket_name`, `state_bucket_arn`, `oidc_provider_arn`, `kms_key_arn`
- [x] `infra/bootstrap/README.md` — Document step-by-step: `aws sso login`, `terraform init`, `terraform apply -var environment=dev`, `terraform output`, state migration command, backend HCL fill-in, `terraform init -migrate-state`
- [x] `infra/environments/dev/backend-dev.hcl` — S3 backend config with `use_lockfile = true`, `encrypt = true`, placeholder markers for `bucket` and `kms_key_id`
- [x] `infra/environments/prod/backend-prod.hcl` — Same structure for prod environment

**Acceptance Criteria:**
- Given `infra/bootstrap/` is applied with valid AWS SSO credentials for a target account, when `terraform apply` completes successfully, then an S3 bucket exists with versioning enabled, all public access blocked, and SSE-KMS using the CMK created in the same apply.
- Given the module is applied, when `terraform output` is run, then all four outputs (`state_bucket_name`, `state_bucket_arn`, `oidc_provider_arn`, `kms_key_arn`) are non-empty strings.
- Given the S3 bucket is created, when an unauthenticated HTTP request attempts to list or get objects, then the response is `403 AccessDenied`.
- Given the OIDC provider is created, when `aws iam list-open-id-connect-providers` is run, then a provider with URL `https://token.actions.githubusercontent.com` appears.
- Given `terraform plan` is run after a successful apply with no config changes, then the plan shows `0 to add, 0 to change, 0 to destroy` (idempotent).
- Given `terraform fmt -check` is run against `infra/bootstrap/`, then it exits with code 0.
- Given `terraform validate` is run against `infra/bootstrap/` (with a mocked provider or `-backend=false`), then it exits with code 0.

## Implementation Notes

- All 6 files created: `infra/bootstrap/{main.tf,variables.tf,outputs.tf,README.md}`, `infra/environments/{dev,prod}/backend-{dev,prod}.hcl`.
- `aws_s3_bucket_lifecycle_configuration` rule includes an explicit `filter {}` block (required in hashicorp/aws v5 to apply rule to all objects without deprecation warning).
- `aws_kms_alias` does not accept a `tags` argument in the AWS provider — tags are on the `aws_kms_key` resource only.
- `terraform fmt -check` and `terraform validate` could not be run (Terraform not installed in this environment). Format was verified manually against HCL spec; indentation is 2-space, assignments aligned within blocks.
- Bucket naming: `${var.bucket_name_prefix}-${var.environment}-${data.aws_caller_identity.current.account_id}` (e.g. `financial-ai-tfstate-dev-123456789012`).
- Backend HCL files contain `FILL_IN_AFTER_APPLY` placeholders; operator fills them from `terraform output` before running `-migrate-state`.

## Spec Change Log

## Review Triage Log

| # | Source | Finding | Verdict | Route | Action |
|---|--------|---------|---------|-------|--------|
| 1 | BH/ECH | `region` hardcoded as `us-east-1` in backend HCL files | CONFIRMED | patch | Changed to `FILL_IN_AFTER_APPLY` placeholder in both HCL files |
| 2 | ECH | `bucket_name_prefix` variable has no format validation | CONFIRMED | patch | Added regex validation `^[a-z0-9][a-z0-9-]{0,36}$` to `variables.tf` |
| 3 | BH/ECH | `aws_region` variable has no format validation | CONFIRMED | patch | Added regex validation `^[a-z]{2}-[a-z]+-[0-9]+$` to `variables.tf` |
| 4 | BH/ECH | Lifecycle rule missing `abort_incomplete_multipart_upload` | CONFIRMED | patch | Added `abort-incomplete-mpu` rule (7 days) to `main.tf` |
| 5 | BH | KMS alias name hardcoded, not using `var.bucket_name_prefix` | CONFIRMED | patch | Changed alias to `alias/${var.bucket_name_prefix}-${var.environment}` |
| 6 | ECH | `lifecycle_configuration` should `depends_on` versioning resource | PLAUSIBLE | defer | Extremely low probability in practice; documented in deferred-work.md |
| 7 | ECH | KMS alias `AlreadyExistsException` on re-bootstrap | PLAUSIBLE | defer | Operator note; documented in deferred-work.md |
| 8 | ECH | `noncurrent_version_expiration` missing `newer_noncurrent_versions` cap | PLAUSIBLE | defer | Enhancement; documented in deferred-work.md |
| 9 | BH | No `aws_s3_bucket_policy` enforcing HTTPS-only (`aws:SecureTransport`) | CONFIRMED | defer | Security hardening beyond spec scope; bucket is fully private; documented in deferred-work.md |
| 10 | BH | No `terraform.tfvars.example` file | PLAUSIBLE | defer | Nice-to-have; documented in deferred-work.md |
| 11 | BH | S3 access logging not configured | PLAUSIBLE | defer | Out of bootstrap scope; documented in deferred-work.md |
| 12 | VG | `infra/bootstrap` not reached by CI `find infra/modules` validate step | CONFIRMED | intent_gap | `.github/` is out-of-scope for this story; documented in deferred-work.md; requires human action on Story 6.7 |
| 13 | BH | README.md is a content-free stub | FALSE | — | README is 140 lines; blind-hunter saw a truncated diff |
| 14 | BH | Backend HCL placeholders lack hint comments | FALSE | — | Both files already carry `# state_bucket_name output` and `# kms_key_arn output` inline |
| 15 | BH | OIDC thumbprint rotation guidance missing | FALSE | — | AWS deprecated thumbprint validation for this provider; already documented in code and README |
| 16 | VG | Backend placeholder values will fail when `dev.tfvars` added | INFO | — | Observable failure at `terraform init`; no silent data loss; no action needed now |

## Design Notes

**KMS CMK choice:** A customer-managed KMS key is created in this bootstrap module (not the AWS-managed `aws/s3` key). Reason: the `apply-role` and `plan-role` created in Story 6.2 need explicit `kms:GenerateDataKey` and `kms:Decrypt` grants; a CMK makes those grants addressable in IAM policy statements without touching the AWS-managed key policy. The CMK key policy grants `"Action": "kms:*"` to `"arn:aws:iam::${ACCOUNT_ID}:root"` (account root as principal), enabling all account IAM entities to gain access via IAM policies — this avoids a circular dependency where the roles don't yet exist at bootstrap time.

**Bucket naming:** `${var.bucket_name_prefix}-${var.environment}-${data.aws_caller_identity.current.account_id}` ensures global uniqueness (S3 bucket names are globally unique) without requiring the operator to pre-choose a collision-free name.

**OIDC thumbprint:** The GitHub OIDC thumbprint (`6938fd4d98bab03faadb97b34396831e3780aea1`) is required by the Terraform resource but AWS no longer validates it for `token.actions.githubusercontent.com`; validation is now based on the audience. Supply it as required, with a comment noting AWS deprecated thumbprint validation for this provider.

## Verification

**Commands:**
- `terraform -chdir=infra/bootstrap fmt -check` — expected: exit 0
- `terraform -chdir=infra/bootstrap validate` — expected: exit 0 (requires `terraform init -backend=false` first if no real AWS credentials)
- `terraform -chdir=infra/bootstrap plan -var="environment=dev" -var="aws_region=us-east-1"` — expected: plan showing 8 resources to add (kms_key, kms_alias, s3_bucket, s3_bucket_versioning, s3_bucket_server_side_encryption_configuration, s3_bucket_public_access_block, s3_bucket_lifecycle_configuration [2 rules], iam_openid_connect_provider)
