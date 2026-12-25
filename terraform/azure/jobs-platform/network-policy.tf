# Workload-profile platform dependencies follow Microsoft's documented NSG
# contract. Application database access is explicit; Internet is denied.
locals {
  platform_egress = {
    artifact     = "MicrosoftContainerRegistry"
    artifact-cdn = "AzureFrontDoor.FirstParty"
    identity     = "AzureActiveDirectory"
    monitoring   = "AzureMonitor"
  }
}
resource "azurerm_network_security_group" "runtime" {
  name                = "${local.name}-runtime"
  resource_group_name = azurerm_resource_group.jobs.name
  location            = var.location
  tags                = local.tags
}
resource "azurerm_subnet_network_security_group_association" "runtime" {
  subnet_id                 = azurerm_subnet.runtime.id
  network_security_group_id = azurerm_network_security_group.runtime.id
}
resource "azurerm_network_security_rule" "platform" {
  for_each                    = local.platform_egress
  name                        = each.key
  resource_group_name         = azurerm_resource_group.jobs.name
  network_security_group_name = azurerm_network_security_group.runtime.name
  priority                    = 100 + index(sort(keys(local.platform_egress)), each.key)
  direction                   = "Outbound"
  access                      = "Allow"
  protocol                    = "Tcp"
  source_port_range           = "*"
  destination_port_range      = "443"
  source_address_prefix       = azurerm_subnet.runtime.address_prefixes[0]
  destination_address_prefix  = each.value
}
resource "azurerm_network_security_rule" "internal" {
  for_each                    = toset(["Inbound", "Outbound"])
  name                        = "runtime-${lower(each.key)}"
  resource_group_name         = azurerm_resource_group.jobs.name
  network_security_group_name = azurerm_network_security_group.runtime.name
  priority                    = 120
  direction                   = each.key
  access                      = "Allow"
  protocol                    = "*"
  source_port_range           = "*"
  destination_port_range      = "*"
  source_address_prefix       = azurerm_subnet.runtime.address_prefixes[0]
  destination_address_prefix  = azurerm_subnet.runtime.address_prefixes[0]
}
resource "azurerm_network_security_rule" "private_dependencies" {
  for_each = {
    endpoints = { cidr = azurerm_subnet.endpoints.address_prefixes[0], port = "443" }
    admission = { cidr = azurerm_subnet.database.address_prefixes[0], port = "5432" }
    # AzurePlatformDNS is valid only for Deny rules. The Azure DNS virtual IP
    # declares this allow without using a deny-only service tag.
    dns = { cidr = "168.63.129.16", port = "53" }
  }
  name                        = each.key
  resource_group_name         = azurerm_resource_group.jobs.name
  network_security_group_name = azurerm_network_security_group.runtime.name
  priority                    = 130 + index(["admission", "dns", "endpoints"], each.key)
  direction                   = "Outbound"
  access                      = "Allow"
  protocol                    = each.key == "dns" ? "*" : "Tcp"
  source_port_range           = "*"
  destination_port_range      = each.value.port
  source_address_prefix       = azurerm_subnet.runtime.address_prefixes[0]
  destination_address_prefix  = each.value.cidr
}
resource "azurerm_network_security_rule" "data" {
  for_each                    = { for index, rule in var.approved_data_endpoints : tostring(index) => rule }
  name                        = "approved-data-${each.key}"
  resource_group_name         = azurerm_resource_group.jobs.name
  network_security_group_name = azurerm_network_security_group.runtime.name
  priority                    = 200 + tonumber(each.key)
  direction                   = "Outbound"
  access                      = "Allow"
  protocol                    = "Tcp"
  source_port_range           = "*"
  destination_port_range      = tostring(each.value.port)
  source_address_prefix       = azurerm_subnet.runtime.address_prefixes[0]
  destination_address_prefix  = each.value.cidr
}
resource "azurerm_network_security_rule" "load_balancer" {
  name                        = "platform-probes"
  resource_group_name         = azurerm_resource_group.jobs.name
  network_security_group_name = azurerm_network_security_group.runtime.name
  priority                    = 140
  direction                   = "Inbound"
  access                      = "Allow"
  protocol                    = "Tcp"
  source_port_range           = "*"
  destination_port_range      = "30000-32767"
  source_address_prefix       = "AzureLoadBalancer"
  destination_address_prefix  = azurerm_subnet.runtime.address_prefixes[0]
}
resource "azurerm_network_security_rule" "deny" {
  for_each                    = toset(["Inbound", "Outbound"])
  name                        = "deny-${lower(each.key)}"
  resource_group_name         = azurerm_resource_group.jobs.name
  network_security_group_name = azurerm_network_security_group.runtime.name
  priority                    = 4096
  direction                   = each.key
  access                      = "Deny"
  protocol                    = "*"
  source_port_range           = "*"
  destination_port_range      = "*"
  source_address_prefix       = "*"
  destination_address_prefix  = "*"
}
