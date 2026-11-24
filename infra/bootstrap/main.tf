terraform {
  required_version = ">= 1.10"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }

  # After the first apply, run: terraform init -migrate-state
  # to move the bootstrap state into the bucket created below.
  # Until then, state is stored locally.
  backend "s3" {
    # Populated from infra/environments/<env>/backend-<env>.hcl
    # Example: terraform init -backend-config=../environments/dev/backend-dev.hcl
  }
}

provider "aws" {
  region = var.aws_region
}

data "aws_caller_identity" "current" {}

locals {
  bucket_name = "${var.bucket_name_prefix}-${var.environment}-${data.aws_caller_identity.current.account_id}"
  common_tags = {
    Project     = "financial-ai-agent"
    Environment = var.environment
    ManagedBy   = "terraform"
  }
}

# ─── KMS Customer-Managed Key ────────────────────────────────────────────────
# A CMK is used instead of the AWS-managed aws/s3 key so that plan-role and
# apply-role (Story 6.2) can be granted explicit kms: permissions via IAM
# policies without modifying the AWS-managed key policy.
# The key policy grants kms:* to the account root, enabling IAM-based access
# control for all roles—including those not yet created at bootstrap time.
resource "aws_kms_key" "terraform_state" {
  description             = "CMK for Terraform state bucket (${var.environment})"
  deletion_window_in_days = 30
  enable_key_rotation     = true

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid    = "EnableIAMUserPermissions"
        Effect = "Allow"
        Principal = {
          AWS = "arn:aws:iam::${data.aws_caller_identity.current.account_id}:root"
        }
        Action   = "kms:*"
        Resource = "*"
      }
    ]
  })

  tags = local.common_tags
}

resource "aws_kms_alias" "terraform_state" {
  name          = "alias/${var.bucket_name_prefix}-${var.environment}"
  target_key_id = aws_kms_key.terraform_state.key_id
}

# ─── S3 State Bucket ─────────────────────────────────────────────────────────
resource "aws_s3_bucket" "terraform_state" {
  bucket = local.bucket_name

  # Protect state from accidental destruction; removing this requires an
  # explicit operator action (terraform state rm or lifecycle override).
  lifecycle {
    prevent_destroy = true
  }

  tags = local.common_tags
}

resource "aws_s3_bucket_versioning" "terraform_state" {
  bucket = aws_s3_bucket.terraform_state.id

  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "terraform_state" {
  bucket = aws_s3_bucket.terraform_state.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm     = "aws:kms"
      kms_master_key_id = aws_kms_key.terraform_state.arn
    }
    bucket_key_enabled = true
  }
}

resource "aws_s3_bucket_public_access_block" "terraform_state" {
  bucket = aws_s3_bucket.terraform_state.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_lifecycle_configuration" "terraform_state" {
  bucket = aws_s3_bucket.terraform_state.id

  # Expire old non-current state versions after 90 days to control storage cost.
  rule {
    id     = "expire-noncurrent-versions"
    status = "Enabled"

    # Empty filter applies the rule to all objects in the bucket.
    filter {}

    noncurrent_version_expiration {
      noncurrent_days = 90
    }
  }

  # Abort incomplete multipart uploads to avoid orphaned part charges.
  rule {
    id     = "abort-incomplete-mpu"
    status = "Enabled"
    filter {}
    abort_incomplete_multipart_upload {
      days_after_initiation = 7
    }
  }
}

# ─── GitHub Actions OIDC Identity Provider ───────────────────────────────────
# Trust restrictions (which repos/events can assume which roles) live in IAM
# trust policies (Story 6.2). The OIDC provider itself places no restrictions.
#
# AWS no longer validates the thumbprint for token.actions.githubusercontent.com;
# validation is based on the audience (sts.amazonaws.com). The thumbprint below
# is the SHA-1 of the root CA and is supplied because the Terraform resource
# requires at least one entry.
resource "aws_iam_openid_connect_provider" "github_actions" {
  url = "https://token.actions.githubusercontent.com"

  client_id_list = ["sts.amazonaws.com"]

  # Thumbprint of the root CA for token.actions.githubusercontent.com.
  # AWS has deprecated thumbprint validation for this provider but the
  # resource requires at least one value.
  thumbprint_list = ["6938fd4d98bab03faadb97b34396831e3780aea1"]

  tags = local.common_tags
}
