terraform {
  required_version = ">= 1.13, < 2.0"
  required_providers {
    google = { source = "hashicorp/google", version = "~> 8.2" }
  }
}
variable "project_id" { type = string }
variable "region" { type = string }
variable "environment" {
  type = string
  validation {
    condition     = contains(["dev", "stage", "prod"], var.environment)
    error_message = "Use an explicit environment."
  }
}
variable "service_account" { type = string }
variable "network" { type = string }
variable "subnetwork" { type = string }
variable "images" {
  type = map(string)
  validation {
    condition     = alltrue([for key, image in var.images : contains(["core", "quant", "ml", "gpu"], key) && can(regex("^[a-z0-9.-]+-docker.pkg.dev/[^@]+@sha256:[0-9a-f]{64}$", image))])
    error_message = "Use known profiles and immutable Artifact Registry digests."
  }
}
variable "runtime_environment" {
  description = "Reviewed non-secret analysis/admission/storage configuration, including managed=true."
  type        = map(string)
  validation {
    condition     = alltrue([for key in ["RP_ANALYSIS_CONFIG", "RP_RESOURCE_CONFIG", "RP_STORAGE_URI"] : contains(keys(var.runtime_environment), key)]) && try(jsondecode(var.runtime_environment["RP_RESOURCE_CONFIG"]).managed == true, false) && try(jsondecode(var.runtime_environment["RP_RESOURCE_CONFIG"]).state.plugin == "postgresql", false)
    error_message = "Managed cloud research needs governed analysis, durable storage and the shared managed PostgreSQL ledger."
  }
}
variable "executor_service_account" { type = string }
variable "admission_ca_secret" {
  type    = object({ secret = string, version = string })
  default = null
}
variable "synthetic_qualification" {
  type        = bool
  default     = false
  description = "Run the owned temporary database reproduction fixture, never a production workload."
}
locals {
  managed = jsondecode(file("${path.module}/../../../jobs/common/managed-compute.v1.json"))
  classes = jsondecode(file("${path.module}/../../../jobs/common/resource-classes.v1.json")).classes
  targets = merge(
    { for pair in setproduct([for name in keys(var.images) : name if name != "gpu"], keys(local.classes)) : "${pair[0]}-${pair[1]}" => merge(local.classes[pair[1]], { profile = pair[0], gpu = false }) },
    contains(keys(var.images), "gpu") ? { "gpu-gpu-l4" = merge(local.managed.classes["gpu-l4"], { profile = "gpu", gpu = true }) } : {}
  )
}
resource "google_cloud_run_v2_job" "profile" {
  for_each            = local.targets
  project             = var.project_id
  location            = var.region
  name                = each.key == "${each.value.profile}-medium" ? "research-${each.value.profile}" : "research-${each.key}"
  deletion_protection = false
  labels = {
    application    = "jarvis", environment = var.environment, runtime_profile = each.value.profile,
    resource_class = trimprefix(each.key, "${each.value.profile}-"), managed_by = "terraform",
    cost_project   = lookup(var.runtime_environment, "RP_COST_PROJECT", "jarvis"),
    cost_owner     = lookup(var.runtime_environment, "RP_COST_OWNER", "research")
  }
  lifecycle {
    precondition {
      condition     = (!var.synthetic_qualification || var.environment != "prod") && (!contains(keys(var.images), "gpu") || var.region == "us-central1")
      error_message = "Synthetic qualification cannot target production."
    }
  }
  template {
    task_count  = 1
    parallelism = 1
    template {
      service_account               = var.service_account
      max_retries                   = 0
      timeout                       = var.synthetic_qualification ? "930s" : "${each.value.timeout_seconds + 30}s"
      gpu_zonal_redundancy_disabled = each.value.gpu ? true : null
      dynamic "node_selector" {
        for_each = each.value.gpu ? [1] : []
        content { accelerator = "nvidia-l4" }
      }
      vpc_access {
        egress = "PRIVATE_RANGES_ONLY"
        network_interfaces {
          network    = var.network
          subnetwork = var.subnetwork
        }
      }
      dynamic "volumes" {
        for_each = var.admission_ca_secret == null ? [] : [var.admission_ca_secret]
        content {
          name = "admission-ca"
          secret {
            secret = volumes.value.secret
            items {
              version = volumes.value.version
              path    = "server-ca.pem"
            }
          }
        }
      }
      containers {
        image   = var.images[each.value.profile]
        command = var.synthetic_qualification ? ["python"] : null
        args    = var.synthetic_qualification ? ["-m", "jobs.common.profile_qualification", "--resource", trimprefix(each.key, "${each.value.profile}-")] : null
        dynamic "volume_mounts" {
          for_each = var.admission_ca_secret == null ? [] : [1]
          content {
            name       = "admission-ca"
            mount_path = "/etc/jarvis/admission"
          }
        }
        resources {
          limits = merge({ cpu = tostring(each.value.cpu), memory = "${each.value.memory_gib}Gi" }, each.value.gpu ? { "nvidia.com/gpu" = "1" } : {})
        }
        dynamic "env" {
          for_each = merge(var.runtime_environment, { RP_ENV = var.environment, RP_CLOUD = "gcp", RP_IMAGE_PROFILE = each.value.profile, RP_IMAGE_DIGEST = split("@", var.images[each.value.profile])[1] })
          content {
            name  = env.key
            value = env.value
          }
        }
      }
    }
  }
}
resource "google_cloud_run_v2_job_iam_member" "executor" {
  for_each = google_cloud_run_v2_job.profile
  project  = var.project_id
  location = var.region
  name     = each.value.name
  role     = "roles/run.jobsExecutorWithOverrides"
  member   = "serviceAccount:${var.executor_service_account}"
}
resource "google_cloud_run_v2_job_iam_member" "viewer" {
  for_each = google_cloud_run_v2_job.profile
  project  = var.project_id
  location = var.region
  name     = each.value.name
  role     = "roles/run.viewer"
  member   = "serviceAccount:${var.executor_service_account}"
}
output "jobs" { value = { for name, job in google_cloud_run_v2_job.profile : name => job.id } }

output "profile_targets" { value = { for profile in keys(var.images) : profile => "research-${profile}" } }
