output "ecr_repository_url" {
  description = "Full ECR repository URL for Docker push/pull (e.g. '<account>.dkr.ecr.<region>.amazonaws.com/<project>-<env>')."
  value       = aws_ecr_repository.main.repository_url
}

output "ecr_repository_arn" {
  description = "ARN of the ECR repository."
  value       = aws_ecr_repository.main.arn
}

output "ecs_cluster_id" {
  description = "ID of the ECS cluster."
  value       = aws_ecs_cluster.main.id
}

output "ecs_cluster_name" {
  description = "Name of the ECS cluster."
  value       = aws_ecs_cluster.main.name
}

output "api_service_name" {
  description = "Name of the API ECS service."
  value       = aws_ecs_service.api.name
}

output "worker_service_name" {
  description = "Name of the Worker ECS service."
  value       = aws_ecs_service.worker.name
}

output "ecs_execution_role_arn" {
  description = "ARN of the ECS task execution role (ECR pull + CloudWatch Logs write)."
  value       = aws_iam_role.ecs_execution.arn
}

output "ecs_task_role_arn" {
  description = "ARN of the shared ECS task role. Service-specific IAM policies (SQS, Secrets Manager) are attached in downstream stories."
  value       = aws_iam_role.ecs_task.arn
}
