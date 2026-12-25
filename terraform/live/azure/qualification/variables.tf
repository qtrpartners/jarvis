variable "subscription_id" {
  type = string
  validation {
    condition     = can(regex("^[0-9a-f-]{36}$", var.subscription_id))
    error_message = "Select the reviewed staging subscription UUID."
  }
}
variable "tenant_id" {
  type = string
  validation {
    condition     = can(regex("^[0-9a-f-]{36}$", var.tenant_id))
    error_message = "Select the reviewed Entra tenant UUID."
  }
}
variable "operator_object_id" {
  type        = string
  description = "Existing accountable operator; sole initial owner/member of the new database-owner group."
  validation {
    condition     = can(regex("^[0-9a-f-]{36}$", var.operator_object_id))
    error_message = "Use the existing operator object UUID, never a worker/controller."
  }
}
variable "location" {
  type    = string
  default = "eastus"
}
variable "suffix" {
  type = string
  validation {
    condition     = can(regex("^[a-z0-9]{4,8}$", var.suffix))
    error_message = "Select a reviewed globally unique lowercase suffix."
  }
}
