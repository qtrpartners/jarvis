variable "marimo_token_secret_name" {
  description = "Optional Marimo token secret shell. Seed a URL-safe token outside Terraform; grant only the notebook identity."
  type        = string
  default     = null
  validation {
    condition     = var.marimo_token_secret_name == null || can(regex("^[A-Za-z0-9_-]{1,255}$", var.marimo_token_secret_name))
    error_message = "Use a Secret Manager secret name, never a token value."
  }
}
resource "google_secret_manager_secret" "marimo_token" {
  count     = var.marimo_token_secret_name == null ? 0 : 1
  project   = var.project_id
  secret_id = var.marimo_token_secret_name
  replication {
    auto {}
  }
  labels = local.common_labels
  lifecycle { prevent_destroy = true }
}
resource "google_secret_manager_secret_iam_member" "notebook_marimo" {
  count     = var.marimo_token_secret_name == null ? 0 : 1
  project   = var.project_id
  secret_id = google_secret_manager_secret.marimo_token[0].id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.roles["notebook"].email}"
}
output "marimo_token_secret_id" {
  description = "Secret reference only; select an explicit version in reviewed runtime configuration."
  value       = try(google_secret_manager_secret.marimo_token[0].id, null)
}
