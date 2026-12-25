variable "environment" {
  type = string
  validation {
    condition     = contains(["dev", "stage", "prod"], var.environment)
    error_message = "Use a separately isolated dev, stage or prod environment."
  }
}
variable "location" { type = string }
variable "suffix" {
  type = string
  validation {
    condition     = can(regex("^[a-z0-9]{4,8}$", var.suffix))
    error_message = "Use a globally unique 4-8 character lowercase suffix."
  }
}
variable "network_cidr" {
  type = string
  validation {
    condition     = can(cidrhost(var.network_cidr, 0)) && can(regex("^(10\\.[0-9]{1,3}|172\\.(1[6-9]|2[0-9]|3[01])|192\\.168)\\.0\\.0/16$", var.network_cidr))
    error_message = "Use a dedicated non-overlapping private IPv4 /16."
  }
}
variable "enable_jobs" {
  type        = bool
  default     = false
  description = "Enable only after private image mirroring, owner admission bootstrap and reviewed database profiles."
}
variable "maximum_profile_nodes" {
  type    = number
  default = 2
  validation {
    condition     = contains([1, 2], var.maximum_profile_nodes)
    error_message = "The reviewed profile ceiling is one or two nodes."
  }
}
variable "log_daily_quota_gb" {
  type    = number
  default = -1
  validation {
    condition     = var.log_daily_quota_gb == -1 || (var.log_daily_quota_gb >= 0.023 && var.log_daily_quota_gb <= 1)
    error_message = "Use the production default or a bounded qualification daily log cap."
  }
}
variable "controller_principal_id" {
  type        = string
  description = "Existing dedicated trusted dispatcher identity; start/action permits template overrides."
}
variable "administrator_object_id" {
  type        = string
  description = "Entra database owner group. Never use a worker or controller identity."
}
variable "administrator_name" { type = string }
variable "tenant_id" { type = string }
variable "application_image" {
  type = string
  validation {
    condition     = can(regex("^[a-z0-9.-]+\\.azurecr\\.io/[a-z0-9/_-]+@sha256:[a-f0-9]{64}$", var.application_image))
    error_message = "Use an immutable reviewed ACR digest. Mirror it to the private registry before admission."
  }
}
variable "runtime_environment" {
  type        = map(string)
  description = "Reviewed non-secret database reader/derived profiles. Admission configuration is owned by this module."
  default     = {}
  validation {
    condition = alltrue([for key, value in var.runtime_environment : contains([
      "RP_DATA_ACCESS_CONFIG", "RP_DATA_QUARANTINE_CONFIG", "RP_DERIVED_POLICY", "RP_INCREMENTAL_CONFIG", "RP_COST_PROJECT", "RP_COST_OWNER"
    ], key) && !strcontains(value, "\n") && !strcontains(value, "\r")])
    error_message = "Only explicit non-secret worker profile keys are accepted."
  }
}
variable "research_image" {
  type    = string
  default = null
  validation {
    condition     = var.research_image == null || can(regex("^[a-z0-9.-]+\\.azurecr\\.io/[a-z0-9/_-]+@sha256:[a-f0-9]{64}$", var.research_image))
    error_message = "Research requires a separately reviewed immutable ACR image."
  }
}
variable "research_environment" {
  type    = map(string)
  default = {}
  validation {
    condition = alltrue([for key, value in var.research_environment : contains([
      "RP_ANALYSIS_CONFIG", "RP_DATA_QUARANTINE_CONFIG", "RP_COST_PROJECT", "RP_COST_OWNER"
    ], key) && !strcontains(value, "\n") && !strcontains(value, "\r")])
    error_message = "Only approved non-secret research profiles are accepted."
  }
}
variable "peer_vnet_id" {
  type        = string
  description = "Private controller VNet; operator access requires VPN/Bastion or a private self-hosted runner."
}
variable "peer_vnet_name" { type = string }
variable "peer_resource_group" { type = string }
variable "approved_data_endpoints" {
  type    = list(object({ cidr = string, port = number }))
  default = []
  validation {
    condition     = length(var.approved_data_endpoints) <= 64 && alltrue([for rule in var.approved_data_endpoints : !strcontains(rule.cidr, ":") && can(cidrhost(rule.cidr, 0)) && try(tonumber(split("/", rule.cidr)[1]) >= 24, false) && contains([443, 5432], rule.port)])
    error_message = "Only reviewed /24-or-narrower data endpoints on TLS ports are allowed."
  }
}
variable "publisher_principal_id" {
  type        = string
  default     = null
  description = "Optional dedicated private CI image publisher; never the runtime dispatcher."
}
variable "publisher_enabled" {
  type        = bool
  default     = false
  description = "Set true when the optional publisher principal ID is computed by the same plan."
}

variable "runtime_environment_by_class" {
  type        = map(map(string))
  default     = {}
  description = "Optional reviewed per-class reader/derived profiles, rendered after identity creation."
  validation {
    condition = alltrue([for name, profile in var.runtime_environment_by_class : contains(["small", "medium", "large-memory"], name) && alltrue([for key, value in profile : contains([
      "RP_DATA_ACCESS_CONFIG", "RP_DATA_QUARANTINE_CONFIG", "RP_DERIVED_POLICY", "RP_INCREMENTAL_CONFIG", "RP_COST_PROJECT", "RP_COST_OWNER"
    ], key) && !strcontains(value, "\n") && !strcontains(value, "\r")])])
    error_message = "Per-class profiles accept only named classes and non-secret deployment fields."
  }
}
variable "research_environment_by_class" {
  type        = map(map(string))
  default     = {}
  description = "Reviewed analysis/audit profiles using each research worker identity."
  validation {
    condition = alltrue([for name, profile in var.research_environment_by_class : contains(["small", "medium", "large-memory"], name) && alltrue([for key, value in profile : contains([
      "RP_ANALYSIS_CONFIG", "RP_DATA_QUARANTINE_CONFIG", "RP_COST_PROJECT", "RP_COST_OWNER"
    ], key) && !strcontains(value, "\n") && !strcontains(value, "\r")])])
    error_message = "Per-class research profiles accept only named classes and approved non-secret fields."
  }
}
