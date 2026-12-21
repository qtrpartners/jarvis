variable "subscription_id" {
  type = string
}

variable "region" {
  type    = string
  default = "eastus"
}

variable "env" {
  type    = string
  default = "prod"
}

variable "name_suffix" {
  type        = string
  description = "Short random suffix; storage account and ACR names are globally unique."
}

variable "container_name" {
  type    = string
  default = "research"
}

variable "airflow_log_container_name" {
  type        = string
  default     = "airflow-logs"
  description = "Private container dedicated to Airflow task logs."
}

variable "scratch_container_name" {
  type        = string
  default     = "scratch"
  description = "Private container for temporary job and notebook scratch data."
}

variable "backup_container_name" {
  type        = string
  default     = "backups"
  description = "Private container reserved for backup and restore artifacts."
}

variable "db_sku" {
  type    = string
  default = "B_Standard_B1ms"
}

variable "control_vm_size" {
  type        = string
  default     = "Standard_B2s"
  description = "The control node only dispatches. If it needs more, compute is in the wrong place."
}

variable "feed_vm_size" {
  type    = string
  default = "Standard_B2s"
}

variable "notebook_vm_size" {
  type        = string
  default     = "Standard_D8s_v5"
  description = "Sized for interactive comfort. Deallocated when not in use."
}

variable "subnet_id" {
  type        = string
  description = "Existing VM subnet with Microsoft.Storage and Microsoft.KeyVault service endpoints."
}

variable "db_subnet_id" {
  type        = string
  description = "Existing empty subnet delegated to Microsoft.DBforPostgreSQL/flexibleServers."
}

variable "private_dns_zone_id" {
  type        = string
  description = "Private DNS zone ending in .postgres.database.azure.com, linked to the VM VNet."
}

variable "aci_subnet_id" {
  type        = string
  description = "Existing ACI subnet delegated to Microsoft.ContainerInstance/containerGroups with Storage and KeyVault service endpoints."
}

variable "admin_ssh_public_key" {
  type = string
}

variable "raw_cool_after_days" {
  type        = number
  default     = 90
  description = "Days before current raw-data blobs transition to the Cool tier."

  validation {
    condition     = var.raw_cool_after_days >= 1 && floor(var.raw_cool_after_days) == var.raw_cool_after_days
    error_message = "raw_cool_after_days must be a positive whole number."
  }
}

variable "log_delete_after_days" {
  type        = number
  default     = 90
  description = "Days before Airflow task-log blobs and their versions are permanently deleted."

  validation {
    condition     = var.log_delete_after_days >= 1 && floor(var.log_delete_after_days) == var.log_delete_after_days
    error_message = "log_delete_after_days must be a positive whole number."
  }
}

variable "scratch_delete_after_days" {
  type        = number
  default     = 14
  description = "Days before temporary scratch blobs and their versions are permanently deleted."

  validation {
    condition     = var.scratch_delete_after_days >= 1 && floor(var.scratch_delete_after_days) == var.scratch_delete_after_days
    error_message = "scratch_delete_after_days must be a positive whole number."
  }
}

variable "soft_delete_retention_days" {
  type        = number
  default     = 30
  description = "Recovery window for deleted blobs, directories, and containers in the hierarchical-namespace account."

  validation {
    condition     = var.soft_delete_retention_days >= 1 && var.soft_delete_retention_days <= 365 && floor(var.soft_delete_retention_days) == var.soft_delete_retention_days
    error_message = "soft_delete_retention_days must be a whole number from 1 through 365."
  }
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
  type        = string
  default     = null
  description = "Dedicated durable research report bucket/container; null keeps remote research disabled."
}
variable "research_application_image" {
  type        = string
  default     = null
  description = "Reviewed immutable project image; independent of the platform production image."
  validation {
    condition     = var.research_application_image == null || can(regex("@sha256:[0-9a-f]{64}$", var.research_application_image))
    error_message = "Research project images must be pinned by digest."
  }
}
variable "research_runtime_environment" {
  type        = map(string)
  default     = {}
  description = "Reviewed non-secret analysis, quarantine and resource profiles for the research worker."
  validation {
    condition = alltrue([for key in keys(var.research_runtime_environment) : contains([
      "RP_ANALYSIS_CONFIG", "RP_RESOURCE_CONFIG", "RP_DATA_QUARANTINE_CONFIG"
    ], key)])
    error_message = "Only non-secret reader/audit/admission profile configuration is permitted."
  }
}
