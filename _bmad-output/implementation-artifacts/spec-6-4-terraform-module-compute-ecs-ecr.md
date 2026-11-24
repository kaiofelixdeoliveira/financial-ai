# Spec: Story 6.4 — Terraform Module: Compute (ECS + ECR)

**Status:** done

## Overview

Creates the `infra/modules/compute/` Terraform module that provisions:
- AWS ECR repository with image scanning and lifecycle policy
- ECS Fargate cluster
- Two ECS task definitions: API (port 8000) and Worker
- Two ECS services: API and Worker (no ALB in this module — ALB handled by networking module consumers)
- IAM execution role for ECS tasks (log delivery + ECR pull)
- IAM task roles for API and Worker (application-level AWS permissions)

## Input Dependencies

| Source | Outputs consumed |
|---|---|
| `infra/modules/networking/` | `vpc_id`, `private_subnet_ids`, `ecs_security_group_id`, `sqs_access_security_group_id` |
| `infra/modules/observability/` | `api_log_group_name`, `worker_log_group_name` |

## Files

- `infra/modules/compute/variables.tf` — 18 input variables
- `infra/modules/compute/main.tf` — 10 resources
- `infra/modules/compute/outputs.tf` — 8 outputs

## Resources (10 total)

| Resource | Name pattern |
|---|---|
| `aws_ecr_repository` | `<project>-<environment>` |
| `aws_ecr_lifecycle_policy` | attached to ECR repo |
| `aws_ecs_cluster` | `<project>-<environment>` |
| `aws_iam_role` (execution role) | `<project>-<environment>-ecs-execution-role` |
| `aws_iam_role_policy_attachment` | AmazonECSTaskExecutionRolePolicy |
| `aws_iam_role` (task role — shared API+Worker base) | `<project>-<environment>-ecs-task-role` |
| `aws_ecs_task_definition` (API) | `<project>-<environment>-api` |
| `aws_ecs_task_definition` (Worker) | `<project>-<environment>-worker` |
| `aws_ecs_service` (API) | `<project>-<environment>-api` |
| `aws_ecs_service` (Worker) | `<project>-<environment>-worker` |

## Outputs (8 total)

| Output | Description |
|---|---|
| `ecr_repository_url` | Full ECR URL for Docker push/pull |
| `ecr_repository_arn` | ARN of the ECR repository |
| `ecs_cluster_id` | ECS cluster ID |
| `ecs_cluster_name` | ECS cluster name |
| `api_service_name` | ECS API service name |
| `worker_service_name` | ECS Worker service name |
| `ecs_execution_role_arn` | ARN of the ECS execution role |
| `ecs_task_role_arn` | ARN of the shared ECS task role |

## Key Design Decisions

1. **No hardcoded image tags** — `image_tag` variable (default `"latest"` for dev bootstrapping but overridden in CD pipeline with commit SHA per epic-6-context.md)
2. **Fargate only** — no EC2 launch type
3. **Worker has no port mappings** — Worker pulls from SQS; no inbound traffic
4. **Worker security groups** — attaches both `ecs_security_group_id` and `sqs_access_security_group_id` per networking module notes
5. **API security groups** — attaches `ecs_security_group_id` only
6. **ECR lifecycle policy** — keeps last 10 tagged images, expires untagged after 1 day
7. **IAM execution role** — uses AWS-managed `AmazonECSTaskExecutionRolePolicy`
8. **IAM task role** — empty trust principal for now; specific permissions added per service story (SQS access, Secrets Manager, etc.)
9. **Log driver** — `awslogs` pointing to log group names from observability module
10. **ECS service deployment** — `REPLICA` strategy, `desired_count` variable

## Terraform Version

`>= 1.10` with `hashicorp/aws >= 5.0`
