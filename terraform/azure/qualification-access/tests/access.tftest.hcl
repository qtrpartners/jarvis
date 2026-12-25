mock_provider "azurerm" {
  mock_data "azurerm_resource_group" {
    defaults = {
      id       = "/subscriptions/00000000-0000-0000-0000-000000000001/resourceGroups/jarvis-stage-test-control"
      location = "eastus"
      tags     = { environment = "stage" }
    }
  }
}
variables {
  subscription_id         = "00000000-0000-0000-0000-000000000001"
  control_resource_group  = "jarvis-stage-test-control"
  control_vnet_name       = "control"
  runner_subnet_id        = "/subscriptions/00000000-0000-0000-0000-000000000001/resourceGroups/jarvis-stage-test-control/providers/Microsoft.Network/virtualNetworks/control/subnets/qualification-runner"
  controller_identity_id  = "/subscriptions/00000000-0000-0000-0000-000000000001/resourceGroups/jarvis-stage-test-control/providers/Microsoft.ManagedIdentity/userAssignedIdentities/controller"
  publisher_identity_id   = "/subscriptions/00000000-0000-0000-0000-000000000001/resourceGroups/jarvis-stage-test-control/providers/Microsoft.ManagedIdentity/userAssignedIdentities/publisher"
  operator_ssh_public_key = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIDG/3NMBpWWN5SBAbyZICmbwVzc+k5esM1j2lmpw27YM synthetic-test"
  image_urn               = "Canonical:ubuntu-24_04-lts:server:24.04.202612220"
  suffix                  = "test1234"
  expires_at              = timeadd(timestamp(), "1h")
}
run "private_separate_runner_identities" {
  command = plan
  assert {
    condition     = length(azurerm_linux_virtual_machine.runner) == 2 && alltrue([for vm in azurerm_linux_virtual_machine.runner : vm.size == "Standard_D2as_v4" && vm.disable_password_authentication && vm.secure_boot_enabled && vm.vtpm_enabled && length(vm.identity[0].identity_ids) == 1])
    error_message = "Use two bounded private runners, each with only its own identity."
  }
  assert {
    condition     = alltrue([for nic in azurerm_network_interface.runner : nic.ip_configuration[0].public_ip_address_id == null]) && azurerm_network_security_rule.ssh.source_address_prefix == "10.85.1.0/26" && azurerm_network_security_rule.ssh.destination_port_range == "22"
    error_message = "VMs have no public IP and accept SSH only through Bastion."
  }
}
run "reject_shared_controller_publisher_identity" {
  command = plan
  variables { publisher_identity_id = "/subscriptions/00000000-0000-0000-0000-000000000001/resourceGroups/jarvis-stage-test-control/providers/Microsoft.ManagedIdentity/userAssignedIdentities/controller" }
  expect_failures = [terraform_data.scope]
}
run "reject_unbounded_access_lifetime" {
  command = plan
  variables { expires_at = timeadd(timestamp(), "13h") }
  expect_failures = [terraform_data.scope]
}
