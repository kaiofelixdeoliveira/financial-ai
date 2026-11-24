output "state_bucket_name" {
  description = "Name of the S3 bucket used for Terraform remote state."
  value       = aws_s3_bucket.terraform_state.id
}

output "state_bucket_arn" {
  description = "ARN of the S3 state bucket."
  value       = aws_s3_bucket.terraform_state.arn
}

output "oidc_provider_arn" {
  description = "ARN of the GitHub Actions OIDC Identity Provider."
  value       = aws_iam_openid_connect_provider.github_actions.arn
}

output "kms_key_arn" {
  description = "ARN of the KMS CMK used to encrypt the state bucket."
  value       = aws_kms_key.terraform_state.arn
}

output "plan_role_arn" {
  description = "ARN of the IAM role for GitHub Actions terraform plan jobs (pull_request events)."
  value       = aws_iam_role.plan.arn
}

output "apply_role_arn" {
  description = "ARN of the IAM role for GitHub Actions terraform apply jobs (environment:production)."
  value       = aws_iam_role.apply.arn
}

output "deploy_role_arn" {
  description = "ARN of the IAM role for GitHub Actions build-and-push and deploy jobs."
  value       = aws_iam_role.deploy.arn
}
