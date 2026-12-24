output "admission_contract" {
  value = {
    schema_version = 1
    environment    = var.environment
    host           = azurerm_postgresql_flexible_server.admission.fqdn
    database       = azurerm_postgresql_flexible_server_database.admission.name
    owner          = var.administrator_name
    workers = { for key, identity in azurerm_user_assigned_identity.worker : key => {
      name = identity.name, object_id = identity.principal_id, client_id = identity.client_id
    } if key != "probe" }
  }
}
output "job_inventory" {
  description = "Not an accepted runtime contract: review actual ARM definitions and fingerprints after provisioning."
  value = {
    environment = var.environment
    jobs = { for key, job in azurerm_container_app_job.worker : key => {
      resource_id = job.id
      image       = startswith(key, "research-") ? var.research_image : var.application_image
      class_name  = key == "probe" ? "small" : replace(key, "research-", "")
      kind        = startswith(key, "research-") ? "research" : key == "probe" ? "probe" : "batch"
      storage_uri = "abfs://${key == "probe" ? "scratch" : startswith(key, "research-") ? "research" : "artifacts"}@${azurerm_storage_account.artifacts.name}.dfs.core.windows.net"
      scratch_uri = "abfs://scratch@${azurerm_storage_account.artifacts.name}.dfs.core.windows.net"
    } }
    log_workspace_id = azurerm_log_analytics_workspace.runtime.workspace_id
    registry         = azurerm_container_registry.images.login_server
    vault_uri        = azurerm_key_vault.runtime.vault_uri
    vnet_id          = azurerm_virtual_network.jobs.id
  }
}
