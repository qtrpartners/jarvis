mock_provider "azurerm" {}
variables {
  enable_jobs             = true
  environment             = "stage"
  location                = "eastus"
  suffix                  = "test1234"
  network_cidr            = "10.84.0.0/16"
  controller_principal_id = "00000000-0000-0000-0000-000000000001"
  administrator_object_id = "00000000-0000-0000-0000-000000000002"
  administrator_name      = "jarvis-owners"
  tenant_id               = "00000000-0000-0000-0000-000000000003"
  peer_vnet_id            = "/subscriptions/00000000-0000-0000-0000-000000000004/resourceGroups/control/providers/Microsoft.Network/virtualNetworks/control"
  peer_vnet_name          = "control"
  peer_resource_group     = "control"
  application_image       = "jarvisstagetest1234acr.azurecr.io/runtime@sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
}
run "private_manual_jobs" {
  command = plan
  assert {
    condition     = !azurerm_container_registry.images.public_network_access_enabled && !azurerm_container_registry.images.admin_enabled && azurerm_container_registry.images.sku == "Premium"
    error_message = "Registry must be private and identity-only."
  }
  assert {
    condition     = !azurerm_storage_account.artifacts.public_network_access_enabled && !azurerm_storage_account.artifacts.shared_access_key_enabled && !azurerm_storage_account.artifacts.allow_nested_items_to_be_public && alltrue([for rule in azurerm_storage_account.artifacts.network_rules : rule.bypass == toset(["None"])])
    error_message = "Artifact storage must reject public access and shared keys."
  }
  assert {
    condition     = !azurerm_postgresql_flexible_server.admission.public_network_access_enabled && azurerm_postgresql_flexible_server.admission.authentication[0].active_directory_auth_enabled && !azurerm_postgresql_flexible_server.admission.authentication[0].password_auth_enabled
    error_message = "Admission requires private Entra-only PostgreSQL."
  }
  assert {
    condition     = length(azurerm_container_app_job.worker) == 4 && alltrue([for job in azurerm_container_app_job.worker : job.replica_retry_limit == 0 && job.manual_trigger_config[0].parallelism == 1 && job.manual_trigger_config[0].replica_completion_count == 1 && job.workload_profile_name == "dedicated-d16"])
    error_message = "Manual jobs must preserve one-replica classes and no provider retry."
  }
  assert {
    condition     = azurerm_container_app_job.worker["large-memory"].template[0].container[0].cpu == 8 && azurerm_container_app_job.worker["large-memory"].template[0].container[0].memory == "32Gi" && azurerm_container_app_job.worker["large-memory"].replica_timeout_in_seconds == 7230
    error_message = "Never squeeze the large class into a smaller runtime."
  }
  assert {
    condition     = length([for profile in azurerm_container_app_environment.runtime.workload_profile : profile if profile.workload_profile_type == "D16" && profile.minimum_count == 0 && profile.maximum_count == 2]) == 1
    error_message = "The large job requires headroom above 8 CPU/32 GiB for reserved platform resources."
  }
  assert {
    condition     = azurerm_container_app_environment.runtime.internal_load_balancer_enabled && length(azurerm_private_endpoint.endpoint) == 4 && length(azurerm_role_assignment.dispatcher) == 4 && !contains(azurerm_role_definition.dispatcher.permissions[0].actions, "*") && azurerm_network_security_rule.deny["Outbound"].access == "Deny"
    error_message = "Private connectivity, explicit dispatcher scope and denied default egress are required."
  }
}
run "production_recovery" {
  command = plan
  variables {
    environment       = "prod"
    application_image = "jarvisprodtest1234acr.azurecr.io/runtime@sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
  }
  assert {
    condition     = azurerm_postgresql_flexible_server.admission.backup_retention_days == 14 && azurerm_postgresql_flexible_server.admission.geo_redundant_backup_enabled && azurerm_postgresql_flexible_server.admission.high_availability[0].mode == "ZoneRedundant"
    error_message = "Production admission needs backup and zone recovery."
  }
}
run "qualification_budget" {
  command = plan
  variables {
    maximum_profile_nodes = 1
    log_daily_quota_gb    = 0.1
  }
  assert {
    condition     = length([for profile in azurerm_container_app_environment.runtime.workload_profile : profile if profile.workload_profile_type == "D16" && profile.minimum_count == 0 && profile.maximum_count == 1]) == 1 && azurerm_log_analytics_workspace.runtime.daily_quota_gb == 0.1
    error_message = "Qualification uses one scale-to-zero node and a 0.1 GiB/day log ceiling."
  }
}
run "reject_mutable_image" {
  command = plan
  variables { application_image = "jarvis.azurecr.io/runtime:latest" }
  expect_failures = [var.application_image]
}
run "reject_secret_environment" {
  command = plan
  variables { runtime_environment = { AZURE_CLIENT_SECRET = "must-not-be-accepted" } }
  expect_failures = [var.runtime_environment]
}

run "foundation_does_not_start_jobs" {
  command = plan
  variables { enable_jobs = false }
  assert {
    condition     = length(azurerm_container_app_job.worker) == 0 && length(azurerm_role_assignment.dispatcher) == 0
    error_message = "Foundation provisioning must not silently enable execution authority."
  }
  assert {
    condition     = length(azurerm_container_app_environment.runtime.workload_profile) == 1 && alltrue([for profile in azurerm_container_app_environment.runtime.workload_profile : profile.workload_profile_type == "Consumption"])
    error_message = "Create only the empty v2 environment before dedicated-core quota is granted."
  }
}
run "research_has_separate_classes_and_probe_has_only_scratch" {
  command = plan
  variables {
    research_image = "jarvisstagetest1234acr.azurecr.io/alpha@sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
  }
  assert {
    condition     = length(azurerm_container_app_job.worker) == 7 && azurerm_container_app_job.worker["research-large-memory"].template[0].container[0].cpu == 8 && !contains(keys(azurerm_role_assignment.artifacts), "probe")
    error_message = "Research needs its own class definitions; the release probe cannot write artifacts."
  }
}
run "class_profiles_do_not_leak_into_probe" {
  command = plan
  variables {
    runtime_environment          = { RP_COST_OWNER = "shared-owner" }
    runtime_environment_by_class = { small = { RP_COST_OWNER = "small-owner" } }
  }
  assert {
    condition     = { for value in azurerm_container_app_job.worker["small"].template[0].container[0].env : value.name => value.value }["RP_COST_OWNER"] == "small-owner" && { for value in azurerm_container_app_job.worker["medium"].template[0].container[0].env : value.name => value.value }["RP_COST_OWNER"] == "shared-owner" && !contains([for value in azurerm_container_app_job.worker["probe"].template[0].container[0].env : value.name], "RP_RESOURCE_CONFIG") && !contains([for value in azurerm_container_app_job.worker["probe"].template[0].container[0].env : value.name], "RP_COST_OWNER")
    error_message = "Per-class profiles must remain static and the synthetic probe must have no admission or reader profile."
  }
}
run "approved_controller_read_is_limited_to_two_containers" {
  command = plan
  assert {
    condition     = toset(keys(azurerm_role_assignment.controller_artifact_read)) == toset(["artifacts", "research"]) && alltrue([for grant in azurerm_role_assignment.controller_artifact_read : grant.role_definition_name == "Storage Blob Data Reader" && grant.principal_id == var.controller_principal_id])
    error_message = "Approved controller reads must not add principals, writes, scratch or backup access."
  }
}
