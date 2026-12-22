# Synthetic worker has no market database, data bucket or vendor-secret grant.
resource "google_service_account" "canary" {
  project      = var.project_id
  account_id   = "jarvis-${var.env}-canary"
  display_name = "Synthetic canary only"
}
resource "google_secret_manager_secret" "canary" {
  project   = var.project_id
  secret_id = "jarvis-${var.env}-canary"
  replication {
    auto {}
  }
  depends_on = [google_project_service.required]
}
# Public test sentinel, deliberately NOT a credential. No real secret in state.
resource "google_secret_manager_secret_version" "canary" {
  secret      = google_secret_manager_secret.canary.id
  secret_data = "jarvis-synthetic-canary-v1"
}
resource "google_secret_manager_secret_iam_member" "canary" {
  secret_id = google_secret_manager_secret.canary.id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.canary.email}"
}
resource "google_project_iam_member" "canary_writer" {
  project = var.project_id
  role    = "roles/logging.logWriter"
  member  = "serviceAccount:${google_service_account.canary.email}"
}
resource "google_storage_bucket_iam_member" "canary" {
  for_each = toset(["worker", "controller"])
  bucket   = google_storage_bucket.scratch.name
  role     = "roles/storage.objectUser"
  member   = "serviceAccount:${each.key == "worker" ? google_service_account.canary.email : google_service_account.roles["control"].email}"
  condition {
    title      = "synthetic-prefix-only"
    expression = "resource.name.startsWith(\"projects/_/buckets/${google_storage_bucket.scratch.name}/objects/canaries/\")"
  }
}
resource "google_service_account_iam_member" "canary_deployer_act_as" {
  service_account_id = google_service_account.canary.name
  role               = "roles/iam.serviceAccountUser"
  member             = "serviceAccount:${google_service_account.roles["deployer"].email}"
}

resource "google_cloud_run_v2_job" "canary" {
  project  = var.project_id
  name     = "jarvis-${var.env}-canary"
  location = var.region
  labels   = merge(local.common_labels, { purpose = "synthetic_canary", cost_owner = "platform" })
  template {
    task_count  = 1
    parallelism = 1
    template {
      service_account = google_service_account.canary.email
      max_retries     = 0
      timeout         = "90s"
      containers {
        image   = var.application_image
        command = ["python", "-m", "jobs.synthetic_canary"]
        resources {
          limits = { cpu = "1", memory = "512Mi" }
        }
        dynamic "env" {
          for_each = { RP_PROJECT_ID = var.project_id, RP_ENV = var.env,
          RP_REGION = var.region, RP_CLOUD = "gcp", RP_CANARY_BUCKET = google_storage_bucket.scratch.name }
          content {
            name  = env.key
            value = env.value
          }
        }
      }
    }
  }
  depends_on = [google_project_service.required, google_service_account_iam_member.canary_deployer_act_as]
}
resource "google_cloud_run_v2_job_iam_member" "canary_execute" {
  project  = var.project_id
  location = var.region
  name     = google_cloud_run_v2_job.canary.name
  role     = "roles/run.jobsExecutorWithOverrides"
  member   = "serviceAccount:${google_service_account.roles["control"].email}"
}
resource "google_cloud_run_v2_job_iam_member" "canary_view" {
  project  = var.project_id
  location = var.region
  name     = google_cloud_run_v2_job.canary.name
  role     = "roles/run.viewer"
  member   = "serviceAccount:${google_service_account.roles["control"].email}"
}
resource "google_logging_log_view" "canary" {
  name     = "jarvis-canary"
  parent   = "projects/${var.project_id}"
  location = "global"
  bucket   = "_Default"
  filter   = "resource.type=\"cloud_run_job\" AND resource.labels.job_name=\"${google_cloud_run_v2_job.canary.name}\""
}
resource "google_logging_log_view_iam_member" "canary" {
  parent     = google_logging_log_view.canary.parent
  location   = "global"
  bucket     = "_Default"
  name       = google_logging_log_view.canary.name
  role       = "roles/logging.viewAccessor"
  member     = "serviceAccount:${google_service_account.roles["control"].email}"
  depends_on = [google_project_iam_member.deployer_log_view_policy]
}
output "synthetic_canaries" {
  value = {
    bucket           = google_storage_bucket.scratch.name
    job              = google_cloud_run_v2_job.canary.name
    log_view         = "projects/${var.project_id}/locations/global/buckets/_Default/views/jarvis-canary"
    schedule         = "*/15 * * * *"
    initially_paused = true
    live_qualified   = false
  }
}
# A never-created canary series is a failure candidate, not implicit health.
resource "google_monitoring_alert_policy" "canary_missing" {
  for_each              = toset(["object_io", "secret_access", "batch", "remote_logs", "notebook_tunnel"])
  project               = var.project_id
  display_name          = "Jarvis ${var.env}: missing synthetic ${each.key}"
  combiner              = "OR"
  enabled               = var.platform_alerts_enabled
  severity              = "WARNING"
  notification_channels = [google_monitoring_notification_channel.operations_email.name]
  conditions {
    display_name = "Expected 15-minute synthetic observations absent for 35 minutes"
    condition_prometheus_query_language {
      query                     = "absent_over_time({\"logging.googleapis.com/user/jarvis_v1/canary_result_count\",monitored_resource=\"global\",project_id=\"${var.project_id}\",environment=\"${var.env}\",canary=\"${each.key}\"}[35m])"
      duration                  = "0s"
      evaluation_interval       = "60s"
      disable_metric_validation = true
    }
  }
  documentation {
    mime_type = "text/markdown"
    content   = "Owner: platform_on_call. Check paused DAG, scheduler, canary identity and result logging. Missing is UNKNOWN. Runbook: https://github.com/qtrpartners/jarvis/blob/main/docs/synthetic-canaries.md."
  }
}
