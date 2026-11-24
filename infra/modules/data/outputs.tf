output "db_instance_id" {
  description = "Identifier of the RDS PostgreSQL instance."
  value       = aws_db_instance.main.id
}

output "db_endpoint" {
  description = "Connection endpoint of the RDS instance (host:port)."
  value       = aws_db_instance.main.endpoint
}

output "db_host" {
  description = "Hostname of the RDS instance (without port)."
  value       = aws_db_instance.main.address
}

output "db_port" {
  description = "Port the RDS PostgreSQL instance listens on."
  value       = aws_db_instance.main.port
}

output "db_name" {
  description = "Name of the initial database created on the RDS instance."
  value       = aws_db_instance.main.db_name
}

output "db_username" {
  description = "Master username for the RDS instance."
  value       = aws_db_instance.main.username
}

output "db_secret_arn" {
  description = "ARN of the Secrets Manager secret holding the RDS master password (managed by RDS). ECS task IAM policies must grant secretsmanager:GetSecretValue on this ARN."
  value       = try(aws_db_instance.main.master_user_secret[0].secret_arn, null)
}

output "db_instance_arn" {
  description = "ARN of the RDS PostgreSQL instance. Required for IAM policies scoped to this specific instance."
  value       = aws_db_instance.main.arn
}

output "db_resource_id" {
  description = "Resource ID of the RDS instance (e.g. 'db-ABCDEFGHIJKLMNOP'). Required for constructing IAM database authentication policy ARNs."
  value       = aws_db_instance.main.resource_id
}

output "db_subnet_group_name" {
  description = "Name of the RDS DB subnet group."
  value       = aws_db_subnet_group.main.name
}

output "sqs_queue_url" {
  description = "URL of the main SQS worker queue."
  value       = aws_sqs_queue.main.url
}

output "sqs_queue_arn" {
  description = "ARN of the main SQS worker queue."
  value       = aws_sqs_queue.main.arn
}

output "sqs_queue_name" {
  description = "Name of the main SQS worker queue."
  value       = aws_sqs_queue.main.name
}

output "sqs_dlq_url" {
  description = "URL of the SQS dead-letter queue."
  value       = aws_sqs_queue.dlq.url
}

output "sqs_dlq_arn" {
  description = "ARN of the SQS dead-letter queue."
  value       = aws_sqs_queue.dlq.arn
}

output "sqs_dlq_name" {
  description = "Name of the SQS dead-letter queue."
  value       = aws_sqs_queue.dlq.name
}
