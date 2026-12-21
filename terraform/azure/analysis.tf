resource "azurerm_network_security_group" "analysis" {
  name                = "${local.name_prefix}-analysis"
  resource_group_name = azurerm_resource_group.main.name
  location            = azurerm_resource_group.main.location
  tags                = local.common_tags
  dynamic "security_rule" {
    for_each = { for index, rule in var.notebook_egress : tostring(index) => rule }
    content {
      name                       = "approved-egress-${security_rule.key}"
      priority                   = 100 + tonumber(security_rule.key)
      direction                  = "Outbound"
      access                     = "Allow"
      protocol                   = security_rule.value.protocol == "tcp" ? "Tcp" : "Udp"
      source_port_range          = "*"
      destination_port_range     = tostring(security_rule.value.port)
      source_address_prefix      = "*"
      destination_address_prefix = security_rule.value.cidr
    }
  }
  security_rule {
    name                       = "deny-other-egress"
    priority                   = 200
    direction                  = "Outbound"
    access                     = "Deny"
    protocol                   = "*"
    source_port_range          = "*"
    destination_port_range     = "*"
    source_address_prefix      = "*"
    destination_address_prefix = "*"
  }
}
resource "azurerm_network_interface_security_group_association" "analysis" {
  network_interface_id      = azurerm_network_interface.vms["notebook"].id
  network_security_group_id = azurerm_network_security_group.analysis.id
}
