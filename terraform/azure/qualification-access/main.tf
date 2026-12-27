terraform {
  required_version = ">= 1.13, < 2.0"
  required_providers { azurerm = { source = "hashicorp/azurerm", version = "~> 4.64.0" } }
  backend "local" { path = "../../../.runtime/azure-qualification-access/terraform.tfstate" }
}
provider "azurerm" {
  features {}
  subscription_id                 = var.subscription_id
  resource_provider_registrations = "none"
}
locals {
  name = "jarvis-qual-${var.suffix}"
  identities = {
    controller = var.controller_identity_id
    publisher  = var.publisher_identity_id
  }
  image = split(":", var.image_urn)
  tags  = { environment = "stage", component = "temporary-qualification", expires_at = var.expires_at }
}
data "azurerm_resource_group" "control" { name = var.control_resource_group }
resource "terraform_data" "scope" {
  input = var.expires_at
  lifecycle {
    precondition {
      condition     = try(data.azurerm_resource_group.control.tags["environment"] == "stage", false)
      error_message = "Temporary qualification access requires the existing stage resource group."
    }
    precondition {
      condition = var.controller_identity_id != var.publisher_identity_id && alltrue([
        for identity in values(local.identities) : startswith(lower(identity), "${lower(data.azurerm_resource_group.control.id)}/providers/microsoft.managedidentity/userassignedidentities/")
      ]) && startswith(lower(var.runner_subnet_id), "${lower(data.azurerm_resource_group.control.id)}/providers/microsoft.network/virtualnetworks/${lower(var.control_vnet_name)}/subnets/")
      error_message = "Runner identities and subnet must belong to the existing stage control scope."
    }
    precondition {
      condition     = timecmp(var.expires_at, plantimestamp()) > 0 && timecmp(var.expires_at, timeadd(plantimestamp(), "12h")) <= 0
      error_message = "Temporary access must retire within twelve hours of the reviewed plan."
    }
  }
}

resource "azurerm_subnet" "bastion" {
  name                 = "AzureBastionSubnet"
  resource_group_name  = var.control_resource_group
  virtual_network_name = var.control_vnet_name
  address_prefixes     = ["10.85.1.0/26"]
}
resource "azurerm_public_ip" "bastion" {
  name                = "${local.name}-bastion"
  location            = data.azurerm_resource_group.control.location
  resource_group_name = var.control_resource_group
  allocation_method   = "Static"
  sku                 = "Standard"
  tags                = local.tags
}
resource "azurerm_bastion_host" "operator" {
  name                   = "${local.name}-bastion"
  location               = data.azurerm_resource_group.control.location
  resource_group_name    = var.control_resource_group
  sku                    = "Standard"
  tunneling_enabled      = true
  shareable_link_enabled = false
  ip_configuration {
    name                 = "private-runner-access"
    subnet_id            = azurerm_subnet.bastion.id
    public_ip_address_id = azurerm_public_ip.bastion.id
  }
  tags       = local.tags
  depends_on = [terraform_data.scope]
}
resource "azurerm_public_ip" "egress" {
  name                = "${local.name}-egress"
  location            = data.azurerm_resource_group.control.location
  resource_group_name = var.control_resource_group
  allocation_method   = "Static"
  sku                 = "Standard"
  tags                = local.tags
}
resource "azurerm_nat_gateway" "runner" {
  name                    = "${local.name}-egress"
  location                = data.azurerm_resource_group.control.location
  resource_group_name     = var.control_resource_group
  sku_name                = "Standard"
  idle_timeout_in_minutes = 4
  tags                    = local.tags
}
resource "azurerm_nat_gateway_public_ip_association" "runner" {
  nat_gateway_id       = azurerm_nat_gateway.runner.id
  public_ip_address_id = azurerm_public_ip.egress.id
}
resource "azurerm_subnet_nat_gateway_association" "runner" {
  subnet_id      = var.runner_subnet_id
  nat_gateway_id = azurerm_nat_gateway.runner.id
}
resource "azurerm_network_security_group" "runner" {
  name                = "${local.name}-runner"
  location            = data.azurerm_resource_group.control.location
  resource_group_name = var.control_resource_group
  tags                = local.tags
}
resource "azurerm_network_security_rule" "ssh" {
  name                        = "bastion-ssh-only"
  priority                    = 100
  direction                   = "Inbound"
  access                      = "Allow"
  protocol                    = "Tcp"
  source_port_range           = "*"
  destination_port_range      = "22"
  source_address_prefix       = "10.85.1.0/26"
  destination_address_prefix  = "10.85.0.0/24"
  resource_group_name         = var.control_resource_group
  network_security_group_name = azurerm_network_security_group.runner.name
}
resource "azurerm_network_security_rule" "deny_inbound" {
  name                        = "deny-other-ingress"
  priority                    = 4096
  direction                   = "Inbound"
  access                      = "Deny"
  protocol                    = "*"
  source_port_range           = "*"
  destination_port_range      = "*"
  source_address_prefix       = "*"
  destination_address_prefix  = "*"
  resource_group_name         = var.control_resource_group
  network_security_group_name = azurerm_network_security_group.runner.name
}
resource "azurerm_subnet_network_security_group_association" "runner" {
  subnet_id                 = var.runner_subnet_id
  network_security_group_id = azurerm_network_security_group.runner.id
}
resource "azurerm_network_interface" "runner" {
  for_each            = local.identities
  name                = "${local.name}-${each.key}"
  location            = data.azurerm_resource_group.control.location
  resource_group_name = var.control_resource_group
  ip_configuration {
    name                          = "private"
    subnet_id                     = var.runner_subnet_id
    private_ip_address_allocation = "Dynamic"
  }
  tags = local.tags
}
resource "azurerm_linux_virtual_machine" "runner" {
  for_each                        = local.identities
  name                            = "${local.name}-${each.key}"
  location                        = data.azurerm_resource_group.control.location
  resource_group_name             = var.control_resource_group
  size                            = "Standard_D2as_v4"
  admin_username                  = "jarvisops"
  disable_password_authentication = true
  network_interface_ids           = [azurerm_network_interface.runner[each.key].id]
  secure_boot_enabled             = true
  vtpm_enabled                    = true
  encryption_at_host_enabled      = true
  admin_ssh_key {
    username   = "jarvisops"
    public_key = var.operator_ssh_public_key
  }
  os_disk {
    caching              = "ReadWrite"
    storage_account_type = "StandardSSD_LRS"
    disk_size_gb         = 64
  }
  source_image_reference {
    publisher = local.image[0]
    offer     = local.image[1]
    sku       = local.image[2]
    version   = local.image[3]
  }
  identity {
    type         = "UserAssigned"
    identity_ids = [each.value]
  }
  tags       = local.tags
  depends_on = [azurerm_subnet_nat_gateway_association.runner, terraform_data.scope]
}
output "bastion_name" { value = azurerm_bastion_host.operator.name }
output "runner_ids" { value = { for role, vm in azurerm_linux_virtual_machine.runner : role => vm.id } }
