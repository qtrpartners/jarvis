# Production releases may change application versions, never infrastructure.
# This identity is distinct from both the image publisher and Terraform deployer.
resource "google_service_account" "promoter" {
  count        = var.env == "prod" ? 1 : 0
  project      = var.project_id
  account_id   = "${local.name_prefix}-promoter"
  display_name = "Protected production application promotion"
  depends_on   = [google_project_service.required]
}

resource "google_service_account_iam_member" "promoter_workload_identity" {
  count              = var.env == "prod" ? 1 : 0
  service_account_id = google_service_account.promoter[0].name
  role               = "roles/iam.workloadIdentityUser"
  member             = "principalSet://iam.googleapis.com/${google_iam_workload_identity_pool.github.name}/attribute.repository_id/${var.github_repository_id}"
  depends_on         = [google_iam_workload_identity_pool_provider.github]
}

resource "google_project_iam_custom_role" "promotion_metadata" {
  depends_on = [google_project_service.required]

  count   = var.env == "prod" ? 1 : 0
  project = var.project_id
  role_id = "jarvisPromotionMetadata"
  title   = "Jarvis application promotion metadata"
  permissions = [
    "compute.instances.get",
    "compute.instances.list",
    "compute.projects.get",
    "compute.zoneOperations.get",
    "resourcemanager.projects.get",
    "run.locations.get",
    "run.operations.get",
    "serviceusage.services.use",
  ]
}

resource "google_project_iam_member" "promotion_metadata" {
  count   = var.env == "prod" ? 1 : 0
  project = var.project_id
  role    = google_project_iam_custom_role.promotion_metadata[0].name
  member  = "serviceAccount:${google_service_account.promoter[0].email}"
}

resource "google_project_iam_member" "promoter_iap" {
  count   = var.env == "prod" ? 1 : 0
  project = var.project_id
  role    = "roles/iap.tunnelResourceAccessor"
  member  = "serviceAccount:${google_service_account.promoter[0].email}"
  condition {
    title      = "production-promotion-ssh-only"
    expression = "destination.port == 22"
  }
}

locals {
  promotion_instances = var.env == "prod" ? {
    control  = google_compute_instance.control.name
    feed     = google_compute_instance.feed.name
    notebook = google_compute_instance.notebook.name
  } : {}
}

resource "google_compute_instance_iam_member" "promoter_login" {
  for_each      = local.promotion_instances
  project       = var.project_id
  zone          = var.zone
  instance_name = each.value
  role          = "roles/compute.osAdminLogin"
  member        = "serviceAccount:${google_service_account.promoter[0].email}"
  lifecycle {
    replace_triggered_by = [google_compute_instance.control.instance_id, google_compute_instance.feed.instance_id, google_compute_instance.notebook.instance_id]
  }
}

resource "google_compute_instance_iam_member" "promoter_power" {
  for_each      = local.promotion_instances
  project       = var.project_id
  zone          = var.zone
  instance_name = each.value
  role          = google_project_iam_custom_role.instance_power_operator.name
  member        = "serviceAccount:${google_service_account.promoter[0].email}"
  lifecycle {
    replace_triggered_by = [google_compute_instance.control.instance_id, google_compute_instance.feed.instance_id, google_compute_instance.notebook.instance_id]
  }
}

resource "google_service_account_iam_member" "promoter_act_as" {
  for_each           = var.env == "prod" ? { for name, role in local.runtime_service_accounts : name => role if name != "research" } : {}
  service_account_id = google_service_account.roles[each.key].name
  role               = "roles/iam.serviceAccountUser"
  member             = "serviceAccount:${google_service_account.promoter[0].email}"
}

resource "google_artifact_registry_repository_iam_member" "promoter_writer" {
  count      = var.env == "prod" ? 1 : 0
  project    = var.project_id
  location   = google_artifact_registry_repository.images.location
  repository = google_artifact_registry_repository.images.repository_id
  role       = "roles/artifactregistry.writer"
  member     = "serviceAccount:${google_service_account.promoter[0].email}"
}

resource "google_project_iam_custom_role" "promotion_job" {
  depends_on = [google_project_service.required]

  count   = var.env == "prod" ? 1 : 0
  project = var.project_id
  role_id = "jarvisPromotionJob"
  title   = "Jarvis permanent batch application release"
  permissions = [
    "run.jobs.get", "run.jobs.update", "run.jobs.run", "run.jobs.runWithOverrides",
    "run.executions.get", "run.executions.list",
  ]
}

resource "google_cloud_run_v2_job_iam_member" "promoter" {
  count    = var.env == "prod" ? 1 : 0
  project  = var.project_id
  location = google_cloud_run_v2_job.research.location
  name     = google_cloud_run_v2_job.research.name
  role     = google_project_iam_custom_role.promotion_job[0].name
  member   = "serviceAccount:${google_service_account.promoter[0].email}"
}

# Staging owns its repository's outbound promotion-reader grants. No data,
# scratch, logs, secrets, or runtime impersonation are shared with production.
resource "google_artifact_registry_repository_iam_member" "promotion_readers" {
  for_each   = var.artifact_promotion_readers
  project    = var.project_id
  location   = google_artifact_registry_repository.images.location
  repository = google_artifact_registry_repository.images.repository_id
  role       = "roles/artifactregistry.reader"
  member     = each.value
  lifecycle {
    precondition {
      condition     = var.env == "stage"
      error_message = "Only staging may grant source-image promotion access."
    }
  }
}

output "promotion_service_account" {
  value = var.env == "prod" ? google_service_account.promoter[0].email : null
}

resource "google_cloud_run_v2_job_iam_member" "class_promoter" {
  for_each = var.env == "prod" ? google_cloud_run_v2_job.resource_class : {}
  project  = var.project_id
  location = each.value.location
  name     = each.value.name
  role     = google_project_iam_custom_role.promotion_job[0].name
  member   = "serviceAccount:${google_service_account.promoter[0].email}"
}
