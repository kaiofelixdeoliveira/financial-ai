---
title: 'Story 6.9 — Runbook: Rollback & Recovery'
type: 'chore'
created: '2026-11-03'
status: 'done'
route: 'oneshot'
review_loop_iteration: 0
context: []
baseline_commit: 'NO_VCS'
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** No operational runbook exists; any rollback or recovery requires improvised CLI commands with no standard procedure, creating risk of errors under pressure.

**Approach:** Create `docs/RUNBOOK.md` covering five operational scenarios: Bootstrap Procedure, ECS Application Rollback, RDS Point-in-Time Recovery, Terraform State Recovery, SQS DLQ Remediation, and Disaster Recovery (full environment rebuild). Each section provides exact commands with clearly identified placeholders. No credentials or real ARNs appear anywhere in the document.

</frozen-after-approval>

## Implementation Notes

Created `docs/RUNBOOK.md` covering all five required sections from Story 6.9 ACs plus SQS DLQ remediation from task brief.

Key decisions:
- File path: `docs/RUNBOOK.md` per epics.md AC (`docs/RUNBOOK.md` exists in the repository)
- All commands use `<placeholder>` notation; no real AWS account IDs, ARNs, or region strings
- OIDC roles referenced by name: `financial-ai-plan-role`, `financial-ai-apply-role`, `financial-ai-deploy-role`
- SQS DLQ section added (maxReceiveCount=3 architecture from spec-6-5)
- Explicit prohibition on `terraform destroy` in production documented
- Module apply order: bootstrap → networking → iam → observability → data → compute (per epic-6-context.md)

## Review Triage Log

| Finding | Verdict | Route | Evidence |
|---------|---------|-------|----------|
| Apply order contradiction (Section 6 vs Quick Reference) | high | patch | Section 6 had IAM (pos 2) before networking (pos 3); Quick Reference already used correct epics.md order (networking before IAM). Fixed: Section 6 now matches. |
| Worker confirm revision missing | medium | patch | Section 2 confirmed only API service revision. Fixed: added parallel `describe-services` command for Worker. |
| Redirect traffic — no mechanism specified | medium | patch | Step 1 said "update application configuration" with no path. Fixed: added standard Terraform-based path and emergency AWS CLI path (update task def env var, register revision, update service). |
| Back up current state before overwriting | medium | patch | Overwrite step had no prior save of the current state. Fixed: added `aws s3api get-object` backup step before the `aws s3 cp` restore. |
| DLQ ARN/URL lookup commands missing | medium | patch | `<dlq-url>` and `<dlq-arn>` used before any command showed how to get them. Fixed: added "Look up DLQ URL and ARN" subsection with `aws sqs get-queue-url` and `aws sqs get-queue-attributes --attribute-names QueueArn`. |
| CloudWatch log group names not specified | medium | patch | Common causes table referenced CloudWatch logs with no commands or log group names. Fixed: added "View Worker logs in CloudWatch" subsection with `aws logs tail` and `aws logs filter-log-events` using `/ecs/<project>-<environment>-worker` and `api` patterns. |
| Worker rollback + in-flight SQS messages | medium | patch | No guidance on message fate during Worker rollback. Fixed: added note before Worker update-service command explaining ECS graceful drain, 300s visibility timeout, and idempotency guard safety. |
| No escalation/incident communication section | low | reject | Out of spec scope — epics.md AC does not require it. Incident management is org-specific. Not fixing avoids scope expansion beyond story requirements. |
