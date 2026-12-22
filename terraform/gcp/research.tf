resource "google_storage_bucket" "research" {
  count                       = var.research_artifact_name == null ? 0 : 1
  name                        = var.research_artifact_name
  location                    = var.region
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"
  labels                      = local.common_labels
  force_destroy               = false
  versioning { enabled = true }
  lifecycle {
    precondition {
      condition     = !contains([var.bucket_name, var.airflow_log_bucket_name, var.scratch_bucket_name, var.backup_bucket_name], var.research_artifact_name)
      error_message = "Research artifacts require a distinct storage boundary."
    }
  }
}
resource "google_storage_bucket_iam_member" "research_reader" {
  count  = var.research_artifact_name == null ? 0 : 1
  bucket = google_storage_bucket.research[0].name
  role   = "roles/storage.objectViewer"
  member = "serviceAccount:${google_service_account.roles["notebook"].email}"
}
resource "google_storage_bucket_iam_member" "research_writer" {
  count  = var.research_artifact_name == null ? 0 : 1
  bucket = google_storage_bucket.research[0].name
  role   = "roles/storage.objectUser"
  member = "serviceAccount:${google_service_account.roles["research"].email}"
}
resource "google_cloud_run_v2_job" "research_analysis" {
  for_each            = var.research_artifact_name != null && var.research_application_image != null ? local.resource_catalog.classes : {}
  name                = each.key == "medium" ? "research-analysis" : "research-analysis-${each.key}"
  location            = var.region
  deletion_protection = var.workload_deletion_protection
  labels              = merge(local.common_labels, { resource_class = each.key, component = "research-analysis" })
  template {
    task_count  = 1
    parallelism = 1
    template {
      service_account = google_service_account.roles["research"].email
      max_retries     = 0
      timeout         = "${each.value.timeout_seconds + 30}s"
      containers {
        image = var.research_application_image
        resources { limits = { cpu = tostring(each.value.cpu), memory = "${each.value.memory_gib}Gi" } }
        env {
          name  = "RP_ENV"
          value = var.env
        }
        env {
          name  = "RP_CLOUD"
          value = "gcp"
        }
        env {
          name  = "RP_STORAGE_URI"
          value = "gs://${google_storage_bucket.research[0].name}"
        }
        dynamic "env" {
          for_each = var.research_runtime_environment
          content {
            name  = env.key
            value = env.value
          }
        }
      }
    }
  }
  lifecycle {
    precondition {
      condition = alltrue([for key in ["RP_ANALYSIS_CONFIG", "RP_RESOURCE_CONFIG"] :
      try(length(var.research_runtime_environment[key]) > 0, false)])
      error_message = "Research targets require reviewed analysis and resource profiles."
    }
  }
}
resource "google_cloud_run_v2_job_iam_member" "research_execute" {
  for_each = google_cloud_run_v2_job.research_analysis
  project  = var.project_id
  location = each.value.location
  name     = each.value.name
  role     = "roles/run.jobsExecutorWithOverrides"
  member   = "serviceAccount:${google_service_account.roles["notebook"].email}"
}
resource "google_cloud_run_v2_job_iam_member" "research_view" {
  for_each = google_cloud_run_v2_job.research_analysis
  project  = var.project_id
  location = each.value.location
  name     = each.value.name
  role     = "roles/run.viewer"
  member   = "serviceAccount:${google_service_account.roles["notebook"].email}"
}
output "research_storage_uri" { value = var.research_artifact_name == null ? null : "gs://${var.research_artifact_name}" }
output "research_runtime_identity" { value = google_service_account.roles["research"].email }
output "research_job_name" { value = "research-analysis" }

resource "google_logging_log_view" "research" {
  count    = length(google_cloud_run_v2_job.research_analysis) == 0 ? 0 : 1
  name     = "jarvis-research"
  parent   = "projects/${var.project_id}"
  location = "global"
  bucket   = "_Default"
  filter   = "resource.type=\"cloud_run_job\" AND resource.labels.job_name =~ \"^research-analysis(-small|-large-memory)?$\""
}
resource "google_logging_log_view_iam_member" "research_reader" {
  count      = length(google_logging_log_view.research)
  parent     = google_logging_log_view.research[0].parent
  location   = google_logging_log_view.research[0].location
  bucket     = google_logging_log_view.research[0].bucket
  name       = google_logging_log_view.research[0].name
  role       = "roles/logging.viewAccessor"
  member     = "serviceAccount:${google_service_account.roles["notebook"].email}"
  depends_on = [google_project_iam_member.deployer_log_view_policy]
}
output "research_log_view" {
  value = length(google_logging_log_view.research) == 0 ? null : "projects/${var.project_id}/locations/global/buckets/_Default/views/jarvis-research"
}
