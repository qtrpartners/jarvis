mock_provider "azurerm" {}
mock_provider "azuread" {
  mock_data "azuread_client_config" {
    defaults = { object_id = "00000000-0000-0000-0000-000000000003" }
  }
}
variables {
  subscription_id    = "00000000-0000-0000-0000-000000000001"
  tenant_id          = "00000000-0000-0000-0000-000000000002"
  operator_object_id = "00000000-0000-0000-0000-000000000003"
  suffix             = "test1234"
}
run "isolated_stage_bootstrap" {
  command = plan
  assert {
    condition     = azuread_group.database_owner.owners == toset([var.operator_object_id]) && azuread_group.database_owner.members == toset([var.operator_object_id])
    error_message = "The existing operator is the only initial database owner/member."
  }
  assert {
    condition     = length(module.jobs.job_inventory.jobs) == 0 && length(azurerm_virtual_network.control.address_space) == 1 && contains(azurerm_virtual_network.control.address_space, "10.85.0.0/16")
    error_message = "Bootstrap must not admit executions or reuse the workload network."
  }
}
run "reject_additional_operator" {
  command = plan
  variables { operator_object_id = "00000000-0000-0000-0000-000000000004" }
  expect_failures = [azuread_group.database_owner]
}
