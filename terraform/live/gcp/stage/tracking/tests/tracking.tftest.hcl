mock_provider "google" {
  mock_data "google_dns_managed_zone" {
    defaults = { dns_name = "stage.jarvis.internal." }
  }
  mock_data "google_compute_network" {
    defaults = { self_link = "https://www.googleapis.com/compute/v1/projects/qtr-jarvis-stage/global/networks/research-stage-vpc" }
  }
  mock_data "google_compute_subnetwork" {
    defaults = { self_link = "https://www.googleapis.com/compute/v1/projects/qtr-jarvis-stage/regions/us-central1/subnetworks/research-stage-workloads" }
  }
  mock_resource "google_service_account" {
    defaults = {
      name  = "projects/qtr-jarvis-stage/serviceAccounts/jarvis-stage-tracking@qtr-jarvis-stage.iam.gserviceaccount.com"
      email = "jarvis-stage-tracking@qtr-jarvis-stage.iam.gserviceaccount.com"
    }
  }
}
variables {
  project_id               = "qtr-jarvis-stage"
  deployer_service_account = "deployer@qtr-jarvis-stage.iam.gserviceaccount.com"
  host_image               = "projects/qtr-jarvis-stage/global/images/jarvis-host-fixture"
  operator_principals      = ["user:operator@example.invalid"]
}
run "private_tracking_boundaries" {
  command = plan
  assert {
    condition     = length(google_compute_instance.tracking.network_interface[0].access_config) == 0 && !google_sql_database_instance.tracking.settings[0].ip_configuration[0].ipv4_enabled
    error_message = "Tracking VM and metadata database must have no public IP."
  }
  assert {
    condition     = google_sql_database_instance.tracking.settings[0].backup_configuration[0].point_in_time_recovery_enabled && google_sql_database_instance.tracking.settings[0].backup_configuration[0].backup_retention_settings[0].retained_backups == 14
    error_message = "Dedicated tracking metadata requires fourteen backups and PITR."
  }
  assert {
    condition     = google_storage_bucket.artifacts.versioning[0].enabled && google_storage_bucket.artifacts.public_access_prevention == "enforced" && one(google_storage_bucket.artifacts.lifecycle_rule[0].condition).with_state == "ARCHIVED" && one(google_storage_bucket.artifacts.lifecycle_rule[0].condition).days_since_noncurrent_time == 90
    error_message = "Live artifacts survive indefinitely; old versions survive ninety days after replacement."
  }
  assert {
    condition     = length(google_artifact_registry_repository_iam_member.builder) == 0
    error_message = "The normal tracking runtime must not publish executable images."
  }
}
run "wrong_environment_rejected" {
  command = plan
  variables { project_id = "qtr-jarvis-prod" }
  expect_failures = [var.project_id]
}
