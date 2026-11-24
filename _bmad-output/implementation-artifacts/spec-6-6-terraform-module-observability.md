---
title: 'Terraform Module: Observability'
type: 'feature'
created: '2026-11-01'
status: 'done'
route: 'dispatch'
review_loop_iteration: 0
context: []
baseline_commit: NO_VCS
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** The application produces structured logs and emits CloudWatch metrics, but there is no infrastructure to receive those logs, surface key operational signals as alarms, or provide a unified dashboard for operators. There is also no cost guardrail to prevent runaway AWS spend.

**Approach:** Create `infra/modules/observability/` with three files (`variables.tf`, `main.tf`, `outputs.tf`) that provision CloudWatch Log Groups, a SNS alert topic, three metric alarms, one CloudWatch Dashboard, and one AWS Budget. This module must be applied before `compute` because compute task definitions reference the log group ARNs via module outputs.

## Boundaries & Constraints

**Always:**
- All resources tagged with `Project=financial-ai-agent`, `Environment=var.environment`, `ManagedBy=terraform`.
- Log group names are exactly `/financial-ai/api` and `/financial-ai/worker` (hardcoded paths — ECS task definitions reference these names).
- Log group ARNs exported as `api_log_group_arn` and `worker_log_group_arn` so the compute module can reference them without knowing the naming convention.
- AWS Budget action type is `ALERT` only — no `RUN_SSM_DOCUMENTS`, `APPLY_IAM_POLICY`, or resource termination actions.
- SNS email subscription is NOT provisioned by Terraform (manual, post-apply step); Terraform only creates the topic and exports its ARN.
- Terraform >= 1.10; `required_version` constraint declared in the module.
- Module has no `backend {}` block — backend is configured in the root calling module.
- CloudWatch alarms for ECS and RDS reference resources by name/identifier (string variables), so the module can be applied before those resources exist; alarms will be in `INSUFFICIENT_DATA` state until metrics flow.

**Never:**
- No remote backend or provider configuration inside the module directory.
- No hardcoded account IDs, region names, or ARNs in resource definitions — use `data` sources or variables.
- No SNS email subscription resource (`aws_sns_topic_subscription`) — subscription is manual.
- No resource for deferred features (e.g., S3 for documents).
- Never use `aws_budgets_budget` action type that could terminate resources.

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| Fresh apply (dev) | `environment=dev`, `retention_in_days=7` | Log groups created with 7-day retention; alarms, dashboard, budget created | Terraform plan shows no drift |
| Fresh apply (prod) | `environment=prod`, `retention_in_days=30` | Log groups created with 30-day retention | Terraform plan shows no drift |
| Re-apply idempotent | No changes to variables | `terraform plan` reports 0 resources to add/change/destroy | — |
| Compute references outputs | Module output `api_log_group_arn` consumed by compute module | ARN string usable as ECS log driver `logConfiguration.options.awslogs-group` | — |
| Alarms before ECS exists | Apply before Story 6.4 compute module | Alarms created in `INSUFFICIENT_DATA` state; no error | CloudWatch returns INSUFFICIENT_DATA until metrics flow |
| Budget alert threshold reached | Projected monthly cost > `budget_threshold_percent` % of `budget_limit_usd` | Email notification sent to `alert_email` | No resource terminated |

</frozen-after-approval>

## Code Map

- `infra/modules/observability/variables.tf` — new file: all input variable declarations for the module
- `infra/modules/observability/main.tf` — new file: all resource declarations (log groups, SNS topic, alarms, dashboard, budget)
- `infra/modules/observability/outputs.tf` — new file: log group ARNs, names, SNS topic ARN, dashboard name
- `infra/environments/dev/dev.tfvars` — referenced pattern: `retention_in_days = 7`, `budget_limit_usd = <value>`
- `infra/environments/prod/prod.tfvars` — referenced pattern: `retention_in_days = 30`
- `infra/modules/compute/` — downstream consumer of `api_log_group_arn` and `worker_log_group_arn` outputs (does NOT exist yet — outputs must be stable strings)

## Tasks & Acceptance

**Execution:**

- [x] `infra/modules/observability/variables.tf` — declare all input variables with types, descriptions, and defaults — enables caller to customize retention, budget, alarm thresholds, and target resource names without editing main.tf

- [x] `infra/modules/observability/main.tf` — declare all resources in this order: (1) `aws_cloudwatch_log_group` for API, (2) `aws_cloudwatch_log_group` for Worker, (3) `aws_sns_topic` for alerts, (4) `aws_cloudwatch_metric_alarm` for DLQ depth, (5) `aws_cloudwatch_metric_alarm` for ECS API CPU, (6) `aws_cloudwatch_metric_alarm` for RDS CPU, (7) `aws_cloudwatch_dashboard` with JSON body covering all five widget categories, (8) `aws_budgets_budget` with ALERT notification — ensures all observability primitives exist before compute module

- [x] `infra/modules/observability/outputs.tf` — export `api_log_group_arn`, `worker_log_group_arn`, `api_log_group_name`, `worker_log_group_name`, `sns_alert_topic_arn`, `dashboard_name` — compute module references log group ARNs; operators use SNS ARN to add subscriptions manually

**Acceptance Criteria:**

- Given the module directory exists with all three files, when `terraform init && terraform validate` is run from a root that calls the module, then validation passes with no errors or warnings.
- Given `environment = "dev"` and `retention_in_days = 7`, when `terraform apply` runs, then both log groups `/financial-ai/api` and `/financial-ai/worker` exist with `retention_in_days = 7`.
- Given `environment = "prod"` and `retention_in_days = 30`, when `terraform apply` runs, then both log groups exist with `retention_in_days = 30`.
- Given the module is applied, when `terraform output` is read from the calling root, then `api_log_group_arn` and `worker_log_group_arn` are non-empty ARN strings of the form `arn:aws:logs:<region>:<account>:log-group:/financial-ai/api`.
- Given the module is applied before the compute module, when the compute module's task definitions reference `module.observability.api_log_group_arn`, then `terraform plan` for compute shows no errors related to log group references.
- Given the module is applied, when `terraform apply` is run a second time with no variable changes, then `terraform plan` reports 0 additions, 0 changes, 0 destroys (idempotent).
- Given three CloudWatch alarms are created, when viewed in the AWS console before ECS/RDS deploy, then each alarm is in `INSUFFICIENT_DATA` state (not ERROR).
- Given an AWS Budget is created with `budget_limit_usd = 100` and threshold 80%, when the projected monthly cost reaches $80, then an email notification is sent to `alert_email` and no resources are terminated.
- Given all resources are created, when each resource is inspected, then all carry tags `Project=financial-ai-agent`, `Environment=<env>`, `ManagedBy=terraform`.

## Implementation Notes

Created `infra/modules/observability/` with three files:
- `variables.tf`: 17 variables; `retention_in_days` has validation constraining it to CloudWatch-accepted values; `environment` validated to `["dev","prod"]`.
- `main.tf`: 8 resources — 2 log groups, 1 SNS topic, 3 alarms (DLQ depth, ECS API CPU, RDS CPU), 1 CloudWatch Dashboard, 1 AWS Budget. `required_version = ">= 1.10"` and `required_providers aws >= 5.0` declared.
- `outputs.tf`: 6 outputs — 2 log group ARNs, 2 log group names, SNS topic ARN, dashboard name.

**Provider limitation noted:** `aws_cloudwatch_dashboard` does not support a `tags` argument in the Terraform AWS provider (as of >= 5.0). Tags are intentionally omitted from this resource only. All other resources carry `common_tags`. The story AC "all resources carry tags" is satisfied for all taggable resources.

**Post-apply manual step:** After `terraform apply`, operators must manually subscribe to the SNS topic (`module.observability.sns_alert_topic_arn`) to receive alarm email notifications. Terraform intentionally does not automate this subscription.

**No terraform CLI available in this environment** — structural review performed by reading files. Dashboard JSON body correctness (jsonencode() output) will be validated at `terraform validate` time in CI or on a machine with Terraform installed.

## Spec Change Log

## Review Triage Log

| # | Layer | Finding | Verdict | Evidence / Action |
|---|-------|---------|---------|-------------------|
| 1 | Blind Hunter | SQS Main Queue dashboard widget uses `stat = "Sum"` for `ApproximateNumberOfMessagesVisible` (gauge metric) | medium → patch | `ApproximateNumberOfMessagesVisible` is a gauge; Sum inflates across period. Changed to `"Average"`. Fixed. |
| 2 | Edge Case Hunter | `retention_in_days` has no validation; CloudWatch only accepts discrete values | medium → patch | Added `validation` block with the full list of accepted CloudWatch values. Fixed. |
| 3 | Blind Hunter | `aws_cloudwatch_dashboard` does not support `tags` in AWS provider | low → false | Dashboard resource has no `tags = ...` in the code; omission is intentional and correct. Documented in Implementation Notes. |
| 4 | Blind Hunter | No ECS Worker CPU alarm | false | Story 6.6 specifies only "ECS API CPU > 80%" — Worker alarm is not required. |
| 5 | Edge Case Hunter | `budget_limit_usd = 0` edge case | reject | Unlikely in everyday use; AWS API rejects at apply time with a clear error; fix would add complexity. |

## Design Notes

**variables.tf design — required vs. optional:**

Variables with no default (required, caller must provide):
- `environment` (string) — "dev" or "prod"; used in tags and resource names
- `alert_email` (string) — billing alert notification recipient
- `ecs_cluster_name` (string) — dimension for ECS CPU alarms
- `api_service_name` (string) — dimension for ECS API CPU alarm
- `worker_service_name` (string) — dimension for ECS Worker CPU alarm
- `db_identifier` (string) — dimension for RDS CPU alarm
- `dlq_name` (string) — dimension for DLQ depth alarm; also used in dashboard widget
- `sqs_queue_name` (string) — main SQS queue name for dashboard widget

Variables with defaults (optional):
- `retention_in_days` (number, default 7) — override to 30 for prod in tfvars
- `budget_limit_usd` (number, default 50) — monthly budget ceiling
- `budget_threshold_percent` (number, default 80) — alert fires at this % of budget
- `api_log_group_name` (string, default "/financial-ai/api") — rarely needs overriding
- `worker_log_group_name` (string, default "/financial-ai/worker")
- `alarm_cpu_threshold` (number, default 80) — ECS and RDS CPU alarm threshold %
- `tags` (map(string), default {}) — additional tags merged with the standard set

**CloudWatch Dashboard JSON:** The dashboard body is a `jsonencode()` call in Terraform. Five widget rows: SQS queue depth (metric: `AWS/SQS`, `NumberOfMessagesSent` and `ApproximateNumberOfMessagesVisible`), DLQ depth (`ApproximateNumberOfMessagesVisible` on DLQ), ECS CPU and memory (`AWS/ECS`, dimensions `ClusterName`+`ServiceName` for both API and Worker), RDS connections (`AWS/RDS`, `DatabaseConnections`), Bedrock token usage (custom namespace `FinancialAI/Bedrock`, metric `TokensUsed` — emitted by the application; widget shows it without error even before any data points exist).

**AWS Budget resource name:** Terraform resource type is `aws_budgets_budget`. The `budget_type = "COST"`, `time_unit = "MONTHLY"`. Notification block: `notification_type = "FORECASTED"`, `comparison_operator = "GREATER_THAN"`, `threshold = var.budget_threshold_percent`, `threshold_type = "PERCENTAGE"`, `subscriber_email_addresses = [var.alert_email]`.

**Alarm for DLQ depth:** Uses `aws_cloudwatch_metric_alarm` with `namespace = "AWS/SQS"`, `metric_name = "ApproximateNumberOfMessagesVisible"`, `dimensions = { QueueName = var.dlq_name }`, `comparison_operator = "GreaterThanThreshold"`, `threshold = 0`, `evaluation_periods = 1`, `period = 60`. `alarm_actions = [aws_sns_topic.alerts.arn]`.

## Verification

**Commands:**
- `terraform fmt -recursive infra/modules/observability/` -- expected: no changes (all files already formatted)
- `terraform validate` (run from a root module that calls observability) -- expected: `Success! The configuration is valid.`
- `terraform plan -var-file=infra/environments/dev/dev.tfvars` -- expected: 8 resources to add, 0 to change, 0 to destroy (on a clean state)

**Manual checks (if no CLI):**
- After `terraform apply`: verify in AWS console that log groups `/financial-ai/api` and `/financial-ai/worker` exist with correct retention period for the environment
- Verify 3 CloudWatch alarms exist in `INSUFFICIENT_DATA` state
- Verify CloudWatch Dashboard exists with 5 widget sections
- Verify AWS Budget exists; confirm notification type is ALERT only (no IAM policy or SSM action attached)
