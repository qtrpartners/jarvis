terraform {
  required_version = ">= 1.13.0, < 2.0.0"
  required_providers {
    google = { source = "hashicorp/google", version = "~> 8.2" }
    random = { source = "hashicorp/random", version = "~> 3.0" }
  }
  backend "gcs" { prefix = "research/tracking/stage" }
}
provider "google" {
  project                     = var.project_id
  region                      = var.region
  zone                        = var.zone
  impersonate_service_account = var.deployer_service_account
  billing_project             = var.project_id
  user_project_override       = true
}
variable "project_id" {
  type = string
  validation {
    condition     = var.project_id == "qtr-jarvis-stage"
    error_message = "This root is exclusively for the Jarvis staging tracking service."
  }
}
variable "region" { default = "us-central1" }
variable "zone" { default = "us-central1-a" }
variable "deployer_service_account" { type = string }
variable "host_image" {
  type = string
  validation {
    condition     = can(regex("^projects/qtr-jarvis-stage/global/images/jarvis-host-[a-z0-9-]+$", var.host_image))
    error_message = "A verified immutable staging host image is required."
  }
}
variable "build_enabled" { default = false }
locals {
  name   = "research-stage-tracking"
  labels = { application = "jarvis", environment = "stage", component = "tracking", owner = "platform", cost_center = "research", managed_by = "terraform" }
}
data "google_compute_network" "existing" { name = "research-stage-vpc" }
data "google_compute_subnetwork" "existing" { name = "research-stage-workloads" }
resource "google_service_account" "tracking" {
  account_id   = "jarvis-stage-tracking"
  display_name = "Stage experiment tracking and lineage"
}
resource "google_compute_instance" "tracking" {
  depends_on          = [google_service_account_iam_member.deployer_act_as]
  name                = local.name
  machine_type        = "e2-standard-2"
  zone                = var.zone
  deletion_protection = true
  labels              = local.labels
  tags                = ["research", "tracking"]
  boot_disk {
    initialize_params {
      image = var.host_image
      size  = 40
      type  = "pd-balanced"
    }
  }
  network_interface {
    network    = data.google_compute_network.existing.self_link
    subnetwork = data.google_compute_subnetwork.existing.self_link
  }
  service_account {
    email  = google_service_account.tracking.email
    scopes = ["cloud-platform"]
  }
  metadata = { enable-oslogin = "TRUE", block-project-ssh-keys = "TRUE", jarvis-host-image = var.host_image }
  shielded_instance_config {
    enable_secure_boot          = true
    enable_vtpm                 = true
    enable_integrity_monitoring = true
  }
}
resource "google_sql_database_instance" "tracking" {
  name                = "${local.name}-db"
  database_version    = "POSTGRES_16"
  region              = var.region
  deletion_protection = true
  settings {
    edition                     = "ENTERPRISE"
    tier                        = "db-custom-1-3840"
    availability_type           = "ZONAL"
    disk_size                   = 10
    disk_autoresize             = true
    disk_type                   = "PD_SSD"
    deletion_protection_enabled = true
    user_labels                 = local.labels
    ip_configuration {
      ipv4_enabled    = false
      private_network = data.google_compute_network.existing.self_link
      ssl_mode        = "ENCRYPTED_ONLY"
    }
    backup_configuration {
      enabled                        = true
      start_time                     = "05:00"
      point_in_time_recovery_enabled = true
      transaction_log_retention_days = 7
      backup_retention_settings {
        retained_backups = 14
        retention_unit   = "COUNT"
      }
    }
    maintenance_window {
      day          = 7
      hour         = 7
      update_track = "stable"
    }
  }
  lifecycle { ignore_changes = [settings[0].disk_size] }
}
resource "google_sql_database" "metadata" {
  for_each = toset(["mlflow", "mlflow_auth", "lineage"])
  name     = each.key
  instance = google_sql_database_instance.tracking.name
}
ephemeral "random_password" "database" {
  length  = 48
  special = false
}
ephemeral "random_password" "admin" {
  length  = 48
  special = false
}
ephemeral "random_password" "csrf" {
  length  = 64
  special = false
}
ephemeral "random_password" "lineage" {
  length  = 48
  special = false
}
resource "google_sql_user" "tracking" {
  instance            = google_sql_database_instance.tracking.name
  name                = "jarvis_tracking"
  password_wo         = ephemeral.random_password.database.result
  password_wo_version = 1
}
resource "google_secret_manager_secret" "runtime" {
  secret_id = "jarvis-stage-tracking-runtime"
  labels    = local.labels
  replication {
    auto {}
  }
}
resource "google_secret_manager_secret_version" "runtime" {
  secret = google_secret_manager_secret.runtime.id
  secret_data_wo = jsonencode({
    database_password = ephemeral.random_password.database.result
    admin_password    = ephemeral.random_password.admin.result
    csrf_secret       = ephemeral.random_password.csrf.result
    lineage_token     = ephemeral.random_password.lineage.result
  })
  secret_data_wo_version = 1
}
resource "google_secret_manager_secret_iam_member" "runtime" {
  secret_id = google_secret_manager_secret.runtime.id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.tracking.email}"
}
resource "google_project_iam_member" "sql_client" {
  project = var.project_id
  role    = "roles/cloudsql.client"
  member  = "serviceAccount:${google_service_account.tracking.email}"
}
resource "google_project_iam_member" "logs" {
  project = var.project_id
  role    = "roles/logging.logWriter"
  member  = "serviceAccount:${google_service_account.tracking.email}"
}
resource "google_storage_bucket" "artifacts" {
  name                        = "${var.project_id}-mlflow-artifacts"
  location                    = var.region
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"
  force_destroy               = false
  labels                      = local.labels
  versioning { enabled = true }
  retention_policy { retention_period = 604800 }
  soft_delete_policy { retention_duration_seconds = 2592000 }
  lifecycle_rule {
    action { type = "Delete" }
    condition {
      with_state                 = "ARCHIVED"
      days_since_noncurrent_time = 90
      num_newer_versions         = 1
    }
  }
}
resource "google_storage_bucket" "backup" {
  name                        = "${var.project_id}-mlflow-backups"
  location                    = var.region
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"
  force_destroy               = false
  labels                      = local.labels
  versioning { enabled = true }
  retention_policy { retention_period = 2592000 }
  soft_delete_policy { retention_duration_seconds = 2592000 }
  lifecycle_rule {
    action { type = "Delete" }
    condition { age = 90 }
  }
}
resource "google_storage_bucket_iam_member" "artifacts" {
  bucket = google_storage_bucket.artifacts.name
  role   = "roles/storage.objectUser"
  member = "serviceAccount:${google_service_account.tracking.email}"
}
resource "google_storage_bucket_iam_member" "backup" {
  bucket = google_storage_bucket.backup.name
  role   = "roles/storage.objectUser"
  member = "serviceAccount:${google_service_account.tracking.email}"
}
resource "google_artifact_registry_repository" "tracking" {
  repository_id = "jarvis-tracking"
  location      = var.region
  format        = "DOCKER"
  labels        = local.labels
}
resource "google_artifact_registry_repository_iam_member" "reader" {
  repository = google_artifact_registry_repository.tracking.name
  location   = var.region
  role       = "roles/artifactregistry.reader"
  member     = "serviceAccount:${google_service_account.tracking.email}"
}
resource "google_artifact_registry_repository_iam_member" "builder" {
  count      = var.build_enabled ? 1 : 0
  repository = google_artifact_registry_repository.tracking.name
  location   = var.region
  role       = "roles/artifactregistry.writer"
  member     = "serviceAccount:${google_service_account.tracking.email}"
}
output "host_id" { value = google_compute_instance.tracking.instance_id }
output "host" { value = google_compute_instance.tracking.name }
output "connection_name" { value = google_sql_database_instance.tracking.connection_name }
output "runtime_secret_version" { value = google_secret_manager_secret_version.runtime.name }
output "artifact_bucket" { value = google_storage_bucket.artifacts.name }
output "backup_bucket" { value = google_storage_bucket.backup.name }
output "runtime_identity" { value = google_service_account.tracking.email }
output "image_repository" { value = "${var.region}-docker.pkg.dev/${var.project_id}/${google_artifact_registry_repository.tracking.repository_id}" }

variable "operator_principals" { type = set(string) }
resource "google_service_account_iam_member" "deployer_act_as" {
  service_account_id = google_service_account.tracking.name
  role               = "roles/iam.serviceAccountUser"
  member             = "serviceAccount:${var.deployer_service_account}"
}
resource "google_service_account_iam_member" "operator_act_as" {
  for_each           = var.operator_principals
  service_account_id = google_service_account.tracking.name
  role               = "roles/iam.serviceAccountUser"
  member             = each.value
}
ephemeral "random_password" "researcher" {
  length  = 48
  special = false
}
resource "google_secret_manager_secret" "researcher" {
  secret_id = "jarvis-stage-mlflow-joshua"
  labels    = local.labels
  replication {
    auto {}
  }
}
resource "google_secret_manager_secret_version" "researcher" {
  secret                 = google_secret_manager_secret.researcher.id
  secret_data_wo         = jsonencode({ username = "joshua-myers", password = ephemeral.random_password.researcher.result })
  secret_data_wo_version = 1
}
resource "google_secret_manager_secret_iam_member" "bootstrap_researcher" {
  secret_id = google_secret_manager_secret.researcher.id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.tracking.email}"
}
resource "google_secret_manager_secret_iam_member" "researcher" {
  for_each  = var.operator_principals
  secret_id = google_secret_manager_secret.researcher.id
  role      = "roles/secretmanager.secretAccessor"
  member    = each.value
}
output "researcher_secret_version" { value = google_secret_manager_secret_version.researcher.name }
resource "google_artifact_registry_repository_iam_member" "publisher" {
  repository = google_artifact_registry_repository.tracking.name
  location   = var.region
  role       = "roles/artifactregistry.writer"
  member     = "serviceAccount:research-stage-ci@${var.project_id}.iam.gserviceaccount.com"
}
