# One-time stage bootstrap for a subscription without a controller VNet/identities.
# The initial local state must be protected and migrated before enabling jobs.
terraform {
  required_version = ">= 1.13, < 2.0"
  required_providers {
    azurerm = { source = "hashicorp/azurerm", version = "~> 4.64.0" }
    azuread = { source = "hashicorp/azuread", version = "= 3.10.0" }
  }
}
provider "azurerm" {
  features {}
  subscription_id                 = var.subscription_id
  storage_use_azuread             = true
  resource_provider_registrations = "none"
}
provider "azuread" { tenant_id = var.tenant_id }
data "azuread_client_config" "operator" {}

locals {
  name = "jarvis-stage-${var.suffix}"
  tags = { environment = "stage", component = "qualification-control", managed_by = "terraform" }
}
resource "azurerm_resource_group" "control" {
  name     = "${local.name}-control"
  location = var.location
  tags     = local.tags
}
resource "azurerm_virtual_network" "control" {
  name                = "${local.name}-control"
  resource_group_name = azurerm_resource_group.control.name
  location            = var.location
  address_space       = ["10.85.0.0/16"]
  tags                = local.tags
}
resource "azurerm_subnet" "control" {
  name                 = "qualification-runner"
  resource_group_name  = azurerm_resource_group.control.name
  virtual_network_name = azurerm_virtual_network.control.name
  address_prefixes     = ["10.85.0.0/24"]
}
resource "azurerm_user_assigned_identity" "controller" {
  name                = "${local.name}-controller"
  resource_group_name = azurerm_resource_group.control.name
  location            = var.location
  tags                = local.tags
}
resource "azurerm_user_assigned_identity" "publisher" {
  name                = "${local.name}-publisher"
  resource_group_name = azurerm_resource_group.control.name
  location            = var.location
  tags                = local.tags
}
resource "azuread_group" "database_owner" {
  display_name            = "${local.name}-database-owners"
  security_enabled        = true
  owners                  = [var.operator_object_id]
  members                 = [var.operator_object_id]
  prevent_duplicate_names = true
  lifecycle {
    precondition {
      condition     = var.operator_object_id == data.azuread_client_config.operator.object_id
      error_message = "Only the authenticated existing operator may own the initial database group."
    }
  }
}
module "jobs" {
  source                  = "../../../azure/jobs-platform"
  environment             = "stage"
  location                = var.location
  suffix                  = var.suffix
  network_cidr            = "10.84.0.0/16"
  enable_jobs             = false
  maximum_profile_nodes   = 1
  log_daily_quota_gb      = 0.1
  tenant_id               = var.tenant_id
  controller_principal_id = azurerm_user_assigned_identity.controller.principal_id
  publisher_principal_id  = azurerm_user_assigned_identity.publisher.principal_id
  publisher_enabled       = true
  administrator_object_id = azuread_group.database_owner.object_id
  administrator_name      = azuread_group.database_owner.display_name
  peer_vnet_id            = azurerm_virtual_network.control.id
  peer_vnet_name          = azurerm_virtual_network.control.name
  peer_resource_group     = azurerm_resource_group.control.name
  # Foundation creates no job. The zero digest is deliberately unused; the
  # existing stage root requires the reviewed published digest before enablement.
  application_image = "jarvisstage${var.suffix}acr.azurecr.io/runtime@sha256:0000000000000000000000000000000000000000000000000000000000000000"
}
output "controller_identity_id" { value = azurerm_user_assigned_identity.controller.id }
output "publisher_identity_id" { value = azurerm_user_assigned_identity.publisher.id }
output "database_owner_group_id" { value = azuread_group.database_owner.object_id }
output "control_vnet_id" { value = azurerm_virtual_network.control.id }
output "admission_contract" { value = module.jobs.admission_contract }
