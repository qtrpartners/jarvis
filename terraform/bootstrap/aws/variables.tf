variable "account_id" {
  type = string
  validation {
    condition     = can(regex("^[0-9]{12}$", var.account_id))
    error_message = "Specify the reviewed AWS account ID."
  }
}
variable "env" {
  type = string
  validation {
    condition     = contains(["dev", "stage", "prod"], var.env)
    error_message = "Select an explicit environment."
  }
}
variable "region" { type = string }
variable "state_bucket" {
  type = string
  validation {
    condition     = can(regex("^qtr-jarvis-(dev|stage|prod)-tfstate-[0-9]{12}-[a-z0-9-]+$", var.state_bucket)) && startswith(var.state_bucket, "qtr-jarvis-${var.env}-tfstate-${var.account_id}-")
    error_message = "The state bucket must identify this environment and account."
  }
}
variable "monthly_budget_usd" {
  type = number
  validation {
    condition     = var.monthly_budget_usd > 0 && var.monthly_budget_usd <= 10000
    error_message = "Supply a reviewed positive monthly cost threshold (at most USD 10000)."
  }
}
variable "github_repository" {
  type = string
  validation {
    condition     = can(regex("^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$", var.github_repository))
    error_message = "Use one exact GitHub owner/repository."
  }
}
variable "existing_github_oidc_provider_arn" {
  type    = string
  default = null
  validation {
    condition     = var.existing_github_oidc_provider_arn == null || try(var.existing_github_oidc_provider_arn == "arn:aws:iam::${var.account_id}:oidc-provider/token.actions.githubusercontent.com", false)
    error_message = "Reuse only this account's exact GitHub OIDC provider."
  }
}
variable "github_oidc_subject_prefix" {
  type        = string
  default     = null
  description = "Exact observed repository sub_claim_prefix; null retains the legacy name-only format."
  validation {
    condition = var.github_oidc_subject_prefix == null ? true : (
      var.github_oidc_subject_prefix == "repo:${var.github_repository}" || (
        can(regex("^repo:[A-Za-z0-9_.-]+@[1-9][0-9]*/[A-Za-z0-9_.-]+@[1-9][0-9]*$", var.github_oidc_subject_prefix)) &&
        replace(var.github_oidc_subject_prefix, "/@[0-9]+/", "") == "repo:${var.github_repository}"
      )
    )
    error_message = "Use this repository's exact legacy or immutable owner/repository-ID prefix, without context suffixes or wildcards."
  }
}
