variable "environment" {
  description = "Deployment environment (dev or prod). Used in resource tags."
  type        = string

  validation {
    condition     = contains(["dev", "prod"], var.environment)
    error_message = "environment must be 'dev' or 'prod'."
  }
}

variable "aws_region" {
  description = "AWS region where resources are provisioned."
  type        = string
}

variable "retention_in_days" {
  description = "CloudWatch Log Group retention period in days. Recommended: 7 for dev, 30 for prod."
  type        = number
  default     = 7

  validation {
    condition = contains(
      [1, 3, 5, 7, 14, 30, 60, 90, 120, 150, 180, 365, 400, 545, 731, 1096, 1827, 2192, 2557, 2922, 3288, 3653],
      var.retention_in_days
    )
    error_message = "retention_in_days must be one of the values accepted by CloudWatch Log Groups: 1, 3, 5, 7, 14, 30, 60, 90, 120, 150, 180, 365, 400, 545, 731, 1096, 1827, 2192, 2557, 2922, 3288, 3653."
  }
}

variable "api_log_group_name" {
  description = "CloudWatch Log Group name for the API service."
  type        = string
  default     = "/financial-ai/api"
}

variable "worker_log_group_name" {
  description = "CloudWatch Log Group name for the Worker service."
  type        = string
  default     = "/financial-ai/worker"
}

variable "ecs_cluster_name" {
  description = "ECS cluster name. Used as a CloudWatch metric dimension for ECS CPU alarms."
  type        = string
}

variable "api_service_name" {
  description = "ECS service name for the API. Used as a CloudWatch metric dimension."
  type        = string
}

variable "worker_service_name" {
  description = "ECS service name for the Worker. Used as a CloudWatch metric dimension."
  type        = string
}

variable "db_identifier" {
  description = "RDS DB instance identifier. Used as a CloudWatch metric dimension for the RDS CPU alarm."
  type        = string
}

variable "sqs_queue_name" {
  description = "Main SQS queue name. Used in CloudWatch Dashboard widgets."
  type        = string
}

variable "dlq_name" {
  description = "SQS Dead Letter Queue name. Used in DLQ depth alarm and dashboard widgets."
  type        = string
}

variable "alarm_cpu_threshold" {
  description = "CPU utilization percentage threshold for ECS and RDS CloudWatch alarms."
  type        = number
  default     = 80
}

variable "alert_email" {
  description = "Email address to receive AWS Budget and alarm notifications."
  type        = string
}

variable "budget_limit_usd" {
  description = "Monthly AWS Budget limit in USD."
  type        = number
  default     = 50
}

variable "budget_threshold_percent" {
  description = "Percentage of monthly budget at which a FORECASTED alert notification is sent."
  type        = number
  default     = 80
}

variable "tags" {
  description = "Additional tags to merge with the standard resource tags."
  type        = map(string)
  default     = {}
}
