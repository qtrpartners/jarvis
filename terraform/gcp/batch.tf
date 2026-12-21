# Named definitions are required: execute overrides cannot change CPU/memory.
locals {
  resource_catalog = jsondecode(file("${path.module}/../../jobs/common/resource-classes.v1.json"))
}

resource "google_cloud_run_v2_job" "research" {
  name                = "research-job"
  location            = var.region
  labels              = merge(local.common_labels, { resource_class = "medium", resource_policy = local.resource_catalog.revision, cost_project = "jarvis", cost_owner = "research" })
  deletion_protection = var.workload_deletion_protection

  template {
    task_count  = 1
    parallelism = 1
    template {
      service_account = google_service_account.roles["job"].email
      max_retries     = 0 # Airflow owns retries; two retry layers is one too many.
      timeout         = "${local.resource_catalog.classes.medium.timeout_seconds + 30}s"

      containers {
        # Updated by `ctl deploy`. Ignored below so Terraform does not fight it.
        image = var.application_image

        resources {
          limits = {
            cpu    = tostring(local.resource_catalog.classes.medium.cpu)
            memory = "${local.resource_catalog.classes.medium.memory_gib}Gi"
          }
        }

        env {
          name  = "RP_RESOURCE_CLASS"
          value = "medium"
        }
        env {
          name  = "RP_ENV"
          value = var.env
        }
        env {
          name  = "RP_PROJECT_ID"
          value = var.project_id
        }
        env {
          name  = "RP_REGION"
          value = var.region
        }
        env {
          name  = "RP_STORAGE_URI"
          value = "gs://${google_storage_bucket.data.name}"
        }
        env {
          name  = "RP_SCRATCH_URI"
          value = "gs://${google_storage_bucket.scratch.name}"
        }
        env {
          name  = "RP_CLOUD"
          value = "gcp"
        }
        env {
          name  = "RP_VENDOR_CREDENTIAL_SECRET_ID"
          value = google_secret_manager_secret.vendor_credentials.secret_id
        }
      }
    }
  }

  lifecycle {
    ignore_changes = [template[0].template[0].containers[0].image]
  }

  depends_on = [google_project_service.required]
}

resource "google_cloud_run_v2_job" "resource_class" {
  for_each            = { for name, shape in local.resource_catalog.classes : name => shape if name != "medium" }
  name                = "research-job-${each.key}"
  location            = var.region
  labels              = merge(local.common_labels, { resource_class = each.key, resource_policy = local.resource_catalog.revision, cost_project = "jarvis", cost_owner = "research" })
  deletion_protection = var.workload_deletion_protection

  template {
    task_count  = 1
    parallelism = 1
    template {
      service_account = google_service_account.roles["job"].email
      max_retries     = 0 # Airflow owns retries; two retry layers is one too many.
      timeout         = "${each.value.timeout_seconds + 30}s"

      containers {
        # Updated by `ctl deploy`. Ignored below so Terraform does not fight it.
        image = var.application_image

        resources {
          limits = {
            cpu    = tostring(each.value.cpu)
            memory = "${each.value.memory_gib}Gi"
          }
        }

        env {
          name  = "RP_RESOURCE_CLASS"
          value = each.key
        }
        env {
          name  = "RP_ENV"
          value = var.env
        }
        env {
          name  = "RP_PROJECT_ID"
          value = var.project_id
        }
        env {
          name  = "RP_REGION"
          value = var.region
        }
        env {
          name  = "RP_STORAGE_URI"
          value = "gs://${google_storage_bucket.data.name}"
        }
        env {
          name  = "RP_SCRATCH_URI"
          value = "gs://${google_storage_bucket.scratch.name}"
        }
        env {
          name  = "RP_CLOUD"
          value = "gcp"
        }
        env {
          name  = "RP_VENDOR_CREDENTIAL_SECRET_ID"
          value = google_secret_manager_secret.vendor_credentials.secret_id
        }
      }
    }
  }

  lifecycle {
    ignore_changes = [template[0].template[0].containers[0].image]
  }

  depends_on = [google_project_service.required]
}
