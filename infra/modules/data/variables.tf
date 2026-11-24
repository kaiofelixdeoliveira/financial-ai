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

variable "vpc_id" {
  description = "ID of the VPC (from networking module output 'vpc_id')."
  type        = string
}

variable "private_subnet_ids" {
  description = "IDs of the 2 private subnets for RDS placement (from networking module output 'private_subnet_ids')."
  type        = list(string)

  validation {
    condition     = length(var.private_subnet_ids) == 2
    error_message = "Exactly 2 private subnet IDs are required for the RDS subnet group."
  }
}

variable "rds_security_group_id" {
  description = "ID of the RDS security group (from networking module output 'rds_security_group_id'). Allows port 5432 inbound from the ECS security group."
  type        = string
}

# ─── RDS ────────────────────────────────────────────────────────────────────

variable "db_engine_version" {
  description = "PostgreSQL engine version for the RDS instance."
  type        = string
  default     = "16.3"
}

variable "db_instance_class" {
  description = "RDS instance class (e.g. 'db.t3.micro' for dev, 'db.t3.medium' for prod)."
  type        = string
  default     = "db.t3.micro"
}

variable "db_name" {
  description = "Name of the initial database to create inside the RDS instance."
  type        = string
  default     = "financial_ai"

  validation {
    condition     = can(regex("^[a-zA-Z][a-zA-Z0-9_]{0,62}$", var.db_name))
    error_message = "db_name must start with a letter, contain only alphanumeric characters or underscores, and be at most 63 characters."
  }
}

variable "db_username" {
  description = "Master username for the RDS instance. The password is managed by RDS via Secrets Manager (manage_master_user_password = true). Reserved words (admin, postgres, rds, rdsadmin, public) are not allowed."
  type        = string
  default     = "dbadmin"

  validation {
    condition     = can(regex("^[a-zA-Z][a-zA-Z0-9_]{0,15}$", var.db_username))
    error_message = "db_username must start with a letter, contain only alphanumeric characters or underscores, and be at most 16 characters."
  }

  validation {
    condition     = !contains(["admin", "postgres", "rds", "rdsadmin", "public"], var.db_username)
    error_message = "db_username must not be an RDS-reserved word: admin, postgres, rds, rdsadmin, public."
  }
}

variable "db_allocated_storage" {
  description = "Allocated storage in GiB for the RDS instance."
  type        = number
  default     = 20

  validation {
    condition     = var.db_allocated_storage >= 20 && var.db_allocated_storage <= 65536
    error_message = "db_allocated_storage must be between 20 and 65536 GiB."
  }
}

variable "db_max_allocated_storage" {
  description = "Upper limit in GiB for RDS autoscaling. Set to 0 to disable autoscaling."
  type        = number
  default     = 100

  validation {
    condition     = var.db_max_allocated_storage == 0 || (var.db_max_allocated_storage >= var.db_allocated_storage && var.db_max_allocated_storage <= 65536)
    error_message = "db_max_allocated_storage must be 0 (disabled) or between db_allocated_storage and 65536 GiB."
  }
}

variable "db_multi_az" {
  description = "Enable Multi-AZ deployment for RDS high availability."
  type        = bool
  default     = false
}

variable "db_backup_retention_period" {
  description = "Number of days to retain automated RDS backups (0 disables backups; not recommended for prod)."
  type        = number
  default     = 7

  validation {
    condition     = var.db_backup_retention_period >= 0 && var.db_backup_retention_period <= 35
    error_message = "db_backup_retention_period must be between 0 and 35 days."
  }
}

variable "db_backup_window" {
  description = "Daily time range (UTC) for automated RDS backups, e.g. '03:00-04:00'. Must not overlap with db_maintenance_window."
  type        = string
  default     = "03:00-04:00"
}

variable "db_maintenance_window" {
  description = "Weekly time range (UTC) for RDS maintenance, e.g. 'Mon:04:00-Mon:05:00'. Must not overlap with db_backup_window."
  type        = string
  default     = "Mon:04:00-Mon:05:00"
}

variable "db_deletion_protection" {
  description = "Prevent accidental deletion of the RDS instance. Set to true in production."
  type        = bool
  default     = false
}

variable "db_skip_final_snapshot" {
  description = "Skip the final snapshot when destroying the RDS instance. Set to false in production."
  type        = bool
  default     = true
}

# ─── SQS ────────────────────────────────────────────────────────────────────

variable "sqs_visibility_timeout_seconds" {
  description = "Visibility timeout for the main SQS queue in seconds. Should be >= worker max processing time. Minimum 1 to ensure in-flight deduplication."
  type        = number
  default     = 300

  validation {
    condition     = var.sqs_visibility_timeout_seconds >= 1 && var.sqs_visibility_timeout_seconds <= 43200
    error_message = "sqs_visibility_timeout_seconds must be between 1 and 43200 (12 hours)."
  }
}

variable "sqs_message_retention_seconds" {
  description = "Duration in seconds for which SQS retains a message (main queue). Default 4 days. Must be greater than sqs_visibility_timeout_seconds to ensure messages reach the DLQ before expiring."
  type        = number
  default     = 345600

  validation {
    condition     = var.sqs_message_retention_seconds >= 60 && var.sqs_message_retention_seconds <= 1209600
    error_message = "sqs_message_retention_seconds must be between 60 and 1209600 (14 days)."
  }

  validation {
    condition     = var.sqs_message_retention_seconds > var.sqs_visibility_timeout_seconds
    error_message = "sqs_message_retention_seconds must be greater than sqs_visibility_timeout_seconds; otherwise messages expire in-flight before reaching maxReceiveCount=3 and are never routed to the DLQ."
  }
}

variable "sqs_dlq_message_retention_seconds" {
  description = "Duration in seconds for which SQS retains a message in the DLQ. Default 14 days."
  type        = number
  default     = 1209600

  validation {
    condition     = var.sqs_dlq_message_retention_seconds >= 60 && var.sqs_dlq_message_retention_seconds <= 1209600
    error_message = "sqs_dlq_message_retention_seconds must be between 60 and 1209600 (14 days)."
  }
}
