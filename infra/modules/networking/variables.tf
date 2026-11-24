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

variable "vpc_cidr" {
  description = "CIDR block for the VPC (e.g. '10.0.0.0/16')."
  type        = string
  default     = "10.0.0.0/16"

  validation {
    condition     = can(cidrnetmask(var.vpc_cidr))
    error_message = "vpc_cidr must be a valid CIDR block (e.g. '10.0.0.0/16')."
  }
}

variable "public_subnet_cidrs" {
  description = "CIDR blocks for the 2 public subnets (ALB), one per AZ."
  type        = list(string)
  default     = ["10.0.1.0/24", "10.0.2.0/24"]

  validation {
    condition     = length(var.public_subnet_cidrs) == 2
    error_message = "Exactly 2 public subnet CIDRs are required."
  }
}

variable "private_subnet_cidrs" {
  description = "CIDR blocks for the 2 private subnets (ECS + RDS), one per AZ."
  type        = list(string)
  default     = ["10.0.11.0/24", "10.0.12.0/24"]

  validation {
    condition     = length(var.private_subnet_cidrs) == 2
    error_message = "Exactly 2 private subnet CIDRs are required."
  }

  validation {
    condition     = length(setintersection(toset(var.private_subnet_cidrs), toset(var.public_subnet_cidrs))) == 0
    error_message = "private_subnet_cidrs and public_subnet_cidrs must not share identical CIDR blocks."
  }
}

variable "availability_zones" {
  description = "Two distinct AWS availability zone names for subnet distribution (e.g. ['us-east-1a', 'us-east-1b'])."
  type        = list(string)

  validation {
    condition     = length(var.availability_zones) == 2
    error_message = "Exactly 2 availability zones are required."
  }

  validation {
    condition     = length(distinct(var.availability_zones)) == 2
    error_message = "availability_zones must contain 2 distinct zone names; duplicates would place both subnets in the same AZ."
  }
}

variable "app_port" {
  description = "TCP port the ECS application containers listen on. Used in the ecs-sg ingress rule from alb-sg."
  type        = number
  default     = 8000

  validation {
    condition     = var.app_port >= 1 && var.app_port <= 65535
    error_message = "app_port must be a valid TCP port number between 1 and 65535."
  }
}
