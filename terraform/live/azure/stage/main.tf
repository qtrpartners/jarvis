terraform {
  required_version = ">= 1.13, < 2.0"
  required_providers { azurerm = { source = "hashicorp/azurerm", version = "~> 4.64.0" } }
  backend "azurerm" { use_azuread_auth = true }
}
provider "azurerm" {
  features {}
  subscription_id     = var.subscription_id
  storage_use_azuread = true
}
module "jobs" {
  source                        = "../../../azure/jobs-platform"
  environment                   = "stage"
  location                      = var.location
  suffix                        = var.suffix
  network_cidr                  = var.network_cidr
  enable_jobs                   = var.enable_jobs
  controller_principal_id       = var.controller_principal_id
  administrator_object_id       = var.administrator_object_id
  administrator_name            = var.administrator_name
  tenant_id                     = var.tenant_id
  application_image             = var.application_image
  runtime_environment           = var.runtime_environment
  research_image                = var.research_image
  research_environment          = var.research_environment
  peer_vnet_id                  = var.peer_vnet_id
  peer_vnet_name                = var.peer_vnet_name
  peer_resource_group           = var.peer_resource_group
  approved_data_endpoints       = var.approved_data_endpoints
  publisher_principal_id        = var.publisher_principal_id
  runtime_environment_by_class  = var.runtime_environment_by_class
  research_environment_by_class = var.research_environment_by_class
}
output "job_inventory" { value = module.jobs.job_inventory }
output "admission_contract" { value = module.jobs.admission_contract }
