resource "azurerm_storage_container" "research" {
  count                 = var.research_artifact_name == null ? 0 : 1
  name                  = var.research_artifact_name
  storage_account_id    = azurerm_storage_account.data.id
  container_access_type = "private"
  lifecycle {
    precondition {
      condition = !contains([var.container_name, var.airflow_log_container_name,
      var.scratch_container_name, var.backup_container_name], var.research_artifact_name)
      error_message = "Research artifacts require a distinct storage boundary."
    }
  }
}
resource "azurerm_role_assignment" "research_artifacts" {
  count                = var.research_artifact_name == null ? 0 : 1
  scope                = azurerm_storage_container.research[0].id
  role_definition_name = "Storage Blob Data Contributor"
  principal_id         = azurerm_user_assigned_identity.roles["research"].principal_id
}
resource "azurerm_role_assignment" "research_reports" {
  count                = var.research_artifact_name == null ? 0 : 1
  scope                = azurerm_storage_container.research[0].id
  role_definition_name = "Storage Blob Data Reader"
  principal_id         = azurerm_user_assigned_identity.roles["notebook"].principal_id
}
output "research_storage_uri" { value = var.research_artifact_name == null ? null : "abfs://${var.research_artifact_name}@${azurerm_storage_account.data.name}.dfs.core.windows.net" }
output "research_runtime_identity" { value = azurerm_user_assigned_identity.roles["research"].id }
output "research_runtime_client_id" { value = azurerm_user_assigned_identity.roles["research"].client_id }
