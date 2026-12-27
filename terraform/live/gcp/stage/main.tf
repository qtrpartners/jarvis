terraform {
  required_version = ">= 1.13.0, < 2.0.0"

  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 8.2"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.0"
    }
  }

  backend "gcs" {
    prefix = "environments/stage"
  }
}

provider "google" {
  impersonate_service_account = var.deployer_service_account
  project                     = var.project_id
  region                      = var.region
  zone                        = var.zone
  billing_project             = var.project_id
  user_project_override       = true
  default_labels              = local.guardrail_labels
}

# Billing credentials remain separate from the project deployer. Do not set
# GOOGLE_IMPERSONATE_SERVICE_ACCOUNT globally; use deployer_service_account.
provider "google" {
  alias                 = "billing"
  project               = var.project_id
  billing_project       = var.project_id
  user_project_override = true
}

locals {
  environment  = "stage"
  state_prefix = "environments/stage"
  guardrail_labels = {
    application = "jarvis"
    cost_center = "research"
    environment = local.environment
    managed_by  = "terraform"
    owner       = "platform"
  }
}

check "zone_region_boundary" {
  assert {
    condition     = startswith(var.zone, "${var.region}-")
    error_message = "The staging zone must belong to the configured region."
  }
}

module "network" {
  source = "../../../gcp/network"

  env                           = local.environment
  project_id                    = var.project_id
  region                        = var.region
  subnet_cidr                   = "10.20.0.0/20"
  private_service_address       = "10.20.240.0"
  private_service_prefix_length = 20
  labels                        = local.guardrail_labels
}

module "platform" {
  providers = {
    google         = google
    google.billing = google.billing
  }

  application_image                = var.application_image
  resource_admission               = var.resource_admission
  notebook_private_platform_access = var.notebook_private_platform_access
  artifact_promotion_readers       = var.artifact_promotion_readers
  budget_credit_types_treatment    = "EXCLUDE_ALL_CREDITS"
  source                           = "../../../gcp"

  env                               = local.environment
  project_id                        = var.project_id
  region                            = var.region
  zone                              = var.zone
  bucket_name                       = var.bucket_name
  airflow_log_bucket_name           = var.airflow_log_bucket_name
  scratch_bucket_name               = var.scratch_bucket_name
  backup_bucket_name                = var.backup_bucket_name
  billing_account_id                = var.billing_account_id
  alert_email                       = var.alert_email
  monthly_budget_usd                = var.monthly_budget_usd
  labels                            = local.guardrail_labels
  deployer_principals               = var.deployer_principals
  operator_principals               = var.operator_principals
  github_repository                 = var.github_repository
  github_repository_id              = var.github_repository_id
  github_repository_owner_id        = var.github_repository_owner_id
  shared_storage_buckets            = var.shared_storage_buckets
  shared_bigquery_datasets          = var.shared_bigquery_datasets
  github_environment                = "staging"
  github_ref                        = "refs/heads/main"
  platform_alerts_enabled           = var.platform_alerts_enabled
  critical_notification_channels    = var.critical_notification_channels
  enable_alert_route_drill          = var.enable_alert_route_drill
  storage_growth_warning_bytes      = var.storage_growth_warning_bytes
  research_artifact_name            = var.research_artifact_name
  research_application_image        = var.research_application_image
  research_runtime_environment      = var.research_runtime_environment
  notebook_egress                   = var.notebook_egress
  network_self_link                 = module.network.network_self_link
  subnetwork_self_link              = module.network.subnetwork_self_link
  db_tier                           = var.db_tier
  db_availability_type              = "ZONAL"
  db_deletion_protection            = true
  db_backup_start_time              = "06:00"
  db_backup_retained_count          = 8
  db_transaction_log_retention_days = 7
  db_maintenance_day                = 2
  db_maintenance_hour               = 7
  db_maintenance_update_track       = "stable"
  workload_deletion_protection      = true
  marimo_token_secret_name          = var.marimo_token_secret_name
  host_images                       = var.host_images
  host_replacement_role             = var.host_replacement_role
  control_machine_type              = var.control_machine_type
  feed_machine_type                 = var.feed_machine_type
  notebook_machine_type             = var.notebook_machine_type
  raw_coldline_after_days           = 90
  log_delete_after_days             = 90

}

resource "google_dns_record_set" "instances" {
  for_each = module.platform.private_ips

  project      = var.project_id
  managed_zone = module.network.private_dns_zone_name
  name         = "${each.key}.${module.network.private_dns_name}"
  type         = "A"
  ttl          = 300
  rrdatas      = [each.value]
}
