terraform {
  required_version = ">= 1.10"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = ">= 5.0"
    }
  }
}

locals {
  common_tags = merge(
    {
      Project     = "financial-ai-agent"
      Environment = var.environment
      ManagedBy   = "terraform"
    },
    var.tags,
  )
}

# ── CloudWatch Log Groups ─────────────────────────────────────────────────────

resource "aws_cloudwatch_log_group" "api" {
  name              = var.api_log_group_name
  retention_in_days = var.retention_in_days

  tags = local.common_tags
}

resource "aws_cloudwatch_log_group" "worker" {
  name              = var.worker_log_group_name
  retention_in_days = var.retention_in_days

  tags = local.common_tags
}

# ── SNS Alert Topic ───────────────────────────────────────────────────────────

resource "aws_sns_topic" "alerts" {
  name = "financial-ai-alerts-${var.environment}"

  tags = local.common_tags
}

# Email subscription is NOT provisioned here — operators add it manually after
# `terraform apply` using the exported sns_alert_topic_arn output.

# ── CloudWatch Metric Alarms ──────────────────────────────────────────────────

resource "aws_cloudwatch_metric_alarm" "dlq_depth" {
  alarm_name          = "financial-ai-${var.environment}-dlq-depth"
  alarm_description   = "DLQ has messages — analysis messages are failing to process."
  comparison_operator = "GreaterThanThreshold"
  evaluation_periods  = 1
  metric_name         = "ApproximateNumberOfMessagesVisible"
  namespace           = "AWS/SQS"
  period              = 60
  statistic           = "Maximum"
  threshold           = 0
  treat_missing_data  = "notBreaching"

  dimensions = {
    QueueName = var.dlq_name
  }

  alarm_actions = [aws_sns_topic.alerts.arn]
  ok_actions    = [aws_sns_topic.alerts.arn]

  tags = local.common_tags
}

resource "aws_cloudwatch_metric_alarm" "ecs_api_cpu" {
  alarm_name          = "financial-ai-${var.environment}-ecs-api-cpu"
  alarm_description   = "ECS API service CPU utilization exceeds ${var.alarm_cpu_threshold}%."
  comparison_operator = "GreaterThanThreshold"
  evaluation_periods  = 3
  metric_name         = "CPUUtilization"
  namespace           = "AWS/ECS"
  period              = 60
  statistic           = "Average"
  threshold           = var.alarm_cpu_threshold
  treat_missing_data  = "missing"

  dimensions = {
    ClusterName = var.ecs_cluster_name
    ServiceName = var.api_service_name
  }

  alarm_actions = [aws_sns_topic.alerts.arn]
  ok_actions    = [aws_sns_topic.alerts.arn]

  tags = local.common_tags
}

resource "aws_cloudwatch_metric_alarm" "rds_cpu" {
  alarm_name          = "financial-ai-${var.environment}-rds-cpu"
  alarm_description   = "RDS CPU utilization exceeds ${var.alarm_cpu_threshold}%."
  comparison_operator = "GreaterThanThreshold"
  evaluation_periods  = 3
  metric_name         = "CPUUtilization"
  namespace           = "AWS/RDS"
  period              = 60
  statistic           = "Average"
  threshold           = var.alarm_cpu_threshold
  treat_missing_data  = "missing"

  dimensions = {
    DBInstanceIdentifier = var.db_identifier
  }

  alarm_actions = [aws_sns_topic.alerts.arn]
  ok_actions    = [aws_sns_topic.alerts.arn]

  tags = local.common_tags
}

# ── CloudWatch Dashboard ──────────────────────────────────────────────────────

resource "aws_cloudwatch_dashboard" "main" {
  dashboard_name = "financial-ai-${var.environment}"

  dashboard_body = jsonencode({
    widgets = [
      # Row 1 — SQS queue depth
      {
        type   = "metric"
        x      = 0
        y      = 0
        width  = 12
        height = 6
        properties = {
          title  = "SQS Main Queue — Messages Visible"
          region = var.aws_region
          metrics = [
            ["AWS/SQS", "ApproximateNumberOfMessagesVisible", "QueueName", var.sqs_queue_name],
            ["AWS/SQS", "NumberOfMessagesSent", "QueueName", var.sqs_queue_name],
          ]
          view   = "timeSeries"
          period = 60
          stat   = "Average"
        }
      },
      # Row 1 — DLQ depth
      {
        type   = "metric"
        x      = 12
        y      = 0
        width  = 12
        height = 6
        properties = {
          title  = "SQS DLQ — Messages Visible"
          region = var.aws_region
          metrics = [
            ["AWS/SQS", "ApproximateNumberOfMessagesVisible", "QueueName", var.dlq_name],
          ]
          view   = "timeSeries"
          period = 60
          stat   = "Maximum"
        }
      },
      # Row 2 — ECS API CPU and memory
      {
        type   = "metric"
        x      = 0
        y      = 6
        width  = 12
        height = 6
        properties = {
          title  = "ECS API — CPU & Memory Utilization"
          region = var.aws_region
          metrics = [
            ["AWS/ECS", "CPUUtilization", "ClusterName", var.ecs_cluster_name, "ServiceName", var.api_service_name],
            ["AWS/ECS", "MemoryUtilization", "ClusterName", var.ecs_cluster_name, "ServiceName", var.api_service_name],
          ]
          view   = "timeSeries"
          period = 60
          stat   = "Average"
        }
      },
      # Row 2 — ECS Worker CPU and memory
      {
        type   = "metric"
        x      = 12
        y      = 6
        width  = 12
        height = 6
        properties = {
          title  = "ECS Worker — CPU & Memory Utilization"
          region = var.aws_region
          metrics = [
            ["AWS/ECS", "CPUUtilization", "ClusterName", var.ecs_cluster_name, "ServiceName", var.worker_service_name],
            ["AWS/ECS", "MemoryUtilization", "ClusterName", var.ecs_cluster_name, "ServiceName", var.worker_service_name],
          ]
          view   = "timeSeries"
          period = 60
          stat   = "Average"
        }
      },
      # Row 3 — RDS connections
      {
        type   = "metric"
        x      = 0
        y      = 12
        width  = 12
        height = 6
        properties = {
          title  = "RDS — Database Connections"
          region = var.aws_region
          metrics = [
            ["AWS/RDS", "DatabaseConnections", "DBInstanceIdentifier", var.db_identifier],
          ]
          view   = "timeSeries"
          period = 60
          stat   = "Average"
        }
      },
      # Row 3 — Bedrock token usage (custom metric emitted by the application)
      {
        type   = "metric"
        x      = 12
        y      = 12
        width  = 12
        height = 6
        properties = {
          title  = "Bedrock — Token Usage per Analysis"
          region = var.aws_region
          metrics = [
            ["FinancialAI/Bedrock", "TokensUsed"],
          ]
          view   = "timeSeries"
          period = 300
          stat   = "Sum"
        }
      },
    ]
  })
}

# ── AWS Budget ────────────────────────────────────────────────────────────────

resource "aws_budgets_budget" "monthly" {
  name         = "financial-ai-${var.environment}-monthly"
  budget_type  = "COST"
  limit_amount = tostring(var.budget_limit_usd)
  limit_unit   = "USD"
  time_unit    = "MONTHLY"

  notification {
    comparison_operator        = "GREATER_THAN"
    notification_type          = "FORECASTED"
    threshold                  = var.budget_threshold_percent
    threshold_type             = "PERCENTAGE"
    subscriber_email_addresses = [var.alert_email]
  }

  tags = local.common_tags
}
