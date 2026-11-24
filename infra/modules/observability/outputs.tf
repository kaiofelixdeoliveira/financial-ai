output "api_log_group_arn" {
  description = "ARN of the CloudWatch Log Group for the API service. Referenced by the compute module's ECS task definition."
  value       = aws_cloudwatch_log_group.api.arn
}

output "worker_log_group_arn" {
  description = "ARN of the CloudWatch Log Group for the Worker service. Referenced by the compute module's ECS task definition."
  value       = aws_cloudwatch_log_group.worker.arn
}

output "api_log_group_name" {
  description = "Name of the CloudWatch Log Group for the API service."
  value       = aws_cloudwatch_log_group.api.name
}

output "worker_log_group_name" {
  description = "Name of the CloudWatch Log Group for the Worker service."
  value       = aws_cloudwatch_log_group.worker.name
}

output "sns_alert_topic_arn" {
  description = "ARN of the SNS topic used for CloudWatch alarm notifications. Add email subscriptions manually after apply."
  value       = aws_sns_topic.alerts.arn
}

output "dashboard_name" {
  description = "Name of the CloudWatch Dashboard."
  value       = aws_cloudwatch_dashboard.main.dashboard_name
}
