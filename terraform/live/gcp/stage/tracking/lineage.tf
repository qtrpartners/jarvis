variable "seed_tls_enabled" { default = false }
resource "google_storage_bucket" "lineage" {
  name                        = "${var.project_id}-lineage-events"
  location                    = var.region
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"
  force_destroy               = false
  labels                      = merge(local.labels, { component = "lineage" })
  versioning { enabled = true }
  retention_policy { retention_period = 604800 }
  soft_delete_policy { retention_duration_seconds = 2592000 }
  # Durable intent has no unconditional TTL; classified retention is a separate
  # policy. Replay batches and event payloads are bounded without losing backlog.
}
locals {
  lineage_publishers     = toset(["control", "job", "research"])
  lineage_storage_grants = { for pair in setproduct(local.lineage_publishers, ["roles/storage.objectCreator", "roles/storage.objectViewer"]) : "${pair[0]} ${pair[1]}" => { identity = pair[0], role = pair[1] } }
}
resource "google_storage_bucket_iam_member" "lineage_publisher" {
  for_each = local.lineage_storage_grants
  bucket   = google_storage_bucket.lineage.name
  role     = each.value.role
  member   = "serviceAccount:research-stage-${each.value.identity}@${var.project_id}.iam.gserviceaccount.com"
}
resource "google_storage_bucket_iam_member" "lineage_replay" {
  bucket = google_storage_bucket.lineage.name
  role   = "roles/storage.objectUser"
  member = "serviceAccount:${google_service_account.tracking.email}"
}
ephemeral "random_password" "lineage_publisher" {
  length  = 48
  special = false
}
resource "google_secret_manager_secret" "lineage_publisher" {
  secret_id = "jarvis-stage-lineage-publisher"
  labels    = local.labels
  replication {
    auto {}
  }
}
resource "google_secret_manager_secret_version" "lineage_publisher" {
  secret                 = google_secret_manager_secret.lineage_publisher.id
  secret_data_wo         = ephemeral.random_password.lineage_publisher.result
  secret_data_wo_version = 1
}
resource "google_secret_manager_secret_iam_member" "lineage_publisher" {
  for_each  = local.lineage_publishers
  secret_id = google_secret_manager_secret.lineage_publisher.id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:research-stage-${each.value}@${var.project_id}.iam.gserviceaccount.com"
}
resource "google_secret_manager_secret_iam_member" "lineage_sink_token" {
  secret_id = google_secret_manager_secret.lineage_publisher.id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.tracking.email}"
}
resource "google_secret_manager_secret" "lineage_tls" {
  secret_id = "jarvis-stage-lineage-tls"
  labels    = local.labels
  replication {
    auto {}
  }
}
resource "google_secret_manager_secret_iam_member" "lineage_tls" {
  secret_id = google_secret_manager_secret.lineage_tls.id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.tracking.email}"
}
resource "google_secret_manager_secret_iam_member" "lineage_tls_seed" {
  count     = var.seed_tls_enabled ? 1 : 0
  secret_id = google_secret_manager_secret.lineage_tls.id
  role      = "roles/secretmanager.secretVersionAdder"
  member    = "serviceAccount:${google_service_account.tracking.email}"
}
data "google_dns_managed_zone" "existing" { name = "research-stage-private" }
resource "google_dns_record_set" "lineage" {
  managed_zone = data.google_dns_managed_zone.existing.name
  name         = "tracking.${data.google_dns_managed_zone.existing.dns_name}"
  type         = "A"
  ttl          = 300
  rrdatas      = [google_compute_instance.tracking.network_interface[0].network_ip]
}
resource "google_compute_firewall" "lineage" {
  name                    = "research-stage-lineage-private-tls"
  network                 = data.google_compute_network.existing.self_link
  direction               = "INGRESS"
  source_ranges           = ["10.20.0.0/20"]
  target_service_accounts = [google_service_account.tracking.email]
  allow {
    protocol = "tcp"
    ports    = ["5001"]
  }
  log_config { metadata = "INCLUDE_ALL_METADATA" }
}
output "lineage_outbox_uri" { value = "gs://${google_storage_bucket.lineage.name}" }
output "lineage_token_version" { value = google_secret_manager_secret_version.lineage_publisher.name }
output "lineage_endpoint" { value = "https://${trimsuffix(google_dns_record_set.lineage.name, ".")}:5001" }
