variable "notebook_private_platform_access" {
  description = "Opt-in private DNS for the exact registry, storage, telemetry and secret API hosts used by notebooks; requires the restricted VIP egress rule."
  type        = bool
  default     = false
  validation {
    condition = !var.notebook_private_platform_access || anytrue([
      for rule in var.notebook_egress : rule.cidr == "199.36.153.4/30" && rule.protocol == "tcp" && rule.port == 443
    ])
    error_message = "Private notebook platform DNS requires explicit TCP/443 egress to the restricted Google API VIP only."
  }
}

locals {
  notebook_platform_hosts = var.notebook_private_platform_access ? toset([
    "${var.region}-docker.pkg.dev",
    "storage.googleapis.com",
    "logging.googleapis.com",
    "monitoring.googleapis.com",
    "secretmanager.googleapis.com",
  ]) : toset([])
}

# Exact service hostnames only. Do not shadow googleapis.com, pkg.dev or root.
# Other staging roles retain their existing routes for unrelated API hosts.
resource "google_dns_managed_zone" "notebook_platform" {
  for_each    = local.notebook_platform_hosts
  project     = var.project_id
  name        = "${local.name_prefix}-platform-${replace(each.key, ".", "-")}"
  dns_name    = "${each.key}."
  visibility  = "private"
  description = "Exact platform API host through restricted Google API VIPs"
  labels      = local.common_labels
  private_visibility_config {
    networks { network_url = var.network_self_link }
  }
}

resource "google_dns_record_set" "notebook_platform" {
  for_each     = google_dns_managed_zone.notebook_platform
  project      = var.project_id
  managed_zone = each.value.name
  name         = each.value.dns_name
  type         = "A"
  ttl          = 60
  rrdatas      = ["199.36.153.4", "199.36.153.5", "199.36.153.6", "199.36.153.7"]
}
