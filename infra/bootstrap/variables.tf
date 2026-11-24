variable "environment" {
  type        = string
  description = "Deployment environment (dev or prod)."
  validation {
    condition     = contains(["dev", "prod"], var.environment)
    error_message = "environment must be 'dev' or 'prod'."
  }
}

variable "aws_region" {
  type        = string
  description = "AWS region where the state bucket and OIDC provider are created."

  validation {
    condition     = can(regex("^[a-z]{2}-[a-z]+-[0-9]+$", var.aws_region))
    error_message = "aws_region must be a valid AWS region format, e.g. us-east-1 or ap-southeast-2."
  }
}

variable "bucket_name_prefix" {
  type        = string
  description = "Prefix for the S3 state bucket name. Account ID and environment are appended automatically."
  default     = "financial-ai-tfstate"

  validation {
    condition     = can(regex("^[a-z0-9][a-z0-9-]{0,36}$", var.bucket_name_prefix))
    error_message = "bucket_name_prefix must be lowercase alphanumeric and hyphens, starting with a letter/digit, max 37 chars."
  }
}
