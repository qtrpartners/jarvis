locals {
  core_alarms = {
    control_unavailable = { metric = "control_up", threshold = 1, comparison = "LessThanThreshold", dimensions = {} }
    scheduler_stale     = { metric = "scheduler_heartbeat_age_seconds", threshold = 60, comparison = "GreaterThanThreshold", dimensions = {} }
    feed_disconnected   = { metric = "feed_connected", threshold = 1, comparison = "LessThanThreshold", dimensions = { consumer = "primary" } }
    feed_lag_unknown    = { metric = "feed_lag_available", threshold = 1, comparison = "LessThanThreshold", dimensions = { consumer = "primary" } }
    feed_lagging        = { metric = "feed_publication_lag_seconds", threshold = 120, comparison = "GreaterThanThreshold", dimensions = { consumer = "primary" } }
  }
  host_alarms = merge([
    for role in local.roles : {
      "${role}_memory"  = { metric = "host_memory_used_percent", threshold = 85, comparison = "GreaterThanThreshold", dimensions = { role = role } }
      "${role}_disk"    = { metric = "host_disk_used_percent", threshold = 85, comparison = "GreaterThanThreshold", dimensions = { role = role } }
      "${role}_missing" = { metric = "host_role_up", threshold = 1, comparison = "LessThanThreshold", dimensions = { role = role } }
    }
  ]...)
  container_alarms = merge([
    for role, services in { control = ["scheduler", "api-server", "dag-processor", "metrics"], feed = ["feed"], notebook = ["jupyter"] } : {
      for service in services : "${role}_${service}" => { metric = "container_up", threshold = 1, comparison = "LessThanThreshold", dimensions = { role = role, service = service } }
    }
  ]...)
  platform_alarms = merge(local.core_alarms, local.host_alarms, local.container_alarms)
}

resource "aws_cloudwatch_metric_alarm" "platform" {
  for_each            = local.platform_alarms
  alarm_name          = "${local.prefix}-${each.key}"
  alarm_description   = "Owner: platform_on_call. Missing is unavailable, never healthy. Runbook: docs/aws-operations.md."
  namespace           = "Jarvis/v1"
  metric_name         = each.value.metric
  dimensions          = merge({ environment = var.environment }, each.value.dimensions)
  comparison_operator = each.value.comparison
  threshold           = each.value.threshold
  evaluation_periods  = 2
  period              = 60
  statistic           = "Average"
  treat_missing_data  = "breaching"
  actions_enabled     = var.alarms_enabled
  alarm_actions       = var.alarm_actions
  ok_actions          = var.alarm_actions
}
resource "aws_cloudwatch_metric_alarm" "canary_failed" {
  for_each            = local.checks
  alarm_name          = "${local.prefix}-canary-${each.key}-failed"
  namespace           = "Jarvis/v1"
  metric_name         = "canary_result"
  dimensions          = { environment = var.environment, canary = each.key }
  comparison_operator = "LessThanThreshold"
  threshold           = 1
  evaluation_periods  = 1
  period              = 900
  statistic           = "Minimum"
  treat_missing_data  = "missing"
  actions_enabled     = var.alarms_enabled
  alarm_actions       = var.alarm_actions
  ok_actions          = var.alarm_actions
}
resource "aws_cloudwatch_metric_alarm" "canary_missing" {
  for_each            = local.checks
  alarm_name          = "${local.prefix}-canary-${each.key}-missing"
  alarm_description   = "Expected 15-minute canary observations absent across seven five-minute periods; SampleCount distinguishes absence from a reported failure."
  namespace           = "Jarvis/v1"
  metric_name         = "canary_result"
  dimensions          = { environment = var.environment, canary = each.key }
  comparison_operator = "LessThanThreshold"
  threshold           = 1
  evaluation_periods  = 7
  datapoints_to_alarm = 7
  period              = 300
  statistic           = "SampleCount"
  treat_missing_data  = "breaching"
  actions_enabled     = var.alarms_enabled
  alarm_actions       = var.alarm_actions
}
resource "aws_cloudwatch_metric_alarm" "ec2_status" {
  for_each            = var.hosts
  alarm_name          = "${local.prefix}-${each.key}-instance-status"
  namespace           = "AWS/EC2"
  metric_name         = "StatusCheckFailed"
  dimensions          = { InstanceId = each.value }
  comparison_operator = "GreaterThanThreshold"
  threshold           = 0
  evaluation_periods  = 2
  period              = 300
  statistic           = "Maximum"
  treat_missing_data  = "missing"
  actions_enabled     = var.alarms_enabled
  alarm_actions       = var.alarm_actions
}
resource "aws_cloudwatch_metric_alarm" "sql_storage" {
  for_each            = var.databases
  alarm_name          = "${local.prefix}-${each.key}-sql-storage"
  namespace           = "AWS/RDS"
  metric_name         = "FreeStorageSpace"
  dimensions          = { DBInstanceIdentifier = each.value }
  comparison_operator = "LessThanThreshold"
  threshold           = 3 * 1024 * 1024 * 1024
  evaluation_periods  = 2
  period              = 300
  statistic           = "Minimum"
  treat_missing_data  = "breaching"
  actions_enabled     = var.alarms_enabled
  alarm_actions       = var.alarm_actions
}
resource "aws_cloudwatch_dashboard" "operations" {
  dashboard_name = "${local.prefix}-operations"
  dashboard_body = jsonencode({ widgets = concat([
    { type = "text", x = 0, y = 0, width = 24, height = 2, properties = { markdown = "# Jarvis ${var.environment} operations\nMissing is UNKNOWN/unavailable, never zero. Paging delivery requires an approved destination and a separate delivery receipt. Runbook: docs/aws-operations.md." } },
    { type = "metric", x = 0, y = 2, width = 12, height = 6, properties = { title = "Controller health and scheduler age", region = var.region, period = 60, stat = "Average", metrics = [["Jarvis/v1", "control_up", "environment", var.environment], ["Jarvis/v1", "scheduler_heartbeat_age_seconds", "environment", var.environment]] } },
    { type = "metric", x = 12, y = 2, width = 12, height = 6, properties = { title = "Synthetic checks", region = var.region, period = 900, stat = "Minimum", metrics = [for check in sort(tolist(local.checks)) : ["Jarvis/v1", "canary_result", "environment", var.environment, "canary", check]] } },
    { type = "metric", x = 0, y = 8, width = 12, height = 6, properties = { title = "Host memory", region = var.region, period = 60, stat = "Maximum", metrics = [for role in sort(tolist(local.roles)) : ["Jarvis/v1", "host_memory_used_percent", "environment", var.environment, "role", role]] } },
    { type = "metric", x = 12, y = 8, width = 12, height = 6, properties = { title = "Host disk", region = var.region, period = 60, stat = "Maximum", metrics = [for role in sort(tolist(local.roles)) : ["Jarvis/v1", "host_disk_used_percent", "environment", var.environment, "role", role]] } },
    { type = "metric", x = 0, y = 14, width = 12, height = 6, properties = { title = "EC2 CPU", region = var.region, period = 300, stat = "Average", metrics = [for role in sort(tolist(local.roles)) : ["AWS/EC2", "CPUUtilization", "InstanceId", var.hosts[role], { label = role }]] } },
    { type = "metric", x = 12, y = 14, width = 12, height = 6, properties = { title = "PostgreSQL CPU", region = var.region, period = 300, stat = "Average", metrics = [for role, id in var.databases : ["AWS/RDS", "CPUUtilization", "DBInstanceIdentifier", id, { label = role }]] } },
    { type = "metric", x = 0, y = 20, width = 12, height = 6, properties = { title = "PostgreSQL connections", region = var.region, period = 300, stat = "Maximum", metrics = [for role, id in var.databases : ["AWS/RDS", "DatabaseConnections", "DBInstanceIdentifier", id, { label = role }]] } },
    { type = "metric", x = 12, y = 20, width = 12, height = 6, properties = { title = "PostgreSQL free storage", region = var.region, period = 300, stat = "Minimum", metrics = [for role, id in var.databases : ["AWS/RDS", "FreeStorageSpace", "DBInstanceIdentifier", id, { label = role }]] } }
    ], [{ type = "metric", x = 0, y = 26, width = 24, height = 6, properties = {
      title   = "Job attempts (observations, not quota accounting)", region = var.region, period = 300, stat = "Sum",
      metrics = [[{ expression = "SEARCH('{Jarvis/v1,environment,job,state,resource_class} MetricName=\"job_attempts\" environment=\"${var.environment}\"', 'Sum', 300)", id = "attempts" }]]
  } }]) })
}

output "monitoring" {
  value = {
    namespace                       = "Jarvis/v1"
    dashboard                       = aws_cloudwatch_dashboard.operations.dashboard_name
    alarms                          = concat([for alarm in aws_cloudwatch_metric_alarm.platform : alarm.alarm_name], [for alarm in aws_cloudwatch_metric_alarm.canary_failed : alarm.alarm_name], [for alarm in aws_cloudwatch_metric_alarm.canary_missing : alarm.alarm_name], [for alarm in aws_cloudwatch_metric_alarm.ec2_status : alarm.alarm_name], [for alarm in aws_cloudwatch_metric_alarm.sql_storage : alarm.alarm_name])
    alarm_actions                   = var.alarm_actions
    notification_delivery_qualified = false
    canary_schedule                 = "*/15 * * * *"
    canary_initially_paused         = true
  }
}
