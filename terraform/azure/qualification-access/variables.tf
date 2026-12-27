variable "subscription_id" { type = string }
variable "control_resource_group" { type = string }
variable "control_vnet_name" { type = string }
variable "runner_subnet_id" { type = string }
variable "controller_identity_id" { type = string }
variable "publisher_identity_id" { type = string }
variable "operator_ssh_public_key" {
  type = string
  validation {
    condition     = startswith(var.operator_ssh_public_key, "ssh-ed25519 ")
    error_message = "Supply only the qualification operator's Ed25519 public key."
  }
}
variable "image_urn" {
  type = string
  validation {
    condition     = can(regex("^Canonical:ubuntu-24_04-lts:server:[0-9.]+$", var.image_urn))
    error_message = "Pin a verified stable x64 Ubuntu 24.04 image; latest/daily images are not accepted."
  }
}
variable "suffix" {
  type = string
  validation {
    condition     = can(regex("^[a-z0-9]{4,8}$", var.suffix))
    error_message = "Use the reviewed staging suffix."
  }
}
variable "expires_at" {
  type        = string
  description = "Reviewed UTC retirement deadline, at most twelve hours after provisioning. This tag is not an automatic shutdown."
  validation {
    condition     = can(timeadd(var.expires_at, "0s"))
    error_message = "Supply an RFC3339 UTC retirement deadline."
  }
}
