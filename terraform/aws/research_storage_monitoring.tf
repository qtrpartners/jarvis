# EFS capacity grows automatically; StorageBytes is a spend/review threshold.
resource "aws_cloudwatch_metric_alarm" "notebook_efs_capacity" {
  count               = var.enable_notebook_efs ? 1 : 0
  alarm_name          = "${local.name_prefix}-notebook-efs-capacity"
  comparison_operator = "GreaterThanThreshold"
  evaluation_periods  = 2
  namespace           = "AWS/EFS"
  metric_name         = "StorageBytes"
  statistic           = "Average"
  period              = 900
  threshold           = var.notebook_efs_capacity_warning_bytes
  dimensions          = { FileSystemId = local.notebook_efs_id, StorageClass = "Total" }
  alarm_actions       = var.notebook_efs_alarm_actions
  treat_missing_data  = "missing"
}
resource "aws_cloudwatch_metric_alarm" "notebook_efs_throughput" {
  count               = var.enable_notebook_efs ? 1 : 0
  alarm_name          = "${local.name_prefix}-notebook-efs-throughput"
  comparison_operator = "GreaterThanThreshold"
  evaluation_periods  = 3
  threshold           = 80
  alarm_actions       = var.notebook_efs_alarm_actions
  treat_missing_data  = "missing"
  metric_query {
    id          = "utilization"
    expression  = "100 * (metered / 60) / permitted"
    label       = "Percent permitted throughput"
    return_data = true
  }
  metric_query {
    id = "metered"
    metric {
      metric_name = "MeteredIOBytes"
      namespace   = "AWS/EFS"
      period      = 60
      stat        = "Sum"
      dimensions  = { FileSystemId = local.notebook_efs_id }
    }
  }
  metric_query {
    id = "permitted"
    metric {
      metric_name = "PermittedThroughput"
      namespace   = "AWS/EFS"
      period      = 60
      stat        = "Average"
      dimensions  = { FileSystemId = local.notebook_efs_id }
    }
  }
}
resource "aws_cloudwatch_dashboard" "notebook_efs" {
  count          = var.enable_notebook_efs ? 1 : 0
  dashboard_name = "${local.name_prefix}-notebook-efs"
  dashboard_body = jsonencode({ widgets = [{ type = "metric", width = 24, height = 8,
    properties = { region = var.region, title = "Research EFS operations",
      metrics = [
        ["AWS/EFS", "ClientConnections", "FileSystemId", local.notebook_efs_id],
        ["AWS/EFS", "PercentIOLimit", "FileSystemId", local.notebook_efs_id],
        ["AWS/EFS", "BurstCreditBalance", "FileSystemId", local.notebook_efs_id]
    ], period = 60, stat = "Average" }
  }] })
}
