variable "project" {
  description = "Project name used in resource naming and tags."
  type        = string
  default     = "financial-ai"
}

variable "environment" {
  description = "Deployment environment. Must be 'dev' or 'prod'."
  type        = string

  validation {
    condition     = contains(["dev", "prod"], var.environment)
    error_message = "environment must be 'dev' or 'prod'."
  }
}

variable "aws_region" {
  description = "AWS region used for the awslogs log driver configuration."
  type        = string
}

# ── Networking inputs (from infra/modules/networking outputs) ──────────────────

variable "vpc_id" {
  description = "VPC ID. Sourced from networking module output 'vpc_id'."
  type        = string
}

variable "private_subnet_ids" {
  description = "List of 2 private subnet IDs for ECS task placement. Sourced from networking module output 'private_subnet_ids'."
  type        = list(string)

  validation {
    condition     = length(var.private_subnet_ids) == 2
    error_message = "Exactly 2 private subnet IDs are required."
  }
}

variable "ecs_security_group_id" {
  description = "Security group ID for ECS tasks (allows app_port from ALB, all outbound). Sourced from networking module output 'ecs_security_group_id'."
  type        = string
}

variable "sqs_access_security_group_id" {
  description = "Security group ID for SQS HTTPS outbound access. Attached to Worker tasks only. Sourced from networking module output 'sqs_access_security_group_id'."
  type        = string
}

# ── Observability inputs (from infra/modules/observability outputs) ────────────

variable "api_log_group_name" {
  description = "CloudWatch Log Group name for the API service. Sourced from observability module output 'api_log_group_name'."
  type        = string
}

variable "worker_log_group_name" {
  description = "CloudWatch Log Group name for the Worker service. Sourced from observability module output 'worker_log_group_name'."
  type        = string
}

# ── ECR ───────────────────────────────────────────────────────────────────────

variable "ecr_image_tag_mutability" {
  description = "Image tag mutability setting for the ECR repository. MUTABLE allows tag overwrites; IMMUTABLE enforces unique tags."
  type        = string
  default     = "MUTABLE"

  validation {
    condition     = contains(["MUTABLE", "IMMUTABLE"], var.ecr_image_tag_mutability)
    error_message = "ecr_image_tag_mutability must be 'MUTABLE' or 'IMMUTABLE'."
  }
}

variable "ecr_lifecycle_keep_count" {
  description = "Number of tagged images to retain in ECR. Images beyond this count are expired, oldest first."
  type        = number
  default     = 10

  validation {
    condition     = var.ecr_lifecycle_keep_count >= 1 && var.ecr_lifecycle_keep_count <= 100
    error_message = "ecr_lifecycle_keep_count must be between 1 and 100."
  }
}

# ── ECS task sizing ───────────────────────────────────────────────────────────

variable "api_cpu" {
  description = "CPU units for the API ECS task definition (256, 512, 1024, 2048, 4096)."
  type        = number
  default     = 512

  validation {
    condition     = contains([256, 512, 1024, 2048, 4096], var.api_cpu)
    error_message = "api_cpu must be a valid Fargate CPU value: 256, 512, 1024, 2048, or 4096."
  }
}

variable "api_memory" {
  description = "Memory (MiB) for the API ECS task definition. Must be compatible with api_cpu."
  type        = number
  default     = 1024

  validation {
    condition     = var.api_memory >= 512 && var.api_memory <= 30720
    error_message = "api_memory must be between 512 MiB and 30720 MiB."
  }
}

variable "worker_cpu" {
  description = "CPU units for the Worker ECS task definition (256, 512, 1024, 2048, 4096)."
  type        = number
  default     = 256

  validation {
    condition     = contains([256, 512, 1024, 2048, 4096], var.worker_cpu)
    error_message = "worker_cpu must be a valid Fargate CPU value: 256, 512, 1024, 2048, or 4096."
  }
}

variable "worker_memory" {
  description = "Memory (MiB) for the Worker ECS task definition. Must be compatible with worker_cpu."
  type        = number
  default     = 512

  validation {
    condition     = var.worker_memory >= 512 && var.worker_memory <= 30720
    error_message = "worker_memory must be between 512 MiB and 30720 MiB."
  }
}

# ── ECS service sizing ────────────────────────────────────────────────────────

variable "api_desired_count" {
  description = "Desired number of API ECS task replicas."
  type        = number
  default     = 1

  validation {
    condition     = var.api_desired_count >= 0
    error_message = "api_desired_count must be non-negative."
  }
}

variable "worker_desired_count" {
  description = "Desired number of Worker ECS task replicas."
  type        = number
  default     = 1

  validation {
    condition     = var.worker_desired_count >= 0
    error_message = "worker_desired_count must be non-negative."
  }
}

# ── Image ─────────────────────────────────────────────────────────────────────

variable "image_tag" {
  description = "Docker image tag to deploy. Use 'latest' only for local dev bootstrapping; CI/CD pipelines should pass the commit SHA (e.g. 'abc1234')."
  type        = string
  default     = "latest"
}

variable "app_port" {
  description = "TCP port the API container listens on. Must match the networking module's app_port."
  type        = number
  default     = 8000

  validation {
    condition     = var.app_port >= 1 && var.app_port <= 65535
    error_message = "app_port must be a valid TCP port number between 1 and 65535."
  }
}
