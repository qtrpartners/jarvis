locals {
  platform_metric_catalog = jsondecode(file("${path.module}/../../jobs/common/platform-metrics.v1.json"))
  platform_log_metrics = { for name, definition in local.platform_metric_catalog.metrics : name => definition
    if contains(lookup(definition, "providers", ["gcp", "aws", "azure"]), "gcp")
  }
  platform_vm_ids = {
    control  = google_compute_instance.control.instance_id
    feed     = google_compute_instance.feed.instance_id
    notebook = google_compute_instance.notebook.instance_id
  }
  platform_vm_metrics = { for pair in setproduct(["control", "feed", "notebook"], ["cpu", "memory"]) :
    "vm_${pair[1]}_${pair[0]}" => {
      type             = pair[1] == "cpu" ? "compute.googleapis.com/instance/cpu/utilization" : "agent.googleapis.com/memory/percent_used"
      resource         = "gce_instance"
      scope            = "vm"
      role             = pair[0]
      lookback_seconds = 900
    }
  }
  platform_native_metrics = merge(local.platform_vm_metrics, {
    sql_cpu            = { type = "cloudsql.googleapis.com/database/cpu/utilization", resource = "cloudsql_database", scope = "sql", lookback_seconds = 900 }
    sql_memory         = { type = "cloudsql.googleapis.com/database/memory/utilization", resource = "cloudsql_database", scope = "sql", lookback_seconds = 900 }
    sql_disk           = { type = "cloudsql.googleapis.com/database/disk/utilization", resource = "cloudsql_database", scope = "sql", lookback_seconds = 900 }
    sql_connections    = { type = "cloudsql.googleapis.com/database/postgresql/num_backends", resource = "cloudsql_database", scope = "sql", lookback_seconds = 900 }
    run_quota_usage    = { type = "serviceruntime.googleapis.com/quota/allocation/usage", resource = "consumer_quota", scope = "quota", lookback_seconds = 900 }
    run_quota_limit    = { type = "serviceruntime.googleapis.com/quota/limit", resource = "consumer_quota", scope = "quota", lookback_seconds = 172800 }
    run_quota_exceeded = { type = "serviceruntime.googleapis.com/quota/exceeded", resource = "consumer_quota", scope = "quota", lookback_seconds = 900 }
  })
}

# Log-based metrics support counters/distributions, not instantaneous gauges.
# Gauge observations intentionally export distributions of samples (mean/buckets/count).
resource "google_logging_metric" "platform" {
  for_each    = local.platform_log_metrics
  project     = var.project_id
  name        = "jarvis_v1/${each.key}"
  description = each.value.description
  filter = join(" AND ", concat([
    each.key == "canary_result" ? "resource.type=\"global\"" : "resource.type=(\"gce_instance\" OR \"cloud_run_job\")",
    "jsonPayload.msg=\"platform.metric\"",
    "jsonPayload.schema_version=1",
    "jsonPayload.metric=\"${each.key}\"",
    "jsonPayload.environment=\"${var.env}\"",
    "jsonPayload.value>=0${each.value.kind == "counter" ? " AND jsonPayload.value=1" : ""}${lookup(each.value, "max_value", -1) >= 0 ? " AND jsonPayload.value<=${lookup(each.value, "max_value", 0)}" : ""}"
    ], [for label in each.value.labels :
    "jsonPayload.dimensions.${label}=(${join(" OR ", [for value in local.platform_metric_catalog.label_values[label] : jsonencode(value)])})"
  ]))
  value_extractor = each.value.kind == "counter" ? null : "EXTRACT(jsonPayload.value)"
  label_extractors = merge({ environment = "EXTRACT(jsonPayload.environment)", cloud = "EXTRACT(jsonPayload.cloud)" },
  { for label in each.value.labels : label => "EXTRACT(jsonPayload.dimensions.${label})" })
  metric_descriptor {
    metric_kind = "DELTA"
    value_type  = each.value.kind == "counter" ? "INT64" : "DISTRIBUTION"
    unit        = each.value.unit
    dynamic "labels" {
      for_each = toset(concat(["environment", "cloud"], each.value.labels))
      content {
        key        = labels.value
        value_type = "STRING"
      }
    }
  }
  dynamic "bucket_options" {
    for_each = each.value.kind == "counter" ? [] : [1]
    content {
      explicit_buckets {
        bounds = [0, 1, 2, 5, 10, 30, 60, 120, 300, 900, 1800, 3600, 7200, 10000, 100000, 1000000, 1000000000]
      }
    }
  }
  depends_on = [google_project_service.required, google_project_iam_member.deployer["roles/logging.configWriter"]]
}

output "platform_metrics" {
  value = {
    schema_version = 1
    project_id     = var.project_id
    environment    = var.env
    log_metrics = { for name, metric in google_logging_metric.platform : name => {
      type = "logging.googleapis.com/user/${metric.name}"
      kind = local.platform_metric_catalog.metrics[name].kind
    } }
    native = { for name, definition in local.platform_native_metrics : name => {
      type             = definition.type
      lookback_seconds = definition.lookback_seconds
      filter = join(" AND ", concat([
        "metric.type=\"${definition.type}\"", "resource.type=\"${definition.resource}\""
        ], definition.scope == "sql" ? ["resource.labels.database_id=\"${var.project_id}:${google_sql_database_instance.airflow.name}\""] :
        definition.scope == "quota" ? ["resource.labels.service=\"run.googleapis.com\"", "resource.labels.location=\"${var.region}\""] :
      ["resource.labels.instance_id=\"${local.platform_vm_ids[try(definition.role, "control")]}\""]))
    } }
  }
}
