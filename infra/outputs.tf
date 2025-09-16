# Output values for the enhanced Azure Cost Optimizer infrastructure

# Basic infrastructure outputs
output "resource_group_name" {
  description = "Name of the resource group"
  value       = azurerm_resource_group.rg.name
}

output "resource_group_id" {
  description = "ID of the resource group"
  value       = azurerm_resource_group.rg.id
}

output "storage_account_name" {
  description = "Name of the cost export storage account"
  value       = azurerm_storage_account.cost_export_sa.name
}

output "key_vault_name" {
  description = "Name of the Key Vault"
  value       = azurerm_key_vault.kv.name
}

output "key_vault_uri" {
  description = "URI of the Key Vault"
  value       = azurerm_key_vault.kv.vault_uri
}

output "log_analytics_workspace_id" {
  description = "ID of the Log Analytics Workspace"
  value       = azurerm_log_analytics_workspace.law.workspace_id
}

# Multi-subscription outputs
output "target_subscriptions" {
  description = "List of target subscriptions for cost monitoring"
  value       = var.target_subscriptions
}

output "management_group_id" {
  description = "Management Group ID (if configured)"
  value       = var.management_group_id
}

# Security outputs
output "managed_identity_client_id" {
  description = "Client ID of the user-assigned managed identity"
  value       = azurerm_user_assigned_identity.cost_optimizer_identity.client_id
}

output "managed_identity_principal_id" {
  description = "Principal ID of the user-assigned managed identity"
  value       = azurerm_user_assigned_identity.cost_optimizer_identity.principal_id
}

output "cost_optimization_reader_role_id" {
  description = "ID of the custom Cost Optimization Reader role"
  value       = azurerm_role_definition.cost_optimization_reader.role_definition_id
}

output "cost_optimization_contributor_role_id" {
  description = "ID of the custom Cost Optimization Contributor role"
  value       = azurerm_role_definition.cost_optimization_contributor.role_definition_id
}

# Automation outputs (conditional)
output "function_app_name" {
  description = "Name of the Function App (if automation is enabled)"
  value       = var.enable_automation ? azurerm_linux_function_app.cost_optimizer_functions[0].name : null
}

output "function_app_hostname" {
  description = "Hostname of the Function App (if automation is enabled)"
  value       = var.enable_automation ? azurerm_linux_function_app.cost_optimizer_functions[0].default_hostname : null
}

output "logic_app_workflow_id" {
  description = "ID of the Logic App workflow (if automation is enabled)"
  value       = var.enable_automation ? azurerm_logic_app_workflow.cost_anomaly_workflow[0].id : null
}

output "action_group_id" {
  description = "ID of the monitoring action group (if automation is enabled)"
  value       = var.enable_automation ? azurerm_monitor_action_group.cost_alerts[0].id : null
}

# Policy outputs
output "azure_policy_definitions" {
  description = "List of Azure Policy definition IDs created"
  value = var.enable_azure_policy ? [
    azurerm_policy_definition.require_cost_center_tag[0].id,
    azurerm_policy_definition.vm_size_restrictions[0].id,
    azurerm_policy_definition.unused_disk_detection[0].id
  ] : []
}

output "subscription_policy_assignments" {
  description = "List of subscription-level policy assignment IDs"
  value = var.enable_azure_policy ? [
    azurerm_subscription_policy_assignment.require_cost_center_tag[0].id,
    azurerm_subscription_policy_assignment.vm_size_restrictions[0].id
  ] : []
}

output "management_group_policy_assignments" {
  description = "List of management group policy assignment IDs"
  value = var.enable_azure_policy && var.management_group_id != "" ? [
    azurerm_management_group_policy_assignment.mg_cost_center_tag[0].id,
    azurerm_management_group_policy_assignment.mg_vm_size_restrictions[0].id
  ] : []
}

# Private endpoint outputs
output "private_endpoints_enabled" {
  description = "Whether private endpoints are enabled"
  value       = var.enable_private_endpoints
}

output "key_vault_private_endpoint_id" {
  description = "ID of the Key Vault private endpoint (if enabled)"
  value       = var.enable_private_endpoints ? azurerm_private_endpoint.key_vault[0].id : null
}

output "storage_private_endpoint_id" {
  description = "ID of the storage account private endpoint (if enabled)"
  value       = var.enable_private_endpoints ? azurerm_private_endpoint.storage[0].id : null
}

# Configuration outputs
output "environment" {
  description = "Environment name"
  value       = var.environment
}

output "automation_enabled" {
  description = "Whether automation features are enabled"
  value       = var.enable_automation
}

output "azure_policy_enabled" {
  description = "Whether Azure Policy integration is enabled"
  value       = var.enable_azure_policy
}

output "cost_anomaly_threshold" {
  description = "Cost anomaly detection threshold percentage"
  value       = var.cost_anomaly_threshold
}

# Webhook configuration (non-sensitive parts only)
output "webhook_endpoints_configured" {
  description = "List of configured webhook endpoint types"
  value       = keys(var.webhook_endpoints)
}