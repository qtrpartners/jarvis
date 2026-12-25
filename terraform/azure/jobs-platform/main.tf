locals {
  name    = "jarvis-${var.environment}-${var.suffix}"
  compact = "jarvis${var.environment}${var.suffix}"
  tags    = { environment = var.environment, component = "private-jobs", managed_by = "terraform" }
  classes = {
    small        = { cpu = 1, memory = "2Gi", timeout = 1830 }
    medium       = { cpu = 2, memory = "8Gi", timeout = 3630 }
    large-memory = { cpu = 8, memory = "32Gi", timeout = 7230 }
  }
  jobs = merge(local.classes, { probe = local.classes.small }, var.research_image == null ? {} : { for name, shape in local.classes : "research-${name}" => shape })
  zones = {
    registry = "privatelink.azurecr.io"
    blob     = "privatelink.blob.core.windows.net"
    dfs      = "privatelink.dfs.core.windows.net"
    vault    = "privatelink.vaultcore.azure.net"
  }
}
resource "azurerm_resource_group" "jobs" {
  name     = local.name
  location = var.location
  tags     = local.tags
}
resource "azurerm_virtual_network" "jobs" {
  name                = local.name
  location            = var.location
  resource_group_name = azurerm_resource_group.jobs.name
  address_space       = [var.network_cidr]
  tags                = local.tags
}
resource "azurerm_subnet" "runtime" {
  name                 = "container-apps"
  resource_group_name  = azurerm_resource_group.jobs.name
  virtual_network_name = azurerm_virtual_network.jobs.name
  address_prefixes     = [cidrsubnet(var.network_cidr, 7, 0)]
  delegation {
    name = "container-apps"
    service_delegation {
      name    = "Microsoft.App/environments"
      actions = ["Microsoft.Network/virtualNetworks/subnets/join/action"]
    }
  }
}
resource "azurerm_subnet" "database" {
  name                 = "admission"
  resource_group_name  = azurerm_resource_group.jobs.name
  virtual_network_name = azurerm_virtual_network.jobs.name
  address_prefixes     = [cidrsubnet(var.network_cidr, 8, 2)]
  delegation {
    name = "postgresql"
    service_delegation {
      name    = "Microsoft.DBforPostgreSQL/flexibleServers"
      actions = ["Microsoft.Network/virtualNetworks/subnets/join/action"]
    }
  }
}
resource "azurerm_subnet" "endpoints" {
  name                 = "private-endpoints"
  resource_group_name  = azurerm_resource_group.jobs.name
  virtual_network_name = azurerm_virtual_network.jobs.name
  address_prefixes     = [cidrsubnet(var.network_cidr, 8, 3)]
}
resource "azurerm_virtual_network_peering" "outbound" {
  name                      = "controller"
  resource_group_name       = azurerm_resource_group.jobs.name
  virtual_network_name      = azurerm_virtual_network.jobs.name
  remote_virtual_network_id = var.peer_vnet_id
}
resource "azurerm_virtual_network_peering" "inbound" {
  name                      = local.name
  resource_group_name       = var.peer_resource_group
  virtual_network_name      = var.peer_vnet_name
  remote_virtual_network_id = azurerm_virtual_network.jobs.id
}
resource "azurerm_private_dns_zone" "endpoint" {
  for_each            = local.zones
  name                = each.value
  resource_group_name = azurerm_resource_group.jobs.name
}
resource "azurerm_private_dns_zone_virtual_network_link" "jobs" {
  for_each              = local.zones
  name                  = "jobs"
  resource_group_name   = azurerm_resource_group.jobs.name
  private_dns_zone_name = azurerm_private_dns_zone.endpoint[each.key].name
  virtual_network_id    = azurerm_virtual_network.jobs.id
}
resource "azurerm_private_dns_zone_virtual_network_link" "controller" {
  for_each              = local.zones
  name                  = "controller"
  resource_group_name   = azurerm_resource_group.jobs.name
  private_dns_zone_name = azurerm_private_dns_zone.endpoint[each.key].name
  virtual_network_id    = var.peer_vnet_id
}
resource "azurerm_container_registry" "images" {
  name                          = "${local.compact}acr"
  resource_group_name           = azurerm_resource_group.jobs.name
  location                      = var.location
  sku                           = "Premium"
  admin_enabled                 = false
  public_network_access_enabled = false
  network_rule_bypass_option    = "None"
  tags                          = local.tags
}
# Private endpoints are the only data-plane ingress. Trusted Microsoft-service
# bypass is intentionally disabled; no platform service needs a public exception.
# The private-endpoint and no-public-access Terraform contracts enforce this.
#trivy:ignore:AVD-AZU-0010
resource "azurerm_storage_account" "artifacts" {
  name                            = "${local.compact}data"
  resource_group_name             = azurerm_resource_group.jobs.name
  location                        = var.location
  account_tier                    = "Standard"
  account_replication_type        = var.environment == "prod" ? "ZRS" : "LRS"
  is_hns_enabled                  = true
  min_tls_version                 = "TLS1_2"
  shared_access_key_enabled       = false
  public_network_access_enabled   = false
  allow_nested_items_to_be_public = false
  network_rules {
    default_action = "Deny"
    bypass         = ["None"]
  }
  blob_properties {
    delete_retention_policy { days = 30 }
    container_delete_retention_policy { days = 30 }
  }
  lifecycle { prevent_destroy = true }
  tags = local.tags
}
resource "azurerm_storage_container" "artifacts" {
  for_each              = toset(["artifacts", "scratch", "research", "backups"])
  name                  = each.value
  storage_account_id    = azurerm_storage_account.artifacts.id
  container_access_type = "private"
}
resource "azurerm_key_vault" "runtime" {
  name                          = "${local.compact}kv"
  resource_group_name           = azurerm_resource_group.jobs.name
  location                      = var.location
  tenant_id                     = var.tenant_id
  sku_name                      = "standard"
  rbac_authorization_enabled    = true
  public_network_access_enabled = false
  purge_protection_enabled      = true
  soft_delete_retention_days    = 90
  network_acls {
    default_action = "Deny"
    bypass         = "None"
  }
  tags = local.tags
}
resource "azurerm_private_endpoint" "endpoint" {
  for_each            = local.zones
  name                = "${each.key}-private"
  resource_group_name = azurerm_resource_group.jobs.name
  location            = var.location
  subnet_id           = azurerm_subnet.endpoints.id
  private_service_connection {
    name                           = each.key
    is_manual_connection           = false
    private_connection_resource_id = each.key == "registry" ? azurerm_container_registry.images.id : each.key == "vault" ? azurerm_key_vault.runtime.id : azurerm_storage_account.artifacts.id
    subresource_names              = [each.key]
  }
  private_dns_zone_group {
    name                 = "private"
    private_dns_zone_ids = [azurerm_private_dns_zone.endpoint[each.key].id]
  }
  tags = local.tags
}
resource "azurerm_private_dns_zone" "database" {
  name                = "${local.name}.postgres.database.azure.com"
  resource_group_name = azurerm_resource_group.jobs.name
}
resource "azurerm_private_dns_zone_virtual_network_link" "database" {
  for_each              = { jobs = azurerm_virtual_network.jobs.id, controller = var.peer_vnet_id }
  name                  = each.key
  resource_group_name   = azurerm_resource_group.jobs.name
  private_dns_zone_name = azurerm_private_dns_zone.database.name
  virtual_network_id    = each.value
}
resource "azurerm_postgresql_flexible_server" "admission" {
  name                          = "${local.name}-admission"
  resource_group_name           = azurerm_resource_group.jobs.name
  location                      = var.location
  version                       = "16"
  delegated_subnet_id           = azurerm_subnet.database.id
  private_dns_zone_id           = azurerm_private_dns_zone.database.id
  public_network_access_enabled = false
  zone                          = "1"
  storage_mb                    = 32768
  sku_name                      = var.environment == "prod" ? "GP_Standard_D2s_v3" : "B_Standard_B1ms"
  backup_retention_days         = 14
  geo_redundant_backup_enabled  = var.environment == "prod"
  authentication {
    active_directory_auth_enabled = true
    password_auth_enabled         = false
    tenant_id                     = var.tenant_id
  }
  dynamic "high_availability" {
    for_each = var.environment == "prod" ? [1] : []
    content {
      mode                      = "ZoneRedundant"
      standby_availability_zone = "2"
    }
  }
  lifecycle { prevent_destroy = true }
  depends_on = [azurerm_private_dns_zone_virtual_network_link.database]
  tags       = local.tags
}
resource "azurerm_postgresql_flexible_server_active_directory_administrator" "owner" {
  server_name         = azurerm_postgresql_flexible_server.admission.name
  resource_group_name = azurerm_resource_group.jobs.name
  tenant_id           = var.tenant_id
  object_id           = var.administrator_object_id
  principal_name      = var.administrator_name
  principal_type      = "Group"
}
resource "azurerm_postgresql_flexible_server_database" "admission" {
  name      = "admission"
  server_id = azurerm_postgresql_flexible_server.admission.id
  charset   = "UTF8"
  collation = "en_US.utf8"
  lifecycle { prevent_destroy = true }
}
resource "azurerm_log_analytics_workspace" "runtime" {
  name                = local.name
  resource_group_name = azurerm_resource_group.jobs.name
  location            = var.location
  sku                 = "PerGB2018"
  retention_in_days   = 30
  daily_quota_gb      = var.log_daily_quota_gb
  tags                = local.tags
}
resource "azurerm_container_app_environment" "runtime" {
  name                           = local.name
  resource_group_name            = azurerm_resource_group.jobs.name
  location                       = var.location
  log_analytics_workspace_id     = azurerm_log_analytics_workspace.runtime.id
  infrastructure_subnet_id       = azurerm_subnet.runtime.id
  internal_load_balancer_enabled = true
  workload_profile {
    name                  = "Consumption"
    workload_profile_type = "Consumption"
  }
  # A v2 environment must exist before its dedicated-core quota can be raised.
  # Foundation admits no work; every enabled job still requires dedicated-d16.
  dynamic "workload_profile" {
    for_each = var.enable_jobs ? [true] : []
    content {
      name                  = "dedicated-d16"
      workload_profile_type = "D16"
      minimum_count         = 0
      maximum_count         = var.maximum_profile_nodes
    }
  }
  tags = local.tags
}
resource "azurerm_user_assigned_identity" "worker" {
  for_each            = local.jobs
  name                = "${local.name}-${each.key}"
  resource_group_name = azurerm_resource_group.jobs.name
  location            = var.location
  tags                = local.tags
}
resource "azurerm_role_assignment" "pull" {
  for_each             = local.jobs
  scope                = azurerm_container_registry.images.id
  role_definition_name = "AcrPull"
  principal_id         = azurerm_user_assigned_identity.worker[each.key].principal_id
}
resource "azurerm_role_assignment" "artifacts" {
  for_each             = { for key, shape in local.jobs : key => shape if key != "probe" }
  scope                = azurerm_storage_container.artifacts[startswith(each.key, "research-") ? "research" : "artifacts"].id
  role_definition_name = "Storage Blob Data Contributor"
  principal_id         = azurerm_user_assigned_identity.worker[each.key].principal_id
}
resource "azurerm_role_assignment" "scratch" {
  for_each             = local.jobs
  scope                = azurerm_storage_container.artifacts["scratch"].id
  role_definition_name = "Storage Blob Data Contributor"
  principal_id         = azurerm_user_assigned_identity.worker[each.key].principal_id
}
resource "azurerm_container_app_job" "worker" {
  for_each                     = var.enable_jobs ? local.jobs : {}
  name                         = "${local.name}-${lookup({ large-memory = "large", research-small = "r-small", research-medium = "r-medium", research-large-memory = "r-large" }, each.key, each.key)}"
  resource_group_name          = azurerm_resource_group.jobs.name
  location                     = var.location
  container_app_environment_id = azurerm_container_app_environment.runtime.id
  workload_profile_name        = "dedicated-d16"
  replica_timeout_in_seconds   = each.value.timeout
  replica_retry_limit          = 0
  manual_trigger_config {
    parallelism              = 1
    replica_completion_count = 1
  }
  identity {
    type         = "UserAssigned"
    identity_ids = [azurerm_user_assigned_identity.worker[each.key].id]
  }
  registry {
    server   = split("/", startswith(each.key, "research-") ? var.research_image : var.application_image)[0]
    identity = azurerm_user_assigned_identity.worker[each.key].id
  }
  template {
    container {
      name    = "worker"
      image   = startswith(each.key, "research-") ? var.research_image : var.application_image
      command = ["/usr/bin/tini", "--", "/usr/local/bin/entrypoint.sh"]
      args    = each.key == "probe" ? ["release-probe", "--release-id", "unsubmitted", "--expected-cloud", "azure"] : startswith(each.key, "research-") ? ["job", "research", "--date", "1970-01-01", "--run-id", "00000000000000000000000000000000"] : ["job", "staging_probe", "--date", "1970-01-01"]
      cpu     = each.value.cpu
      memory  = each.value.memory
      dynamic "env" {
        for_each = merge(
          each.key == "probe" ? {} : startswith(each.key, "research-") ? merge(
            var.research_environment,
            lookup(var.research_environment_by_class, replace(each.key, "research-", ""), {})
          ) : merge(var.runtime_environment, lookup(var.runtime_environment_by_class, each.key, {})),
          {
            RP_ENV                              = var.environment
            RP_CLOUD                            = "azure"
            RP_STORAGE_URI                      = "abfs://${each.key == "probe" ? "scratch" : startswith(each.key, "research-") ? "research" : "artifacts"}@${azurerm_storage_account.artifacts.name}.dfs.core.windows.net"
            RP_SCRATCH_URI                      = "abfs://scratch@${azurerm_storage_account.artifacts.name}.dfs.core.windows.net"
            RP_RESOURCE_CLASS                   = each.key == "probe" ? "small" : replace(each.key, "research-", "")
            RP_AZURE_MANAGED_IDENTITY_CLIENT_ID = azurerm_user_assigned_identity.worker[each.key].client_id
          },
          each.key == "probe" ? {} : {
            RP_RESOURCE_CONFIG = jsonencode({ initialize = false, state = {
              plugin                           = "postgresql"
              host                             = azurerm_postgresql_flexible_server.admission.fqdn
              database                         = azurerm_postgresql_flexible_server_database.admission.name
              user                             = azurerm_user_assigned_identity.worker[each.key].name
              sslmode                          = "verify-full"
              sslrootcert                      = "/etc/ssl/certs/ca-certificates.crt"
              azure_identity                   = true
              azure_managed_identity_client_id = azurerm_user_assigned_identity.worker[each.key].client_id
            } })
          }
        )
        content {
          name  = env.key
          value = env.value
        }
      }
    }
  }
  lifecycle {
    precondition {
      condition     = startswith(startswith(each.key, "research-") ? var.research_image : var.application_image, "${local.compact}acr.azurecr.io/")
      error_message = "Mirror each reviewed image into this environment's private registry before enabling jobs."
    }
  }
  tags       = local.tags
  depends_on = [azurerm_role_assignment.pull, azurerm_private_endpoint.endpoint]
}
resource "azurerm_role_definition" "dispatcher" {
  name        = "${local.name}-dispatcher"
  scope       = azurerm_resource_group.jobs.id
  description = "Trusted execution authority on individually assigned accepted jobs. No definition writes, role grants or secret reads."
  permissions {
    actions = ["Microsoft.App/jobs/read", "Microsoft.App/jobs/start/action", "Microsoft.App/jobs/executions/read", "Microsoft.App/jobs/stop/execution/action"]
  }
  assignable_scopes = [azurerm_resource_group.jobs.id]
}
resource "azurerm_role_assignment" "dispatcher" {
  for_each           = azurerm_container_app_job.worker
  scope              = azurerm_container_app_job.worker[each.key].id
  role_definition_id = azurerm_role_definition.dispatcher.role_definition_resource_id
  principal_id       = var.controller_principal_id
}
resource "azurerm_role_assignment" "logs" {
  scope                = azurerm_log_analytics_workspace.runtime.id
  role_definition_name = "Log Analytics Reader"
  principal_id         = var.controller_principal_id
}
resource "azurerm_role_assignment" "publisher" {
  count                = var.publisher_enabled ? 1 : var.publisher_principal_id == null ? 0 : 1
  scope                = azurerm_container_registry.images.id
  role_definition_name = "AcrPush"
  principal_id         = var.publisher_principal_id
}
# Approved 2026-12-24: existing controller verifies batch outputs and research
# manifests. Read only these two private containers; no new operator principals.
resource "azurerm_role_assignment" "controller_artifact_read" {
  for_each             = toset(["artifacts", "research"])
  scope                = azurerm_storage_container.artifacts[each.key].id
  role_definition_name = "Storage Blob Data Reader"
  principal_id         = var.controller_principal_id
}
