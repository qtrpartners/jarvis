variable "resource_admission" {
  description = "Reviewed PostgreSQL admission profile and private Cloud Run attachment. Secret versions contain credentials; this object never does."
  type = object({
    profile      = string
    network      = string
    subnetwork   = string
    network_tags = list(string)
    ca_secret    = string
    ca_version   = string
  })
  default = null

  validation {
    condition = var.resource_admission == null ? true : try(
      jsondecode(var.resource_admission.profile).state.plugin == "postgresql" &&
      jsondecode(var.resource_admission.profile).state.sslmode == "verify-full" &&
      jsondecode(var.resource_admission.profile).state.sslrootcert == "/etc/jarvis/admission/server-ca.pem" &&
      jsondecode(var.resource_admission.profile).state.secret_provider == "gcp" &&
      jsondecode(var.resource_admission.profile).state.secret_project_id == var.project_id &&
      jsondecode(var.resource_admission.profile).state.database != "airflow" &&
      can(regex("^[A-Za-z0-9.-]+$", jsondecode(var.resource_admission.profile).state.host)) &&
      try(jsondecode(var.resource_admission.profile).initialize, false) == false &&
      length(setsubtract(toset(keys(jsondecode(var.resource_admission.profile))), toset(["state", "initialize"]))) == 0 &&
      length(setsubtract(toset(keys(jsondecode(var.resource_admission.profile).state)), toset([
        "plugin", "host", "port", "database", "user", "sslmode", "sslrootcert",
        "secret_provider", "secret_project_id", "secret_id", "connect_timeout_seconds", "connect_attempts"
      ]))) == 0 &&
      can(regex("^projects/${var.project_id}/secrets/[^/]+/versions/[1-9][0-9]*$", jsondecode(var.resource_admission.profile).state.secret_id)) &&
      can(regex("^projects/${var.project_id}/secrets/[^/]+$", var.resource_admission.ca_secret)) &&
      can(regex("^[1-9][0-9]*$", var.resource_admission.ca_version)) &&
      length(var.resource_admission.network_tags) > 0,
      false
    )
    error_message = "Admission needs a separate PostgreSQL database, verify-full TLS, pinned same-project runtime/CA secret versions, private attachment tags, and initialize=false; inline credentials are forbidden."
  }
}

output "resource_admission_profile" {
  value = var.resource_admission == null ? null : var.resource_admission.profile
}
