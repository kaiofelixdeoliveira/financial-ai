---
title: 'Terraform Module: Data (RDS PostgreSQL + SQS)'
type: 'feature'
created: '2026-11-01'
status: 'done'
route: 'dispatch'
review_loop_iteration: 0
baseline_commit: 'NO_VCS'
context: []
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** The application needs a managed PostgreSQL database and an async-messaging queue with dead-letter handling; neither exists in Terraform yet.

**Approach:** Create `infra/modules/data/` with three files (main.tf, variables.tf, outputs.tf) declaring an RDS PostgreSQL instance (encrypted, Multi-AZ configurable, automated backups, RDS-native Secrets Manager password) and an SQS standard queue with a DLQ (maxReceiveCount=3). The module accepts VPC ID, private subnet IDs, and security group IDs from the networking module.

## Boundaries & Constraints

**Always:**
- Engine must be `postgres` (no MySQL, no Aurora).
- Private subnets only — RDS never placed in a public subnet.
- Storage encryption enabled (`storage_encrypted = true`).
- Password managed entirely by RDS via `manage_master_user_password = true` — Terraform never holds plaintext.
- Terraform >= 1.10 required (consistent with project standard).
- SQS DLQ `maxReceiveCount = 3`.
- All resources tagged with `project` and `environment`.

**Never:**
- Hardcoded passwords, credentials, or keys of any kind.
- Public accessibility on RDS (`publicly_accessible = false`).
- MySQL or Aurora engine types.
- DynamoDB or other DB engines.
- Modification of `infra/bootstrap/`, `infra/modules/networking/`, `infra/modules/compute/`, `infra/modules/observability/`, `.github/`, `src/`, or `sprint-status.yaml`.

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| Minimal deployment | `multi_az = false`, `backup_retention_period = 7`, `deletion_protection = false` | Single-AZ RDS instance, SQS + DLQ created | Terraform plan/apply succeed |
| Multi-AZ enabled | `multi_az = true` | RDS standby replica in second AZ | Terraform plan/apply succeed |
| DLQ overflow | Message fails processing 3 times | Message moved to DLQ after 3 receives | Visible in DLQ depth CloudWatch metric |
| Module accepts networking outputs | `vpc_id`, `private_subnet_ids`, `rds_security_group_id` passed from networking module | Resources placed in correct VPC/subnets with correct SG | Invalid subnet IDs fail at plan time with AWS provider validation |

</frozen-after-approval>

## Code Map

- `infra/modules/networking/outputs.tf` — provides `vpc_id`, `private_subnet_ids`, `rds_security_group_id`, `sqs_access_security_group_id`; these are the exact variable names the data module inputs must accept
- `infra/modules/networking/variables.tf` — naming/tagging convention: `project`, `environment` variables
- `infra/modules/observability/` — reference for module file structure and tagging conventions
- `infra/bootstrap/main.tf` — reference for AWS provider constraints and resource naming style

## Tasks & Acceptance

**Execution:**
- [ ] `infra/modules/data/variables.tf` -- Create all input variables -- module must be callable from environment root with networking module outputs
- [ ] `infra/modules/data/main.tf` -- Create RDS subnet group, RDS PostgreSQL instance, SQS DLQ, SQS main queue -- all constraints from Boundaries section apply
- [ ] `infra/modules/data/outputs.tf` -- Expose RDS endpoint, port, DB name, Secrets Manager secret ARN, SQS queue URLs and ARNs, DLQ URL and ARN

**Acceptance Criteria:**
- Given `private_subnet_ids` has 2 elements, when the module is applied, then `aws_db_subnet_group` references both subnets.
- Given `multi_az = false`, when the module is applied, then RDS instance has `multi_az = false`; given `multi_az = true`, then `multi_az = true`.
- Given any configuration, when the module is applied, then `storage_encrypted = true` and `publicly_accessible = false` on the RDS instance.
- Given any configuration, when the module is applied, then `manage_master_user_password = true` and no `password` attribute is set.
- Given a message fails processing 3 times, when received from the main SQS queue, then the `redrive_policy` moves it to the DLQ (`maxReceiveCount = 3`).
- Given `terraform validate` is run against the module directory, when executed, then it exits 0 with no errors.
- Given `terraform fmt -check` is run against the module directory, when executed, then it exits 0.

## Implementation Notes

Created `infra/modules/data/` with three files (variables.tf, main.tf, outputs.tf).

**RDS:** `aws_db_subnet_group` + `aws_db_instance` (postgres engine, manage_master_user_password=true, storage_encrypted=true, publicly_accessible=false, Multi-AZ configurable). Password managed entirely by RDS/Secrets Manager — Terraform never holds plaintext. `db_secret_arn` output exposed for ECS task IAM policy.

**SQS:** `aws_sqs_queue` (DLQ) + `aws_sqs_queue` (main, redrive_policy maxReceiveCount=3) + `aws_sqs_queue_redrive_allow_policy`. Both queues use sqs_managed_sse_enabled=true.

**Review patches applied:** removed `required_providers` from child module per Terraform best practice; added `db_backup_window`/`db_maintenance_window` variables; guarded `master_user_secret[0]` with `try()`; added `db_instance_arn` and `db_resource_id` outputs; fixed `db_max_allocated_storage` upper bound; added reserved-username validation; fixed `sqs_visibility_timeout_seconds` min to 1; added cross-variable validation that message_retention > visibility_timeout.

## Spec Change Log

## Review Triage Log

| Finding | Verdict | Route | Evidence |
|---------|---------|-------|----------|
| BH-1: backup_window/maintenance_window hardcoded | medium | patch | Real gap — callers can't tune per-env without module edit. Fixed: added db_backup_window and db_maintenance_window variables. |
| BH-2: maxReceiveCount hardcoded to 3 | false | reject | Spec Boundaries section mandates maxReceiveCount=3 as an architectural constraint. |
| BH-3: Unsafe prod defaults (deletion_protection=false, skip_final_snapshot=true) | low | patch | Real risk. Fixed: variable descriptions now explicitly warn "Set to true in production." No precondition added — deletion_protection is intentionally false for dev. |
| BH-4: master_user_secret[0] positional index panic | medium | patch | Real: if manage_master_user_password were false the list is empty and plan panics. Fixed: wrapped in try(). |
| BH-5: No enabled_cloudwatch_logs_exports | medium | defer | Pre-existing gap not caused by this story; PostgreSQL log export belongs in Story 6.6 observability module. |
| BH-6: No Enhanced Monitoring (monitoring_interval/monitoring_role_arn) | medium | defer | Pre-existing gap; enhanced monitoring config belongs in Story 6.6 observability. |
| BH-7: SQS no CMK variable | low | defer | sqs_managed_sse_enabled is the right default for a new project. CMK upgrade is a future security hardening story. |
| BH-8: No ca_cert_identifier | low | defer | TLS hardening gap; belongs in a future security hardening story. Default AWS CA is still valid TLS. |
| BH-9: required_providers in child module | medium | patch | Real Terraform anti-pattern: child-module provider constraints conflict with root pins. Fixed: removed required_providers block, kept only required_version. |
| BH-10: Missing db_instance_arn / db_resource_id outputs | medium | patch | Real downstream gap for IAM policy construction. Fixed: added both outputs. |
| ECH-1: db_max_allocated_storage no upper bound | medium | patch | Real: AWS rejects values > 65536 at apply time. Fixed: added upper bound to validation. |
| ECH-2: final_snapshot_identifier collision on repeated destroy | low | defer | Inherent AWS limitation; primary guard is deletion_protection=true in prod. Adding a timestamp suffix creates plan churn. Deferred. |
| ECH-3: Reserved usernames not excluded | medium | patch | Real: AWS rejects admin/postgres/rds/rdsadmin as RDS master usernames. Fixed: added second validation block. |
| ECH-4: sqs_visibility_timeout_seconds min=0 | low | patch | Real: 0 disables in-flight deduplication. Fixed: minimum raised to 1. |
| ECH-5: message_retention < visibility_timeout cross-validation | medium | patch | Real: messages expire in-flight before maxReceiveCount=3, never reaching DLQ. Fixed: added cross-variable validation (Terraform >= 1.9, project requires >= 1.10). |
| ECH-6: Missing sqs_access_security_group_id | false | reject | SQS is a managed AWS service; queues don't accept security groups. The sqs_access_security_group_id from networking is applied to the ECS worker task at the compute module layer, not here. |
| VG: No gaps | — | — | Verification-gap reviewer found no gaps. |

## Design Notes

**RDS password management:** Using `manage_master_user_password = true` on `aws_db_instance`. RDS creates and rotates the password in Secrets Manager automatically. Terraform never stores the plaintext. The output `db_secret_arn` exposes the Secrets Manager ARN so ECS tasks can retrieve it at runtime via IAM policy.

**SQS DLQ wiring:** The DLQ is created first, then the main queue's `redrive_policy` JSON references `aws_sqs_queue.dlq.arn`. Both queues use `sqs_managed_sse_enabled = true` for encryption at rest without requiring a customer-managed KMS key (simpler for a new project; KMS can be added later as a variable toggle).

**Visibility timeout:** Defaulting to 300 seconds (5 min). Worker processing time for financial AI agent tasks is expected to be in the 1–3 minute range; 300s gives a safety margin while still allowing fast DLQ routing.

## Verification

**Commands:**
- `terraform -chdir=infra/modules/data fmt -check` -- expected: exit 0, no output
- `terraform -chdir=infra/modules/data init -backend=false` -- expected: "Terraform has been successfully initialized"
- `terraform -chdir=infra/modules/data validate` -- expected: "Success! The configuration is valid."
