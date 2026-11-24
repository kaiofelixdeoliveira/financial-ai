# Deferred Work

Entries appended by bmad-build step-01 when multi-goal intent is split.

---

- source_spec: `_bmad-output/implementation-artifacts/spec-3-5-bedrock-configuration-langchain-aws-integration.md`
  summary: BEDROCK_REGION and AWS_DEFAULT_REGION are independent fields — document the intentional divergence and add a test that surfaces it
  evidence: An operator setting AWS_DEFAULT_REGION=eu-west-1 will get a Bedrock client silently using us-east-1 unless BEDROCK_REGION is also set; no comment or test makes this visible

- source_spec: `_bmad-output/implementation-artifacts/spec-3-5-bedrock-configuration-langchain-aws-integration.md`
  summary: No env-var override test for BEDROCK_MODEL_ID and BEDROCK_REGION in AppConfig
  evidence: Existing tests only exercise Python-level defaults; env-var loading path (used in ECS) is not directly covered for these two fields

- source_spec: `_bmad-output/implementation-artifacts/spec-2-4-query-proposal-status-endpoint-get-proposals-proposal_id.md`
  summary: Integration test for the full GET /proposals/{proposal_id} path (middleware → router → adapter → real repo → DB)
  evidence: Unit tests mock at use-case level; the _SessionAwareProposalRepo adapter path is untested. Requires Docker/testcontainers; deferred to a future integration test session.

- source_spec: none
  summary: Story 1.4 — Database Connection & Alembic Baseline (AsyncSession, connection pool, Alembic migration)
  evidence: Split from multi-goal intent "build all Epic 1 stories"; deferred pending completion of Stories 1.2 and 1.3

- source_spec: `_bmad-output/implementation-artifacts/spec-6-5-terraform-module-data-rds-sqs.md`
  summary: Enable RDS PostgreSQL log exports (postgresql, upgrade) to CloudWatch Logs via enabled_cloudwatch_logs_exports
  evidence: Omitted from Story 6.5 scope; PostgreSQL SQL errors and slow-query events are invisible without this. Belongs in Story 6.6 observability or a follow-up hardening story.

- source_spec: `_bmad-output/implementation-artifacts/spec-6-5-terraform-module-data-rds-sqs.md`
  summary: Add Enhanced Monitoring to RDS instance (monitoring_interval, monitoring_role_arn)
  evidence: OS-level metrics (CPU, memory, disk I/O at 1–60s granularity) absent; required for a financial workload. Belongs in Story 6.6 observability or a follow-up hardening story.

- source_spec: `_bmad-output/implementation-artifacts/spec-6-5-terraform-module-data-rds-sqs.md`
  summary: Add optional KMS CMK variable for SQS queue encryption (upgrade from sqs_managed_sse_enabled)
  evidence: PCI-DSS/SOC 2 compliance frameworks commonly require CMK-based encryption with auditable key rotation. Deferred as out of scope for initial module; future security hardening story.

- source_spec: `_bmad-output/implementation-artifacts/spec-6-5-terraform-module-data-rds-sqs.md`
  summary: Add db_ca_cert_identifier variable to pin RDS TLS CA certificate bundle
  evidence: Without pinning, application clients cannot reliably validate the server certificate chain against a specific CA. Security hardening story.

- source_spec: `_bmad-output/implementation-artifacts/spec-6-5-terraform-module-data-rds-sqs.md`
  summary: Guard final_snapshot_identifier uniqueness when db_skip_final_snapshot=false and destroy runs more than once
  evidence: Snapshot name collision causes destroy to fail with instance stuck in deleting state. Primary guard is deletion_protection=true in prod; timestamp-based suffix adds plan churn. Deferred.

- source_spec: none
  summary: Story 1.5 — API Service Entry Point & Health Checks (FastAPI lifespan, /health/live, /health/ready, OpenAPI)
  evidence: Split from multi-goal intent "build all Epic 1 stories"; deferred pending completion of Story 1.4

- source_spec: none
  summary: Story 1.6 — Worker Service Entry Point (async SQS polling loop, graceful SIGTERM/SIGINT shutdown)
  evidence: Split from multi-goal intent "build all Epic 1 stories"; deferred pending completion of Stories 1.2 and 1.3

- source_spec: none
  summary: Story 1.7 — API Authentication Middleware (X-API-Key header, 401 shape, /health exemption)
  evidence: Split from multi-goal intent "build all Epic 1 stories"; deferred pending completion of Story 1.5

- source_spec: none
  summary: Story 1.8 — Structured Logging & Observability Baseline (structlog JSON, trace_id/correlation_id, OpenTelemetry, sensitive-field scrubbing)
  evidence: Split from multi-goal intent "build all Epic 1 stories"; deferred pending completion of Stories 1.5 and 1.6

- source_spec: `_bmad-output/implementation-artifacts/spec-6-7-pipeline-ci-python-terraform-validation.md`
  summary: terraform-plan working-directory assumption — root main.tf location at infra/ vs infra/environments/dev/ is unresolved until parallel Terraform module sessions (6.1, 6.3, 6.6) complete
  evidence: ci.yml assumes a root Terraform module at infra/ with backend-config and var-file from infra/environments/dev/; if the actual root module lives at infra/environments/dev/, the working-directory and backend-config path in terraform-plan job need adjustment; acknowledged in spec Design Notes

- source_spec: `_bmad-output/implementation-artifacts/spec-6-3-terraform-module-networking.md`
  summary: VPC flow logs not provisioned in networking module
  evidence: aws_flow_log resource absent; for a financial-AI workload this is a compliance and incident-response gap; belongs in observability module (Story 6.6) or a dedicated security hardening story

- source_spec: `_bmad-output/implementation-artifacts/spec-6-3-terraform-module-networking.md`
  summary: Default VPC security group rules not explicitly managed
  evidence: AWS best practice requires the default SG to have no ingress/egress; an aws_default_security_group resource would enforce this; omitted as out-of-scope for Story 6.3

- source_spec: `_bmad-output/implementation-artifacts/spec-6-3-terraform-module-networking.md`
  summary: sqs_access-sg is functionally redundant while ecs-sg allows all outbound
  evidence: ecs-sg egress (0.0.0.0/0) overrides sqs-access-sg's port-443 restriction; proper fix is to tighten ecs-sg egress and add VPC Interface Endpoint for SQS, deferred post-MVP

- source_spec: `_bmad-output/implementation-artifacts/spec-2-1-credit-proposal-domain-entity-input-validation.md`
  summary: bool coercion for int fields — `True` (=1) and `False` (=0) are accepted by `num_installments` and `employment_tenure_months`
  evidence: BH-3 from step-04 Blind Hunter review; Pydantic v2 accepts bool as int by default; a `BeforeValidator` checking `isinstance(v, bool)` on those fields would close the gap; deferred as low-priority (domain layer never receives raw HTTP input)

- source_spec: `_bmad-output/implementation-artifacts/spec-2-1-credit-proposal-domain-entity-input-validation.md`
  summary: no test for caller-supplied `proposal_id`
  evidence: BH-7 from step-04 Blind Hunter review; spec states proposal_id is system-generated but does not prohibit a caller from passing one; a test verifying that an explicit UUID is accepted (and stored as-is) would document the intended behavior

- source_spec: `_bmad-output/implementation-artifacts/spec-2-1-credit-proposal-domain-entity-input-validation.md`
  summary: `proposal.py` has no `__all__`
  evidence: BH-9 from step-04 Blind Hunter review; `entities/__init__.py` re-exports CreditProposal and ProposalStatus via `__all__`, but the source module `proposal.py` itself has no `__all__`; low-priority cosmetic improvement

- source_spec: `_bmad-output/implementation-artifacts/spec-1-3-configuration-environment-management.md`
  summary: No test verifies that optional AppConfig fields can be overridden via environment variables
  evidence: BH-6 from step-04 review; spec only tests optional-field defaults; override code path is untested but unlikely to regress given pydantic-settings' well-tested env-loading logic

- source_spec: `_bmad-output/implementation-artifacts/spec-1-3-configuration-environment-management.md`
  summary: AppConfig has no get_config() / @lru_cache singleton pattern
  evidence: BH-7 from step-04 review; callers get a fresh env read on every AppConfig() call; add a cached factory when multiple call sites exist (Story 1.4+)

- source_spec: `_bmad-output/implementation-artifacts/spec-1-3-configuration-environment-management.md`
  summary: No extra="forbid" policy in SettingsConfigDict to catch typo'd env var names at startup
  evidence: BH-9 from step-04 review; pydantic-settings silently ignores unknown env vars; extra="forbid" would catch e.g. DATABSE_URL at startup; deferred because it may conflict with other env vars present in typical deployment environments

- source_spec: `_bmad-output/implementation-artifacts/spec-1-3-configuration-environment-management.md`
  summary: LOG_LEVEL accepts any string without validation; invalid values silently default to WARNING
  evidence: ECH-1 from step-04 review; Literal['DEBUG','INFO','WARNING','ERROR','CRITICAL'] would enforce values at startup; deferred as low-priority (invalid LOG_LEVEL causes degraded logging, not data loss)

- source_spec: `_bmad-output/implementation-artifacts/spec-1-3-configuration-environment-management.md`
  summary: Empty strings accepted for DATABASE_URL, API_KEY, and SQS_QUEUE_URL without validation error
  evidence: ECH-3/4 from step-04 review; Field(min_length=1) would catch empty-string misconfigurations at startup; deferred as beyond Story 1.3 spec scope

- source_spec: `_bmad-output/implementation-artifacts/spec-6-1-bootstrap-s3-state-bucket-oidc-provider.md`
  summary: HTTPS-only S3 bucket policy (aws:SecureTransport) not enforced
  evidence: BH #9 from step-04 review; aws_s3_bucket_policy with Deny on aws:SecureTransport=false is a CIS best practice; bucket is already fully private (block_public_policy=true) so risk is low; deferred as security hardening beyond bootstrap scope

- source_spec: `_bmad-output/implementation-artifacts/spec-6-1-bootstrap-s3-state-bucket-oidc-provider.md`
  summary: S3 access logging not configured on state bucket
  evidence: BH #8 from step-04 review; aws_s3_bucket_logging would record all S3 API calls for audit; deferred as out of bootstrap scope; candidate for a security hardening story

- source_spec: `_bmad-output/implementation-artifacts/spec-6-1-bootstrap-s3-state-bucket-oidc-provider.md`
  summary: No newer_noncurrent_versions cap in lifecycle noncurrent_version_expiration rule
  evidence: ECH #7 from step-04 review; rapid state churn can accumulate many noncurrent versions before 90-day expiry; newer_noncurrent_versions=10 would add a count ceiling; deferred as low-priority enhancement

- source_spec: `_bmad-output/implementation-artifacts/spec-6-1-bootstrap-s3-state-bucket-oidc-provider.md`
  summary: KMS alias AlreadyExistsException on re-bootstrap into same account/environment
  evidence: ECH #5 from step-04 review; re-running bootstrap in the same account fails if alias already exists; fix is an import block or lifecycle ignore_changes; deferred as low-probability edge case for bootstrap (run once per account/env)

- source_spec: `_bmad-output/implementation-artifacts/spec-6-1-bootstrap-s3-state-bucket-oidc-provider.md`
  summary: lifecycle_configuration resource has no explicit depends_on versioning resource
  evidence: ECH #4 from step-04 review; if versioning resource failed independently, noncurrent_version_expiration would be silently a no-op; Terraform DAG via resource references should prevent this in practice; deferred as extremely low probability

- source_spec: `_bmad-output/implementation-artifacts/spec-6-1-bootstrap-s3-state-bucket-oidc-provider.md`
  summary: No terraform.tfvars.example documenting required variable values
  evidence: BH #6 from step-04 review; operators must know to pass -var=environment=dev and -var=aws_region=us-east-1; README covers this but a tfvars.example would be an additional convenience

- source_spec: `_bmad-output/implementation-artifacts/spec-6-1-bootstrap-s3-state-bucket-oidc-provider.md`
  summary: infra/bootstrap not reached by CI terraform validate step (INTENT GAP — requires .github/ edit)
  evidence: VG finding from step-04 review; ci.yml find command targets infra/modules subdirs but infra/bootstrap is a root module with no subdirs — it gets zero items from find; bootstrap HCL changes will not be syntax-validated in CI; fix requires adding "[ -d infra/bootstrap ] && echo infra/bootstrap" to the validate loop in ci.yml; .github/ is out of scope for Story 6.1 — this MUST be addressed in Story 6.7 (CI pipeline) or a dedicated CI fix story

- source_spec: `_bmad-output/implementation-artifacts/spec-1-2-local-development-environment.md`
  summary: LocalStack healthcheck does not verify SQS queue exists before marking service_healthy
  evidence: BH-8/ECH-1/ECH-4 from step-04 review; `awslocal sqs list-queues` in healthcheck passes when LocalStack HTTP is responsive, which may precede the ready.d init script completing; api/worker stubs do not use SQS so no failure in Story 1.2; address in Stories 1.5/1.6 by tightening the healthcheck or using `awslocal sqs get-queue-url --queue-name ${SQS_QUEUE_NAME}`

- source_spec: `_bmad-output/implementation-artifacts/spec-1-2-local-development-environment.md`
  summary: No executable test for SQS queue creation in init-localstack.sh
  evidence: VG-2 from step-04 review; test_init_script_uses_queue_name_env_var is a source-text check; verifying queue creation requires a running LocalStack instance; add a CI smoke-test that brings up docker compose and calls aws sqs list-queues

- source_spec: `_bmad-output/implementation-artifacts/spec-3-3-credit-policy-domain-persistence.md`
  summary: Reject int inputs for CreditPolicy ratio/income fields (int silently coerces to Decimal)
  evidence: Passing max_debt_ratio=1 instead of Decimal("1") succeeds without error. Story 3.2 only guarded float; extending to non-Decimal types is consistent but deferred as a minor usability gap with low financial risk.

- source_spec: `_bmad-output/implementation-artifacts/spec-3-7-langgraph-stategraph-creditanalysisagent.md`
  summary: CreditAnalysisAgent.run() silently returns empty recommendation_text when graph exits without terminal AI message
  evidence: If recursion_limit is hit mid-tool-call or all messages are ToolMessages, recommendation_text becomes "". Story 3.8 Worker should raise or surface a sentinel so the analysis is marked FAILED rather than persisted blank.

- source_spec: `_bmad-output/implementation-artifacts/spec-3-7-langgraph-stategraph-creditanalysisagent.md`
  summary: No test verifying RunnableConfig(recursion_limit=20) is passed to graph.ainvoke()
  evidence: test_recursion_limit_is_twenty only checks the constant; a refactor removing the config kwarg would not be caught by unit tests. Low risk since it is a one-line check.

- source_spec: `_bmad-output/implementation-artifacts/spec-3-8-worker-sqs-consumer-idempotency-guard.md`
  summary: Analysis stuck in PROCESSING when final DB commit fails during update_status
  evidence: If the DB goes down after claim (PENDING→PROCESSING) but before update_status commits, the row is permanently stuck in PROCESSING; SQS redelivery is drained by the idempotency guard without updating status. Requires a recovery mechanism (e.g., timeout-based PROCESSING→PENDING reset, or a separate stuck-analysis reaper). Out of scope for Story 3.8.
