variable "project_id" {
  type        = string
  description = "Dedicated GCP staging project ID."

  validation {
    condition = (
      can(regex("^[a-z][a-z0-9-]{4,28}[a-z0-9]$", var.project_id)) &&
      can(regex("-stage$", var.project_id))
    )
    error_message = "project_id must be valid and end in -stage."
  }
}

variable "region" {
  type    = string
  default = "us-central1"
}

variable "zone" {
  type    = string
  default = "us-central1-a"
}

variable "bucket_name" {
  type        = string
  description = "Globally unique staging data bucket name."
}

variable "airflow_log_bucket_name" {
  type        = string
  description = "Globally unique staging Airflow-log bucket name."
}

variable "scratch_bucket_name" {
  type        = string
  description = "Globally unique staging scratch bucket name."
}

variable "backup_bucket_name" {
  type        = string
  description = "Globally unique staging backup bucket name."
}

variable "billing_account_id" {
  type        = string
  description = "Cloud Billing account that owns the staging budget."
}

variable "alert_email" {
  type        = string
  description = "Operational recipient for staging budget and quota alerts."
}

variable "monthly_budget_usd" {
  type        = number
  description = "Approved whole-dollar monthly staging budget."
}

variable "deployer_principals" {
  type        = set(string)
  description = "Named principals allowed to impersonate the staging Terraform deployer."
}

variable "operator_principals" {
  type        = set(string)
  description = "Named users or groups allowed to operate staging VMs through IAP and OS Admin Login."
}

variable "github_repository" {
  type        = string
  description = "Exact GitHub repository in owner/name form."
}

variable "github_repository_id" {
  type        = string
  description = "Immutable numeric GitHub repository ID."
}

variable "github_repository_owner_id" {
  type        = string
  description = "Immutable numeric GitHub owner ID."
}

variable "shared_storage_buckets" {
  type = map(object({
    project_id         = string
    source_environment = string
    location           = string
    owner              = string
    classification     = string
    approval_id        = string
    review_on          = string
    workload_access    = map(string)
  }))
  description = "Approved cross-project Cloud Storage grants. Empty means default deny."
  default     = {}
}

variable "shared_bigquery_datasets" {
  type = map(object({
    project_id         = string
    dataset_id         = string
    source_environment = string
    location           = string
    owner              = string
    classification     = string
    approval_id        = string
    review_on          = string
    workload_access    = map(string)
  }))
  description = "Approved cross-project BigQuery grants. Empty means default deny."
  default     = {}
}

variable "db_tier" {
  type    = string
  default = "db-g1-small"
}

variable "control_machine_type" {
  type    = string
  default = "e2-small"
}

variable "feed_machine_type" {
  type    = string
  default = "e2-small"
}

variable "notebook_machine_type" {
  type    = string
  default = "n2-standard-4"
}

variable "host_images" {
  type = object({
    control  = string
    feed     = string
    notebook = string
  })
  description = "Reviewed immutable host image references for staging VMs."
}

variable "host_replacement_role" {
  type        = string
  description = "One VM role approved for host image replacement."
  default     = null
  nullable    = true
}

variable "application_image" {
  type        = string
  description = "Validated application reference pinned by digest for the initial batch job."
}

variable "deployer_service_account" {
  type        = string
  default     = null
  nullable    = true
  description = "Impersonated infrastructure deployer; null uses the named bootstrap user. Billing always uses the named billing administrator's ADC."
}

variable "artifact_promotion_readers" {
  type        = set(string)
  default     = []
  description = "Approved production promoters with source-image read access only."
}

variable "notebook_egress" {
  description = "Approved IPv4 database/service endpoints only; empty denies notebook egress. Never allow vendor/public proxy endpoints."
  type        = list(object({ cidr = string, protocol = string, port = number }))
  default     = []
  validation {
    condition = length(var.notebook_egress) <= 64 && alltrue([
      for rule in var.notebook_egress :
      can(cidrhost(rule.cidr, 0)) && !strcontains(rule.cidr, ":") &&
      try(tonumber(split("/", rule.cidr)[1]) >= 24, false) &&
      contains(["tcp", "udp"], rule.protocol) &&
      rule.port >= 1 && rule.port <= 65535 && floor(rule.port) == rule.port
    ])
    error_message = "Use at most 64 explicit IPv4 /24-or-narrower endpoints with TCP/UDP ports; world routes are forbidden."
  }
}

variable "research_artifact_name" {
  type    = string
  default = null
}
variable "research_application_image" {
  type    = string
  default = null
}
variable "research_runtime_environment" {
  type    = map(string)
  default = {}
}

variable "resource_admission" {
  type = object({
    profile      = string
    network      = string
    subnetwork   = string
    network_tags = list(string)
    ca_secret    = string
    ca_version   = string
  })
  default = null
}

variable "notebook_private_platform_access" {
  type    = bool
  default = false
}

variable "platform_alerts_enabled" {
  type    = bool
  default = false
}
variable "critical_notification_channels" {
  type    = list(string)
  default = []
}
variable "enable_alert_route_drill" {
  type    = bool
  default = false
}
variable "storage_growth_warning_bytes" {
  type    = number
  default = 107374182400
}

variable "marimo_token_secret_name" {
  type        = string
  default     = null
  description = "Optional empty token secret shell; seed its value outside Terraform."
}
