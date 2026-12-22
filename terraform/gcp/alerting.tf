locals {
  platform_alert_catalog = jsondecode(file("${path.module}/../../config/operations/alerts.v1.json"))
  platform_slo_policy    = jsondecode(file("${path.module}/../../config/operations/service-objectives.v1.json"))
  alert_source_filters = {
    synthetic = "resource.type=\"global\""
    control   = "resource.type=\"gce_instance\" AND resource.labels.instance_id=\"${google_compute_instance.control.instance_id}\""
    feed      = "resource.type=\"gce_instance\" AND resource.labels.instance_id=\"${google_compute_instance.feed.instance_id}\""
    any       = "resource.type=(\"gce_instance\" OR \"cloud_run_job\")"
  }
  alert_project_filter = "resource.labels.project_id=\"${var.project_id}\""
  metric_scope_filter  = "${local.alert_project_filter} AND metric.labels.environment=\"${var.env}\""
  managed_metric_buckets = concat([var.bucket_name, var.airflow_log_bucket_name, var.scratch_bucket_name, var.backup_bucket_name],
  var.research_artifact_name == null ? [] : [var.research_artifact_name])
  growth_query = "sum by (bucket_name) (delta({\"storage.googleapis.com/storage/total_bytes\",monitored_resource=\"gcs_bucket\",project_id=\"${var.project_id}\",bucket_name=~\"^(${join("|", [for bucket in local.managed_metric_buckets : replace(bucket, ".", "\\.")])})$\"}[7d])) > ${var.storage_growth_warning_bytes}"
}

resource "google_logging_metric" "alert_signal" {
  for_each    = local.platform_alert_catalog.rules
  project     = var.project_id
  name        = "jarvis_alert_v1/${each.key}"
  description = "Fault observations for ${each.key}; not unique incidents or an SLO denominator."
  filter = join(" AND ", concat([
    "${local.alert_source_filters[each.value.scope]} AND ${local.alert_project_filter}",
    "jsonPayload.msg=\"platform.metric\" AND jsonPayload.schema_version=1",
    "jsonPayload.environment=\"${var.env}\" AND jsonPayload.metric=\"${each.value.metric}\"",
    "jsonPayload.value>=0", each.value.test
    ], [for label in local.platform_metric_catalog.metrics[each.value.metric].labels :
    "jsonPayload.dimensions.${label}=(${join(" OR ", [for value in local.platform_metric_catalog.label_values[label] : jsonencode(value)])})"
  ]))
  label_extractors = merge({ environment = "EXTRACT(jsonPayload.environment)" },
  { for label in each.value.dimensions : label => "EXTRACT(jsonPayload.dimensions.${label})" })
  metric_descriptor {
    metric_kind = "DELTA"
    value_type  = "INT64"
    unit        = "1"
    dynamic "labels" {
      for_each = toset(concat(["environment"], each.value.dimensions))
      content {
        key        = labels.value
        value_type = "STRING"
      }
    }
  }
  depends_on = [google_project_service.required, google_project_iam_member.deployer["roles/logging.configWriter"]]
}

resource "google_monitoring_alert_policy" "platform_fault" {
  for_each              = local.platform_alert_catalog.rules
  project               = var.project_id
  display_name          = "Jarvis ${var.env}: ${replace(each.key, "_", " ")}"
  combiner              = "OR"
  enabled               = var.platform_alerts_enabled
  severity              = each.value.severity == "critical" ? "CRITICAL" : "WARNING"
  user_labels           = merge(local.common_labels, { alert_id = each.key, owner = each.value.owner })
  notification_channels = each.value.severity == "critical" ? var.critical_notification_channels : [google_monitoring_notification_channel.operations_email.name]
  dynamic "conditions" {
    for_each = each.value.scope == "any" ? toset(["gce_instance", "cloud_run_job"]) : toset([each.value.scope == "synthetic" ? "global" : "gce_instance"])
    content {
      display_name = "${each.key}: fault observed on ${conditions.value}"
      condition_threshold {
        filter          = "metric.type=\"logging.googleapis.com/user/${google_logging_metric.alert_signal[each.key].name}\" AND resource.type=\"${conditions.value}\" AND ${local.metric_scope_filter}"
        comparison      = "COMPARISON_GT"
        threshold_value = 0
        duration        = "0s"
        aggregations {
          alignment_period   = "60s"
          per_series_aligner = "ALIGN_SUM"
        }
        trigger { count = 1 }
      }
    }
  }
  documentation {
    mime_type = "text/markdown"
    content   = "Owner: ${each.value.owner}. Runbook: https://github.com/qtrpartners/jarvis/blob/main/${each.value.runbook}. This is a fault observation, not an inferred SLO. Preserve per-stream evidence; unknown data never establishes health. Critical paging activation and delivery testing are explicit gates."
  }
  alert_strategy {
    auto_close           = "86400s"
    notification_prompts = ["OPENED", "CLOSED"]
  }
  lifecycle {
    precondition {
      condition     = !var.platform_alerts_enabled || length(var.critical_notification_channels) > 0
      error_message = "Activating platform alerts requires explicit critical paging channels; no email fallback is inferred."
    }
  }
}

# PromQL also detects never-created or shut-down expected resources. Native
# metric-absence conditions alone can suppress notifications for stopped VMs.
resource "google_monitoring_alert_policy" "platform_missing" {
  for_each              = local.platform_alert_catalog.missing_sources
  project               = var.project_id
  display_name          = "Jarvis ${var.env}: missing ${each.key} telemetry"
  combiner              = "OR"
  enabled               = var.platform_alerts_enabled
  severity              = "CRITICAL"
  user_labels           = merge(local.common_labels, { owner = "platform_on_call", alert_id = "missing_${each.key}" })
  notification_channels = var.critical_notification_channels
  conditions {
    display_name = "Expected ${each.key} observations stopped or never existed"
    condition_prometheus_query_language {
      query = join(" or ", [
        "(sum(increase({\"logging.googleapis.com/user/jarvis_v1/${each.value.metric}_count\",monitored_resource=\"gce_instance\",project_id=\"${var.project_id}\",instance_id=\"${local.platform_vm_ids[each.value.role]}\",environment=\"${var.env}\"${join("", [for label, value in each.value.labels : ",${label}=\"${value}\""])}}[${each.value.minutes}m])) <= 0)",
        "absent_over_time({\"logging.googleapis.com/user/jarvis_v1/${each.value.metric}_count\",monitored_resource=\"gce_instance\",project_id=\"${var.project_id}\",instance_id=\"${local.platform_vm_ids[each.value.role]}\",environment=\"${var.env}\"${join("", [for label, value in each.value.labels : ",${label}=\"${value}\""])}}[${each.value.minutes}m])"
      ])
      duration                  = "0s"
      evaluation_interval       = "30s"
      disable_metric_validation = true
    }
  }
  documentation {
    mime_type = "text/markdown"
    content   = "Owner: platform_on_call. Runbook: https://github.com/qtrpartners/jarvis/blob/main/docs/dashboards-alerts.md. Missing samples are unknown, not healthy. The two-minute window is a query threshold, not a guarantee of end-to-end detection latency; measure ingestion, evaluation and delivery during qualification."
  }
  lifecycle {
    precondition {
      condition     = !var.platform_alerts_enabled || length(var.critical_notification_channels) > 0
      error_message = "Missing-source paging requires explicit verified critical channels."
    }
  }
}

resource "google_monitoring_alert_policy" "platform_storage_growth" {
  project               = var.project_id
  display_name          = "Jarvis ${var.env}: unexpected seven-day storage growth"
  combiner              = "OR"
  enabled               = var.platform_alerts_enabled
  severity              = "WARNING"
  notification_channels = [google_monitoring_notification_channel.operations_email.name]
  user_labels           = merge(local.common_labels, { owner = "platform_owner" })
  conditions {
    display_name = "Managed platform bucket growth exceeds reviewed byte budget"
    condition_prometheus_query_language {
      query                     = local.growth_query
      duration                  = "0s"
      evaluation_interval       = "300s"
      disable_metric_validation = true
    }
  }
  documentation {
    mime_type = "text/markdown"
    content   = "Review lifecycle, failed cleanup, backfill/research output growth and cost. Native bucket metrics are delayed and require history. Missing samples are not zero growth. Runbook: https://github.com/qtrpartners/jarvis/blob/main/docs/storage-classes.md."
  }
}

resource "google_monitoring_alert_policy" "platform_route_drill" {
  project               = var.project_id
  display_name          = "Jarvis ${var.env}: routing-only drill"
  combiner              = "OR"
  enabled               = var.enable_alert_route_drill
  severity              = "CRITICAL"
  notification_channels = var.critical_notification_channels
  user_labels           = merge(local.common_labels, { owner = "platform_on_call", purpose = "routing_drill" })
  conditions {
    display_name = "Explicit non-production routing probe; excluded from service metrics"
    condition_matched_log {
      filter = "resource.type=\"global\" AND jsonPayload.msg=\"platform.alert_route_probe\" AND jsonPayload.environment=\"${var.env}\" AND jsonPayload.scope=\"routing_only\""
    }
  }
  alert_strategy {
    notification_rate_limit { period = "300s" }
    auto_close = "1800s"
  }
  documentation {
    mime_type = "text/markdown"
    content   = "This is a routing drill, not a service incident. Verify the received probe ID and record actual receipt/acknowledgement timestamps within 10 minutes. Never infer delivery from policy configuration. Runbook: https://github.com/qtrpartners/jarvis/blob/main/docs/dashboards-alerts.md."
  }
  lifecycle {
    precondition {
      condition     = !var.enable_alert_route_drill || (var.env != "prod" && var.platform_alerts_enabled && length(var.critical_notification_channels) > 0)
      error_message = "Routing probes require explicitly enabled non-production alerting and reviewed critical channels."
    }
  }
}

output "platform_alerting" {
  value = {
    schema_version          = 1
    project_id              = var.project_id
    environment             = var.env
    enabled                 = var.platform_alerts_enabled
    critical_channels       = var.critical_notification_channels
    warning_channels        = [google_monitoring_notification_channel.operations_email.name]
    critical_paging         = length(var.critical_notification_channels) == 0 ? "deferred_unbound" : "configured_delivery_unverified"
    dashboards              = { for name, board in google_monitoring_dashboard.platform : name => board.id }
    policies                = { for name, policy in google_monitoring_alert_policy.platform_fault : name => { name = policy.name, severity = local.platform_alert_catalog.rules[name].severity } }
    missing_policies        = { for name, policy in google_monitoring_alert_policy.platform_missing : name => policy.name }
    route_drill_policy      = google_monitoring_alert_policy.platform_route_drill.name
    cost_budget             = google_billing_budget.environment.id
    existing_quota_alerts   = [google_monitoring_alert_policy.quota_utilization.name, google_monitoring_alert_policy.quota_exceeded.name]
    storage_growth_policy   = google_monitoring_alert_policy.platform_storage_growth.name
    canary_missing_policies = { for name, policy in google_monitoring_alert_policy.canary_missing : name => policy.name }
    capacity_policies       = { for name, policy in google_monitoring_alert_policy.platform_capacity : name => policy.name }
  }
}
