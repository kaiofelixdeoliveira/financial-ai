# Runbook: Rollback & Recovery

Operational reference for rollback and recovery procedures in the Financial AI Agent AWS infrastructure. All commands use `<placeholder>` notation — substitute real values from GitHub Variables or Terraform outputs. No credentials, real ARNs, or account IDs appear in this document.

## IAM Roles Reference

These three OIDC roles are created by `infra/modules/iam/` and used throughout this runbook:

| Role | Purpose |
|------|---------|
| `financial-ai-plan-role` | CI only — `terraform plan` on PRs |
| `financial-ai-apply-role` | CD — `terraform apply` via `environment:production` gate |
| `financial-ai-deploy-role` | CD — Docker build/push (main branch) and ECS deploy (production environment) |

---

## 1. Bootstrap Procedure

Run this once per AWS account before the CI/CD pipelines can authenticate.

### Prerequisites

- AWS SSO configured and session active (`aws configure sso` + `aws sso login`)
- Terraform >= 1.10 installed
- AWS permissions: `AdministratorAccess` (bootstrap only — revoked after initial apply)
- Repository cloned; working directory at repo root

### Sequence

**Step 1 — Bootstrap S3 state and OIDC provider** (`infra/bootstrap/`)

```bash
terraform -chdir=infra/bootstrap init
terraform -chdir=infra/bootstrap plan -out=bootstrap.tfplan
terraform -chdir=infra/bootstrap apply bootstrap.tfplan
```

Note the outputs: `state_bucket_name` and `oidc_provider_arn`.

**Step 2 — Create IAM roles** (`infra/modules/iam/`)

```bash
terraform -chdir=infra/environments/<environment> \
  init -backend-config=backend-<environment>.hcl

terraform -chdir=infra/environments/<environment> \
  plan -var-file=<environment>.tfvars -out=iam.tfplan

terraform -chdir=infra/environments/<environment> \
  apply iam.tfplan
```

Note the outputs: `plan_role_arn`, `apply_role_arn`, `deploy_role_arn`.

**Step 3 — Configure GitHub Variables**

In the GitHub repository → Settings → Variables → Actions, create:

| Variable | Value |
|----------|-------|
| `PLAN_ROLE_ARN` | ARN of `financial-ai-plan-role` |
| `APPLY_ROLE_ARN` | ARN of `financial-ai-apply-role` |
| `DEPLOY_ROLE_ARN` | ARN of `financial-ai-deploy-role` |
| `AWS_REGION` | e.g. `us-east-1` |
| `ECR_REPOSITORY_NAME` | e.g. `financial-ai-dev` |
| `ECS_CLUSTER` | e.g. `financial-ai-dev` |
| `ECS_SERVICE_API` | e.g. `financial-ai-dev-api` |
| `ECS_SERVICE_WORKER` | e.g. `financial-ai-dev-worker` |
| `ECS_TASK_DEFINITION_API` | e.g. `financial-ai-dev-api` |
| `ECS_TASK_DEFINITION_WORKER` | e.g. `financial-ai-dev-worker` |

**Step 4 — Verify OIDC is configured**

```bash
aws iam list-open-id-connect-providers --region <region>
```

Expected output: one provider with URL `token.actions.githubusercontent.com`.

Open a PR in the repository. Confirm the `terraform-plan` job in `ci.yml` succeeds (authenticates via `financial-ai-plan-role`).

---

## 2. ECS Application Rollback

Use when a deployment causes regressions or service instability.

### Identify the previous task definition ARN

The CD pipeline (`cd.yml` `deploy` job) prints the active task definition ARN before deploying. To retrieve it from the pipeline run:

1. Open the GitHub Actions run that caused the issue.
2. Expand the `deploy` job → look for the `aws ecs describe-task-definition` step output.
3. Note the `taskDefinitionArn` value — this is the revision currently running before the bad deploy.

Alternatively, list the two most recent revisions:

```bash
aws ecs describe-task-definition \
  --task-definition <task-definition-family> \
  --query 'taskDefinition.taskDefinitionArn' \
  --region <region>
```

To list recent revisions:

```bash
aws ecs list-task-definitions \
  --family-prefix <task-definition-family> \
  --sort DESC \
  --region <region>
```

### Execute rollback — API service

```bash
aws ecs update-service \
  --cluster <cluster> \
  --service <service-api> \
  --task-definition <PREV_ARN_API> \
  --region <region>
```

### Execute rollback — Worker service

**Note on in-flight SQS messages:** ECS drains Worker tasks gracefully before stopping them. Any message currently being processed has a 300-second visibility timeout (5 minutes). If the Worker task is stopped before processing completes, the message becomes visible again after the timeout and is redelivered to the new Worker task. Redelivery is safe because the Worker's idempotency guard (`UPDATE credit_analysis SET status='PROCESSING' WHERE status='PENDING'`) prevents duplicate business effects.

```bash
aws ecs update-service \
  --cluster <cluster> \
  --service <service-worker> \
  --task-definition <PREV_ARN_WORKER> \
  --region <region>
```

### Verify rollback completed

```bash
aws ecs wait services-stable \
  --cluster <cluster> \
  --services <service-api> <service-worker> \
  --region <region>
```

This command blocks until both services reach a stable state (all tasks running the target revision) or times out after 10 minutes. Exit code 0 = success.

### Confirm running revision

API service:

```bash
aws ecs describe-services \
  --cluster <cluster> \
  --services <service-api> \
  --query 'services[0].deployments[0].taskDefinition' \
  --region <region>
```

Worker service:

```bash
aws ecs describe-services \
  --cluster <cluster> \
  --services <service-worker> \
  --query 'services[0].deployments[0].taskDefinition' \
  --region <region>
```

Both outputs should match `<PREV_ARN_API>` and `<PREV_ARN_WORKER>` respectively.

---

## 3. RDS Point-in-Time Recovery

### When to use PITR

- Application bug caused data corruption
- Failed database migration left data in inconsistent state
- Accidental bulk deletion or update

PITR is available within the `backup_retention_period` window (minimum 7 days in production, 1 day in dev).

### Create a manual snapshot before destructive operations

Always snapshot before running destructive Alembic migrations:

```bash
aws rds create-db-snapshot \
  --db-instance-identifier <db-instance-id> \
  --db-snapshot-identifier manual-pre-migration-<YYYYMMDD-HHMMSS> \
  --region <region>
```

Wait for the snapshot to complete:

```bash
aws rds wait db-snapshot-completed \
  --db-snapshot-identifier manual-pre-migration-<YYYYMMDD-HHMMSS> \
  --region <region>
```

### Restore to a point in time

This creates a **new** DB instance — the original instance continues running until you redirect traffic.

```bash
aws rds restore-db-instance-to-point-in-time \
  --source-db-instance-identifier <source-db-instance-id> \
  --target-db-instance-identifier <restored-db-instance-id> \
  --restore-time <ISO8601-timestamp> \
  --db-subnet-group-name <subnet-group-name> \
  --vpc-security-group-ids <rds-security-group-id> \
  --no-publicly-accessible \
  --region <region>
```

Example `--restore-time`: `2026-11-01T14:30:00Z`

Wait for the restored instance to be available:

```bash
aws rds wait db-instance-available \
  --db-instance-identifier <restored-db-instance-id> \
  --region <region>
```

### Redirect application traffic

The database endpoint is passed to ECS tasks as an environment variable in the task definition (all config via environment variables per AR-11). To redirect to the restored instance:

**Standard path (via Terraform + CD pipeline):**

1. Get the endpoint of the restored instance:
   ```bash
   aws rds describe-db-instances \
     --db-instance-identifier <restored-db-instance-id> \
     --query 'DBInstances[0].Endpoint.Address' \
     --region <region>
   ```
2. Update `db_endpoint` (or equivalent) in `infra/environments/<environment>/<environment>.tfvars` to the new endpoint.
3. Push to `main` and allow the CD pipeline to re-register the ECS task definition and deploy.

**Emergency path (direct AWS CLI, bypasses Terraform):**

1. Download the current task definition:
   ```bash
   aws ecs describe-task-definition \
     --task-definition <task-definition-family> \
     --query taskDefinition > task-def.json
   ```
2. Edit `task-def.json` — update the `DB_HOST` (or equivalent) environment variable value to the restored instance endpoint.
3. Register a new revision:
   ```bash
   aws ecs register-task-definition \
     --cli-input-json file://task-def.json \
     --region <region>
   ```
4. Deploy the new revision to the service (follow Section 2 rollback steps with the new ARN).
5. After stabilization, reconcile Terraform state so the emergency change is tracked.

**Then:**
- Run Alembic migrations if needed: `uv run alembic upgrade head`
- Validate data integrity before decommissioning the original instance.
- Decommission the original instance only after validation (set `deletion_protection = false` first in dev; in prod requires a Terraform change).

### Recovery time estimates

| Environment | Typical restore time |
|-------------|---------------------|
| dev | 15–30 minutes |
| prod | 30–60 minutes (varies with instance size and restore point distance) |

---

## 4. Terraform State Recovery

### List available state file versions

```bash
aws s3api list-object-versions \
  --bucket <state-bucket> \
  --prefix <environment>/terraform.tfstate \
  --region <region>
```

Identify the `VersionId` of the known-good state from the `LastModified` timestamp.

### Download a specific version for inspection

```bash
aws s3api get-object \
  --bucket <state-bucket> \
  --key <environment>/terraform.tfstate \
  --version-id <version-id> \
  terraform.tfstate.recovered \
  --region <region>
```

Inspect the file: `cat terraform.tfstate.recovered | python -m json.tool | head -50`

### Restore the recovered version as current state

First, back up the current (possibly corrupted) state so you can revert if the restored version is wrong:

```bash
aws s3api get-object \
  --bucket <state-bucket> \
  --key <environment>/terraform.tfstate \
  terraform.tfstate.current-backup \
  --region <region>
```

Then overwrite with the recovered version:

```bash
aws s3 cp terraform.tfstate.recovered \
  s3://<state-bucket>/<environment>/terraform.tfstate \
  --region <region>
```

Always run `terraform plan` after restoring state to confirm drift between state and real infrastructure before applying any changes.

### When to use `terraform import` vs state restore

| Situation | Action |
|-----------|--------|
| State file corrupted or accidentally deleted; infrastructure is intact | Restore state from S3 version |
| Resources created manually outside Terraform that need to be managed | `terraform import <resource_address> <resource_id>` |
| State and infrastructure are in sync but a specific resource drifted | `terraform refresh` then `terraform plan` |

### Stuck lock file

The project uses `use_lockfile = true` (S3 native locking — no DynamoDB). If a lock is orphaned after a failed pipeline run:

```bash
aws s3 rm \
  s3://<state-bucket>/<environment>/.terraform.tfstate.lock.info \
  --region <region>
```

**Warning:** Remove the lock only after confirming no Terraform process is running (check CI/CD pipeline status first).

---

## 5. SQS DLQ Remediation

Messages land in the DLQ after 3 failed delivery attempts (`maxReceiveCount = 3`).

### Look up DLQ URL and ARN

The DLQ name follows the pattern `<project>-<environment>-dlq`. Look up its URL and ARN before running other commands in this section:

```bash
# Get DLQ URL
aws sqs get-queue-url \
  --queue-name <project>-<environment>-dlq \
  --region <region>

# Get DLQ ARN (and main queue ARN)
aws sqs get-queue-attributes \
  --queue-url <dlq-url> \
  --attribute-names QueueArn \
  --region <region>

aws sqs get-queue-attributes \
  --queue-url <main-queue-url> \
  --attribute-names QueueArn \
  --region <region>
```

Use the returned ARN values as `<dlq-arn>` and `<main-queue-arn>` in subsequent commands.

### Check DLQ depth

```bash
aws sqs get-queue-attributes \
  --queue-url <dlq-url> \
  --attribute-names ApproximateNumberOfMessages \
  --region <region>
```

### Inspect a message without deleting it

```bash
aws sqs receive-message \
  --queue-url <dlq-url> \
  --max-number-of-messages 1 \
  --visibility-timeout 30 \
  --region <region>
```

Read the `Body` field. The SQS payload contains only `analysisId` and `proposalId` (per AR-04). Use these IDs to look up the corresponding records in the database and determine the root cause.

### Common causes

| Symptom | Likely cause |
|---------|-------------|
| Worker container restarted | Infrastructure issue; check CloudWatch logs for OOM/crash |
| `analysis_id` not in DB | Race condition or failed outbox relay |
| JSON parse error | Malformed message; inspect raw body |
| Application exception | Code bug; check Worker logs in CloudWatch |

### View Worker logs in CloudWatch

ECS task logs are written to CloudWatch under the log group `/ecs/<project>-<environment>-worker`:

```bash
aws logs tail /ecs/<project>-<environment>-worker \
  --follow \
  --since 1h \
  --region <region>
```

To search for errors around a specific time:

```bash
aws logs filter-log-events \
  --log-group-name /ecs/<project>-<environment>-worker \
  --start-time <epoch-ms> \
  --filter-pattern "ERROR" \
  --region <region>
```

Similarly for the API service, use log group `/ecs/<project>-<environment>-api`.

### Redrive messages from DLQ to main queue

Fix the root cause **before** redriving. Then:

```bash
aws sqs start-message-move-task \
  --source-arn <dlq-arn> \
  --destination-arn <main-queue-arn> \
  --max-number-of-messages-per-second 1 \
  --region <region>
```

Monitor progress:

```bash
aws sqs list-message-move-tasks \
  --source-arn <dlq-arn> \
  --region <region>
```

### Purge DLQ (discard unprocessable messages)

Use only when messages are confirmed unprocessable and their analyses have been marked FAILED in the database:

```bash
aws sqs purge-queue \
  --queue-url <dlq-url> \
  --region <region>
```

---

## 6. Disaster Recovery: Full Environment Rebuild

Use when an environment must be reconstructed from scratch (e.g. accidental account deletion, catastrophic infrastructure failure).

### Prerequisites

- S3 state bucket must exist (or be re-created manually first)
- Bootstrap has been run at least once (`financial-ai-plan-role`, `financial-ai-apply-role`, `financial-ai-deploy-role` exist)
- GitHub Variables are configured (see Section 1 — Bootstrap Procedure)

### Module apply order

Apply modules in this strict dependency order. Each apply requires `terraform plan` review before `apply`.

```
1. infra/bootstrap/             → S3 state bucket + OIDC provider (skip if state exists)
2. infra/modules/networking/    → VPC, subnets, security groups, NAT Gateway
3. infra/modules/iam/           → IAM OIDC roles (requires OIDC provider from bootstrap)
4. infra/modules/observability/ → CloudWatch log groups, Budget alarm
5. infra/modules/data/          → RDS PostgreSQL + SQS main queue + DLQ
6. infra/modules/compute/       → ECR, ECS cluster, task definitions, services
```

### Apply command template (per module)

```bash
terraform -chdir=infra/environments/<environment> \
  init -backend-config=backend-<environment>.hcl

terraform -chdir=infra/environments/<environment> \
  plan -var-file=<environment>.tfvars -out=tfplan

terraform -chdir=infra/environments/<environment> \
  apply tfplan
```

For modules applied in isolation during rebuild:

```bash
terraform -chdir=infra/modules/<module> \
  init -backend=false

terraform -chdir=infra/modules/<module> validate
```

### Post-rebuild checklist

- [ ] All ECS services show `RUNNING` desired count matching actual count
- [ ] RDS instance status is `available`
- [ ] SQS queues are visible and DLQ depth is 0
- [ ] GitHub Actions CI workflow passes on a new PR
- [ ] GitHub Actions CD workflow completes on a push to `main`
- [ ] Application health endpoint responds: `GET /health → 200 OK`

### Critical: `terraform destroy` is NEVER run in production

In production, **never** run `terraform destroy`. To remove a resource:

1. Remove the resource declaration from the Terraform configuration.
2. Run `terraform plan` to confirm only the intended resource is marked for deletion.
3. Run `terraform apply` through the CD pipeline with the `environment:production` gate approval.

Running `terraform destroy` in production would delete all infrastructure including the RDS instance. Even with `deletion_protection = true`, this is irreversible for most resources. Always reconcile production state via `terraform apply` with explicit resource removal.

---

## Quick Reference

| Scenario | Section | Key command |
|----------|---------|-------------|
| Deploy caused regression | §2 ECS Rollback | `aws ecs update-service --task-definition <PREV_ARN>` |
| Data corruption | §3 RDS PITR | `aws rds restore-db-instance-to-point-in-time` |
| State file corrupted | §4 State Recovery | `aws s3api get-object --version-id <id>` |
| Messages stuck in DLQ | §5 SQS DLQ | `aws sqs start-message-move-task` |
| Rebuild from scratch | §6 DR | Apply order: bootstrap → networking → iam → observability → data → compute |
| First-time setup | §1 Bootstrap | `infra/bootstrap/` then `infra/modules/iam/` |
