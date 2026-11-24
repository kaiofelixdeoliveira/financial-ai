variable "github_repository" {
  type        = string
  description = "GitHub repository in 'owner/repo' format. Scopes OIDC trust to this repository only."

  validation {
    condition     = can(regex("^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$", var.github_repository))
    error_message = "github_repository must be in 'owner/repo' format, e.g. 'myorg/financial-ai-agent'."
  }
}

locals {
  # Base OIDC subject prefix shared by all three role trust conditions.
  oidc_subject = "repo:${var.github_repository}"
}

# ─── plan-role ────────────────────────────────────────────────────────────────
# Assumed by terraform-plan CI jobs on same-repo pull requests.
# Fork PRs are excluded via workflow YAML (if: github.event.pull_request.head.repo.full_name == github.repository),
# not by this trust policy.

data "aws_iam_policy_document" "plan_trust" {
  statement {
    effect  = "Allow"
    actions = ["sts:AssumeRoleWithWebIdentity"]

    principals {
      type        = "Federated"
      identifiers = [aws_iam_openid_connect_provider.github_actions.arn]
    }

    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:aud"
      values   = ["sts.amazonaws.com"]
    }

    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:sub"
      values   = ["${local.oidc_subject}:pull_request"]
    }
  }
}

resource "aws_iam_role" "plan" {
  name               = "financial-ai-plan-role"
  assume_role_policy = data.aws_iam_policy_document.plan_trust.json
  tags               = local.common_tags
}

# ReadOnlyAccess covers all Describe*/List*/Get* actions across the services used by
# the Terraform modules (VPC, ECS, RDS, SQS, CloudWatch, IAM). Enumerating per-service
# read actions would require updates on every new module addition.
resource "aws_iam_role_policy_attachment" "plan_readonly" {
  role       = aws_iam_role.plan.name
  policy_arn = "arn:aws:iam::aws:policy/ReadOnlyAccess"
}

data "aws_iam_policy_document" "plan_state" {
  statement {
    sid     = "StateRead"
    effect  = "Allow"
    actions = ["s3:GetObject", "s3:ListBucket"]
    resources = [
      aws_s3_bucket.terraform_state.arn,
      "${aws_s3_bucket.terraform_state.arn}/*",
    ]
  }

  # terraform plan acquires a state lock even for read-only plans (Terraform >= 1.10 S3 native locking).
  statement {
    sid     = "StateLock"
    effect  = "Allow"
    actions = ["s3:PutObject", "s3:DeleteObject"]
    resources = ["${aws_s3_bucket.terraform_state.arn}/*.tflock"]
  }

  # ReadOnlyAccess does not include kms:Decrypt or kms:GenerateDataKey.
  statement {
    sid     = "StateDecrypt"
    effect  = "Allow"
    actions = ["kms:Decrypt", "kms:GenerateDataKey"]
    resources = [aws_kms_key.terraform_state.arn]
  }
}

resource "aws_iam_role_policy" "plan_state" {
  name   = "terraform-state-access"
  role   = aws_iam_role.plan.id
  policy = data.aws_iam_policy_document.plan_state.json
}

# ─── apply-role ───────────────────────────────────────────────────────────────
# Assumed by terraform-apply CD jobs running in the production GitHub environment.

data "aws_iam_policy_document" "apply_trust" {
  statement {
    effect  = "Allow"
    actions = ["sts:AssumeRoleWithWebIdentity"]

    principals {
      type        = "Federated"
      identifiers = [aws_iam_openid_connect_provider.github_actions.arn]
    }

    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:aud"
      values   = ["sts.amazonaws.com"]
    }

    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:sub"
      values   = ["${local.oidc_subject}:environment:production"]
    }
  }
}

resource "aws_iam_role" "apply" {
  name               = "financial-ai-apply-role"
  assume_role_policy = data.aws_iam_policy_document.apply_trust.json
  tags               = local.common_tags
}

# apply-role creates and modifies all infrastructure, including IAM roles, which
# requires AdministratorAccess (AD-19: "Gerenciamento completo de infraestrutura").
resource "aws_iam_role_policy_attachment" "apply_admin" {
  role       = aws_iam_role.apply.name
  policy_arn = "arn:aws:iam::aws:policy/AdministratorAccess"
}

# ─── deploy-role ──────────────────────────────────────────────────────────────
# Assumed by build-and-push jobs (ref:refs/heads/main) and deploy jobs (environment:production).
# Dual trust uses StringLike with an array — IAM evaluates the condition as OR across values.

data "aws_iam_policy_document" "deploy_trust" {
  statement {
    effect  = "Allow"
    actions = ["sts:AssumeRoleWithWebIdentity"]

    principals {
      type        = "Federated"
      identifiers = [aws_iam_openid_connect_provider.github_actions.arn]
    }

    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:aud"
      values   = ["sts.amazonaws.com"]
    }

    condition {
      test     = "StringLike"
      variable = "token.actions.githubusercontent.com:sub"
      values = [
        "${local.oidc_subject}:ref:refs/heads/main",
        "${local.oidc_subject}:environment:production",
      ]
    }
  }
}

resource "aws_iam_role" "deploy" {
  name               = "financial-ai-deploy-role"
  assume_role_policy = data.aws_iam_policy_document.deploy_trust.json
  tags               = local.common_tags
}

data "aws_iam_policy_document" "deploy_permissions" {
  statement {
    sid       = "ECRAuth"
    effect    = "Allow"
    actions   = ["ecr:GetAuthorizationToken"]
    resources = ["*"]
  }

  statement {
    sid    = "ECRPush"
    effect = "Allow"
    actions = [
      "ecr:BatchCheckLayerAvailability",
      "ecr:InitiateLayerUpload",
      "ecr:UploadLayerPart",
      "ecr:CompleteLayerUpload",
      "ecr:PutImage",
    ]
    resources = ["arn:aws:ecr:*:${data.aws_caller_identity.current.account_id}:repository/*"]
  }

  # ECS resource ARNs (cluster/service names) are not known at bootstrap time;
  # scoping to * is acceptable here and may be tightened in Story 6.8 once names are fixed.
  statement {
    sid    = "ECSDeploy"
    effect = "Allow"
    actions = [
      "ecs:UpdateService",
      "ecs:RegisterTaskDefinition",
      "ecs:DescribeTaskDefinition",
      "ecs:DescribeServices",
    ]
    resources = ["*"]
  }

  # Allows passing task execution and task roles to ECS; scoped to project roles only.
  statement {
    sid       = "ECSTaskRolePassthrough"
    effect    = "Allow"
    actions   = ["iam:PassRole"]
    resources = ["arn:aws:iam::${data.aws_caller_identity.current.account_id}:role/financial-ai-*"]

    condition {
      test     = "StringEquals"
      variable = "iam:PassedToService"
      values   = ["ecs-tasks.amazonaws.com"]
    }
  }

  statement {
    sid     = "StateRead"
    effect  = "Allow"
    actions = ["s3:GetObject", "s3:ListBucket"]
    resources = [
      aws_s3_bucket.terraform_state.arn,
      "${aws_s3_bucket.terraform_state.arn}/*",
    ]
  }

  statement {
    sid     = "StateDecrypt"
    effect  = "Allow"
    actions = ["kms:Decrypt", "kms:GenerateDataKey"]
    resources = [aws_kms_key.terraform_state.arn]
  }
}

resource "aws_iam_role_policy" "deploy_permissions" {
  name   = "deploy-permissions"
  role   = aws_iam_role.deploy.id
  policy = data.aws_iam_policy_document.deploy_permissions.json
}
