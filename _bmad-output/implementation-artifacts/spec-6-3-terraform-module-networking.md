---
title: 'Terraform Module — Networking'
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

**Problem:** No networking infrastructure exists for the Financial AI Agent. ECS Fargate services, the ALB, and RDS all require a VPC with public/private subnet isolation, controlled internet egress, and security groups that enforce least-privilege traffic rules.

**Approach:** Create `infra/modules/networking/` as a self-contained Terraform module (variables.tf, main.tf, outputs.tf) that provisions the complete network layer — VPC, subnets, IGW, single-AZ NAT Gateway (MVP), route tables, and four security groups — and exports all resource IDs required by downstream compute and database modules.

## Boundaries & Constraints

**Always:**
- Terraform >= 1.10 resource syntax; all resources tagged `Project`, `Environment`, `ManagedBy=terraform`
- Exactly 2 public subnets (ALB) and 2 private subnets (ECS + RDS) across exactly 2 AZs
- Single NAT Gateway in AZ-1 (public_subnet[0]) per MVP decision (AD-18 deferred section)
- Security group egress rules must be explicit — no implicit AWS defaults
- All outputs needed by `compute` and `database` modules must be present

**Never:**
- No route tables or security group rules that allow direct internet ingress to private subnets or RDS
- No multi-AZ NAT Gateway (deferred post-MVP)
- No VPC Endpoints provisioned in this module (post-MVP)
- No environments directory created — cost documentation goes in the module via comments
- Do not touch `infra/bootstrap/`, `infra/modules/observability/`, or any non-networking path

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| Happy path apply | Valid vars (environment, vpc_cidr, AZs, subnet CIDRs, app_port) | VPC + 4 subnets + IGW + NAT + 2 route tables + 4 route table assocs + 4 SGs created | Terraform exits 0 |
| Validate only | Module files present, no AWS credentials | `terraform validate` succeeds, all variable references resolve | Exit 0, no apply |
| Missing required var | `availability_zones` not provided | Terraform plan errors: variable required | Terraform exits 1 with variable error |
| Wrong env value | `environment = "staging"` | Validation block rejects it with clear message | Terraform exits 1 |
| Wrong subnet count | `public_subnet_cidrs = ["10.0.1.0/24"]` (only 1) | Validation block rejects: exactly 2 required | Terraform exits 1 |

</frozen-after-approval>

## Code Map

- `infra/modules/networking/variables.tf` — NEW: all input variables (project, environment, vpc_cidr, public_subnet_cidrs, private_subnet_cidrs, availability_zones, app_port)
- `infra/modules/networking/main.tf` — NEW: VPC, 2 public subnets, 2 private subnets, IGW, EIP, NAT GW (AZ-1 only), 2 route tables, 4 route table associations, 4 security groups (alb-sg, ecs-sg, rds-sg, sqs-access-sg)
- `infra/modules/networking/outputs.tf` — NEW: vpc_id, vpc_cidr_block, public_subnet_ids, private_subnet_ids, internet_gateway_id, nat_gateway_id, alb_security_group_id, ecs_security_group_id, rds_security_group_id, sqs_access_security_group_id
- `infra/modules/networking/` — entire new directory; no existing files to preserve or avoid

## Tasks & Acceptance

**Execution:**
- [x] `infra/modules/networking/variables.tf` — CREATE — declare all input variables with descriptions, types, validation blocks, and inline cost comment for NAT Gateway
- [x] `infra/modules/networking/main.tf` — CREATE — declare all networking resources: VPC, subnets, IGW, EIP, NAT GW, route tables, route table associations, security groups with explicit ingress/egress rules; use `locals` block for common_tags
- [x] `infra/modules/networking/outputs.tf` — CREATE — export all resource IDs required by downstream modules (compute + database)

**Acceptance Criteria:**
- Given the module files exist, when `terraform validate` runs from `infra/modules/networking/`, then it exits 0 with no errors
- Given `terraform fmt -check` runs on the module, then all files are already correctly formatted (exit 0)
- Given valid inputs are provided, when `terraform plan` is executed, then the plan shows exactly: 1 VPC, 2 public subnets, 2 private subnets, 1 IGW, 1 EIP, 1 NAT Gateway (in AZ index 0), 2 route tables, 4 route table associations, 4 security groups
- Given the module is applied, when downstream compute module references `module.networking.ecs_security_group_id`, then the value is a valid AWS security group ID
- Given the RDS security group, when its ingress rules are inspected, then only port 5432 from `ecs_security_group_id` is allowed — no CIDR-based rules
- Given the `alb-sg`, when traffic arrives on port 80 or 443 from `0.0.0.0/0`, then it is allowed; all other inbound ports are denied
- Given the `ecs-sg`, when traffic arrives on `var.app_port` from `alb-sg`, then it is allowed; direct internet ingress is denied
- Given `environment = "staging"` is passed, then Terraform plan fails with a validation error
- Given only 1 CIDR is passed for `public_subnet_cidrs`, then Terraform plan fails with a validation error
- Given the NAT Gateway resource, then it is attached to `aws_subnet.public[0]` (AZ index 0 only — single-AZ MVP)
- Given all four security groups, then each has `ManagedBy=terraform` tag

## Implementation Notes

All three files created at `infra/modules/networking/` (variables.tf, main.tf, outputs.tf).

**Resource count:** The module declares 18 resources: 1 VPC + 2 public subnets + 2 private subnets + 1 IGW + 1 EIP + 1 NAT GW + 1 public RT + 1 private RT + 2 public RT associations + 2 private RT associations + 4 security groups. (Verification command in this spec incorrectly states 15 — the correct count is 18.)

**EIP domain:** Used `domain = "vpc"` (AWS provider v4+ syntax). Older `vpc = true` attribute is deprecated.

**Inline SG rules:** Security group ingress/egress rules are declared inline in each `aws_security_group` resource. This is valid and simpler than separate `aws_security_group_rule` resources for a module this size.

**I/O Matrix coverage note:** Rows 3–5 (missing required var, wrong env, wrong subnet count) are verified by Terraform's built-in variable validation at `terraform plan` time. There are no separate test files for a Terraform module — `terraform validate` + plan with invalid variables serves as the test harness. Rows 1–2 require AWS credentials to verify; structural validity is confirmed via `terraform validate`.

**`sqs-access-sg` has no ingress rules** — this is intentional. It is applied alongside `ecs-sg` on Worker tasks. `ecs-sg` governs inbound; `sqs-access-sg` only restricts outbound to port 443.

## Spec Change Log

## Review Triage Log

**Pass 1 — 2026-11-01**

| Layer | Finding | Verdict | Route | Evidence |
|---|---|---|---|---|
| blind-hunter | NAT cost comment between unrelated vars in variables.tf | low | patch-applied | Moved to main.tf beside aws_nat_gateway resource |
| blind-hunter | RDS egress allows 0.0.0.0/0 | medium | patch-applied | Changed to var.vpc_cidr; RDS in private subnet has no legitimate internet egress need |
| blind-hunter | No cross-variable length-consistency validation | false | rejected | Each var independently validates length == 2; a 3-element list fails its own variable's validation |
| blind-hunter | No VPC flow logs | medium | deferred | Out of scope; observability module (Story 6.6) is the correct home |
| blind-hunter | Default VPC SG not managed | low | deferred | Out of scope; AWS best-practice hardening not in Story 6.3 AC |
| blind-hunter | No output for NAT EIP public IP | low | patch-applied | Added nat_eip_public_ip output |
| blind-hunter | Static SG name vs name_prefix+create_before_destroy | low | rejected | SG renames are rare; fix adds lifecycle blocks to 4 SGs — complexity exceeds low-severity benefit |
| blind-hunter | sqs_access SG redundant given ecs-sg all-outbound | low | deferred | Required by AC; ecs-sg egress tightening is post-MVP alongside VPC Endpoints |
| edge-case-hunter | Identical AZ names pass validation | medium | patch-applied | Added distinct() check on availability_zones |
| edge-case-hunter | app_port has no bounds validation | medium | patch-applied | Added validation: app_port >= 1 && <= 65535 |
| edge-case-hunter | vpc_cidr has no format validation | medium | patch-applied | Added can(cidrnetmask(var.vpc_cidr)) |
| edge-case-hunter | Subnet CIDRs can be outside vpc_cidr | medium | patch-applied | Added lifecycle preconditions using cidrcontains() on both subnet resources |
| edge-case-hunter | Public/private CIDRs can be identical | medium | patch-applied | Added setintersection check on private_subnet_cidrs |
| verification-gap | Missing terraform { required_version/required_providers } block | medium | patch-applied | Added terraform block with >= 1.10 and aws >= 5.0 at top of main.tf |

## Design Notes

**Single route table for all private subnets:** Both private subnets share one route table pointing to the single NAT Gateway. This is the correct MVP pattern — traffic from either private subnet exits through AZ-1's NAT. If the NAT AZ goes down, private subnet egress is unavailable. Multi-AZ NAT (one per AZ, one route table per AZ) is the post-MVP upgrade path.

**`sqs-access-sg` purpose:** The Worker ECS task connects to SQS (an AWS-managed service) over the public internet via HTTPS. The `sqs-access-sg` enforces that this outbound path is port 443 only. In production, a VPC Interface Endpoint for SQS is the preferred path (removes NAT cost for SQS traffic), but this is deferred post-MVP.

**No IPv6:** IPv4 only for MVP. VPC is single-stack. No changes needed to add IPv6 later since subnets can be updated.

## Verification

**Commands:**
- `terraform fmt -check infra/modules/networking/` -- expected: exit 0, no diff output
- `terraform validate` (run from `infra/modules/networking/` with a minimal `versions.tf` providing the AWS provider) -- expected: "Success! The configuration is valid."
- `terraform plan -var='environment=dev' -var='availability_zones=["us-east-1a","us-east-1b"]'` -- expected: plan shows 15 resources to add (1 VPC + 4 subnets + 1 IGW + 1 EIP + 1 NAT GW + 2 RTs + 4 RT assocs + 4 SGs)

**Manual checks (if no CLI):**
- Verify `outputs.tf` exports exactly: `vpc_id`, `vpc_cidr_block`, `public_subnet_ids`, `private_subnet_ids`, `internet_gateway_id`, `nat_gateway_id`, `alb_security_group_id`, `ecs_security_group_id`, `rds_security_group_id`, `sqs_access_security_group_id`
- Verify `main.tf` has no hard-coded CIDRs — all values come from `var.*`
- Verify `rds-sg` ingress uses `security_groups = [aws_security_group.ecs.id]`, not a CIDR block
