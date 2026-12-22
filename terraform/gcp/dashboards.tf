locals {
  dashboard_native_filters = {
    sql_cpu         = "metric.type=\"cloudsql.googleapis.com/database/cpu/utilization\" AND resource.type=\"cloudsql_database\" AND resource.labels.database_id=\"${var.project_id}:${google_sql_database_instance.airflow.name}\""
    sql_memory      = "metric.type=\"cloudsql.googleapis.com/database/memory/utilization\" AND resource.type=\"cloudsql_database\" AND resource.labels.database_id=\"${var.project_id}:${google_sql_database_instance.airflow.name}\""
    sql_disk        = "metric.type=\"cloudsql.googleapis.com/database/disk/utilization\" AND resource.type=\"cloudsql_database\" AND resource.labels.database_id=\"${var.project_id}:${google_sql_database_instance.airflow.name}\""
    sql_connections = "metric.type=\"cloudsql.googleapis.com/database/postgresql/num_backends\" AND resource.type=\"cloudsql_database\" AND resource.labels.database_id=\"${var.project_id}:${google_sql_database_instance.airflow.name}\""
    run_quota_usage = "metric.type=\"serviceruntime.googleapis.com/quota/allocation/usage\" AND resource.type=\"consumer_quota\" AND resource.labels.service=\"run.googleapis.com\" AND resource.labels.location=\"${var.region}\" AND resource.labels.project_id=\"${var.project_id}\""
    run_quota_limit = "metric.type=\"serviceruntime.googleapis.com/quota/limit\" AND resource.type=\"consumer_quota\" AND resource.labels.service=\"run.googleapis.com\" AND resource.labels.location=\"${var.region}\" AND resource.labels.project_id=\"${var.project_id}\""
    bucket_bytes    = "metric.type=\"storage.googleapis.com/storage/total_bytes\" AND resource.type=\"gcs_bucket\" AND resource.labels.project_id=\"${var.project_id}\" AND (${join(" OR ", [for name in local.managed_metric_buckets : "resource.labels.bucket_name=${jsonencode(name)}"])})"
  }
  dashboard_panels = {
    reliability = [
      { title = "Reviewed SLO budget consumed by objective/stream (p99 samples)", source = "log", metric = "slo_budget_consumed_ratio", aligner = "ALIGN_PERCENTILE_99", period = "60s" },
      { title = "SLO evidence unknown observations; not successful obligations", source = "signal", metric = "slo_unknown", aligner = "ALIGN_SUM", period = "60s" },
      { title = "Zero-budget guardrail breach observations", source = "signal", metric = "slo_guardrail_breach", aligner = "ALIGN_SUM", period = "60s" },
      { title = "Budget >=50% reliability-only observations", source = "signal", metric = "slo_budget_half", aligner = "ALIGN_SUM", period = "60s" },
      { title = "Exhausted budget observations", source = "signal", metric = "slo_budget_exhausted", aligner = "ALIGN_SUM", period = "60s" },
      { title = "Control failure observations", source = "signal", metric = "control_failed", aligner = "ALIGN_SUM", period = "60s" },
    ]
    runtime = [
      { title = "Synthetic failure observations (independent of business SLIs)", source = "signal", metric = "canary_failed", aligner = "ALIGN_SUM", period = "60s" },
      { title = "Job attempts by state/class; not scheduled SLI denominator", source = "log", metric = "job_attempts", aligner = "ALIGN_SUM", period = "60s" },
      { title = "Job duration p99", source = "log", metric = "job_duration_seconds", aligner = "ALIGN_PERCENTILE_99", period = "60s" },
      { title = "Oldest queued task age p99", source = "log", metric = "airflow_queue_age_seconds", aligner = "ALIGN_PERCENTILE_99", period = "60s" },
      { title = "Scheduler heartbeat age p99", source = "log", metric = "scheduler_heartbeat_age_seconds", aligner = "ALIGN_PERCENTILE_99", period = "60s" },
      { title = "Consumer publication lag p99 (only observable sources)", source = "log", metric = "feed_publication_lag_seconds", aligner = "ALIGN_PERCENTILE_99", period = "60s" },
      { title = "Pending publication age p99", source = "log", metric = "feed_pending_age_seconds", aligner = "ALIGN_PERCENTILE_99", period = "60s" },
      { title = "Consumer backlog p99", source = "log", metric = "feed_backlog_rows", aligner = "ALIGN_PERCENTILE_99", period = "60s" },
      { title = "Connection failure observations", source = "signal", metric = "feed_disconnected", aligner = "ALIGN_SUM", period = "60s" },
      { title = "Publication lag unobservable observations", source = "signal", metric = "feed_lag_unknown", aligner = "ALIGN_SUM", period = "60s" },
      { title = "Container health failure observations (required roles)", source = "signal", metric = "container_failed", aligner = "ALIGN_SUM", period = "60s" },
      { title = "Validated publication/cached/failure observations", source = "log", metric = "publication_events", aligner = "ALIGN_SUM", period = "60s" },
      { title = "Admission and supervisor outcomes", source = "log", metric = "resource_attempts", aligner = "ALIGN_SUM", period = "60s" },
    ]
    operating_controls = [
      { title = "Unknown backup/credential/dependency/drift evidence", source = "signal", metric = "ops_unknown", aligner = "ALIGN_SUM", period = "60s" },
      { title = "Operational warning observations by check", source = "signal", metric = "ops_warning", aligner = "ALIGN_SUM", period = "60s" },
      { title = "Operational critical observations by check", source = "signal", metric = "ops_critical", aligner = "ALIGN_SUM", period = "60s" },
      { title = "Completed metadata backup age p99", source = "log", metric = "ops_backup_age_seconds", aligner = "ALIGN_PERCENTILE_99", period = "60s" },
      { title = "Explicit dependency review age p99", source = "log", metric = "ops_dependency_review_age_seconds", aligner = "ALIGN_PERCENTILE_99", period = "60s" },
      { title = "External credential remaining lifetime p99; see exact evidence", source = "log", metric = "ops_credential_remaining_seconds", aligner = "ALIGN_PERCENTILE_99", period = "60s" },
      { title = "Cloud Run quota allocation usage by quota/location", source = "native", metric = "run_quota_usage", aligner = "ALIGN_MEAN", period = "60s" },
      { title = "Cloud Run quota limits (daily samples; compare matching labels)", source = "native", metric = "run_quota_limit", aligner = "ALIGN_MEAN", period = "86400s" },
      { title = "Cloud SQL CPU utilization", source = "native", metric = "sql_cpu", aligner = "ALIGN_MEAN", period = "60s" },
      { title = "Cloud SQL memory utilization", source = "native", metric = "sql_memory", aligner = "ALIGN_MEAN", period = "60s" },
      { title = "Cloud SQL disk utilization", source = "native", metric = "sql_disk", aligner = "ALIGN_MEAN", period = "60s" },
      { title = "PostgreSQL connections", source = "native", metric = "sql_connections", aligner = "ALIGN_MEAN", period = "60s" },
      { title = "Managed bucket bytes (daily samples; inspect >=7 days)", source = "native", metric = "bucket_bytes", aligner = "ALIGN_MEAN", period = "86400s" },
    ]
  }
  dashboard_data_sets = { for name, panels in local.dashboard_panels : name => [for panel in panels : {
    plotType   = "LINE"
    targetAxis = "Y1"
    timeSeriesQuery = { timeSeriesFilter = {
      filter      = panel.source == "native" ? local.dashboard_native_filters[panel.metric] : "metric.type=\"logging.googleapis.com/user/${panel.source == "signal" ? "jarvis_alert_v1" : "jarvis_v1"}/${panel.metric}\" AND ${local.metric_scope_filter}"
      aggregation = { alignmentPeriod = panel.period, perSeriesAligner = panel.aligner }
    } }
  }] }
}

resource "google_monitoring_dashboard" "platform" {
  for_each = local.dashboard_panels
  project  = var.project_id
  dashboard_json = jsonencode({
    displayName = "Jarvis ${var.env}: ${replace(each.key, "_", " ")}"
    mosaicLayout = {
      columns = 12
      tiles = concat([{ width = 12, height = 4, widget = { title = "Scope, coverage and routing", text = { format = "MARKDOWN", style = {}, content = <<-EOT
        Engineering targets and observation counters, not a production compliance claim.
        Missing data is UNKNOWN. Event-based no-events is not recovery evidence.
        Histograms/percentiles are estimates; exact SLO budgets come from reviewed per-stream reports.
        Critical paging: ${length(var.critical_notification_channels) == 0 ? "DEFERRED / UNBOUND" : "configured; delivery must be qualified"}.
        Policies enabled: ${var.platform_alerts_enabled}.
        [Operating runbook](https://github.com/qtrpartners/jarvis/blob/main/docs/dashboards-alerts.md)
        [Cost budgets and forecast](https://console.cloud.google.com/billing/budgets?project=${var.project_id})
        [Quota policies](https://console.cloud.google.com/monitoring/alerting?project=${var.project_id})
        All 14 P6.1 objectives (freshness, completion, integrity, feed detection/recovery, control availability, recovery/RPO/rollback, acknowledgement, provenance and attribution) retain independent owner/runbook and evidence requirements.
      EOT
        } } }], [for index, panel in each.value : merge({
        yPos   = 4 + floor(index / 2) * 4, width = 6, height = 4,
        widget = { title = panel.title, xyChart = { dataSets = [local.dashboard_data_sets[each.key][index]], yAxis = { label = "Observed value / count", scale = "LINEAR" } } }
      }, index % 2 == 0 ? {} : { xPos = 6 })])
    }
  })
  depends_on = [google_logging_metric.platform, google_logging_metric.alert_signal]
}

resource "google_monitoring_alert_policy" "platform_capacity" {
  for_each              = { sql_cpu = 0.9, sql_memory = 0.9, sql_disk = 0.8 }
  project               = var.project_id
  display_name          = "Jarvis ${var.env}: ${each.key} capacity pressure"
  combiner              = "OR"
  enabled               = var.platform_alerts_enabled
  severity              = "WARNING"
  notification_channels = [google_monitoring_notification_channel.operations_email.name]
  user_labels           = merge(local.common_labels, { owner = "platform_on_call" })
  conditions {
    display_name = "Sustained metadata-database capacity pressure"
    condition_threshold {
      filter                  = local.dashboard_native_filters[each.key]
      comparison              = "COMPARISON_GT"
      threshold_value         = each.value
      duration                = "600s"
      evaluation_missing_data = "EVALUATION_MISSING_DATA_ACTIVE"
      aggregations {
        alignment_period   = "60s"
        per_series_aligner = "ALIGN_MEAN"
      }
      trigger { count = 1 }
    }
  }
  documentation {
    mime_type = "text/markdown"
    content   = "Review Cloud SQL workload, connections, growth and backup headroom. Missing data remains an incident candidate, not spare capacity. Runbook: https://github.com/qtrpartners/jarvis/blob/main/docs/cloud-sql.md."
  }
}
