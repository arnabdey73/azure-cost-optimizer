# Enhanced Security Configuration
# This file contains RBAC roles, private endpoints, and enhanced security configurations

# Data sources for current configuration
data "azurerm_client_config" "current" {}
data "azurerm_subscription" "primary" {}

# Custom RBAC Role Definition: Cost Optimization Reader
resource "azurerm_role_definition" "cost_optimization_reader" {
  name        = "Cost Optimization Reader"
  scope       = "/subscriptions/${var.subscription_id}"
  description = "Custom role for reading cost data and optimization metrics"

  permissions {
    actions = [
      "Microsoft.CostManagement/*/read",
      "Microsoft.Consumption/*/read",
      "Microsoft.Billing/*/read",
      "Microsoft.Advisor/*/read",
      "Microsoft.Compute/virtualMachines/read",
      "Microsoft.Compute/disks/read",
      "Microsoft.Storage/storageAccounts/read",
      "Microsoft.Resources/subscriptions/resourceGroups/read",
      "Microsoft.Resources/subscriptions/resources/read",
      "Microsoft.Insights/metrics/read",
      "Microsoft.Insights/metricDefinitions/read"
    ]
    not_actions = []
    data_actions = []
    not_data_actions = []
  }

  assignable_scopes = [
    "/subscriptions/${var.subscription_id}"
  ]
}

# Custom RBAC Role Definition: Cost Optimization Contributor
resource "azurerm_role_definition" "cost_optimization_contributor" {
  name        = "Cost Optimization Contributor"
  scope       = "/subscriptions/${var.subscription_id}"
  description = "Custom role for cost optimization actions including VM management"

  permissions {
    actions = [
      "Microsoft.CostManagement/*/read",
      "Microsoft.Consumption/*/read",
      "Microsoft.Billing/*/read",
      "Microsoft.Advisor/*/read",
      "Microsoft.Compute/virtualMachines/read",
      "Microsoft.Compute/virtualMachines/deallocate/action",
      "Microsoft.Compute/virtualMachines/start/action",
      "Microsoft.Compute/virtualMachines/restart/action",
      "Microsoft.Compute/virtualMachines/resize/action",
      "Microsoft.Compute/disks/read",
      "Microsoft.Compute/disks/delete",
      "Microsoft.Storage/storageAccounts/read",
      "Microsoft.Resources/subscriptions/resourceGroups/read",
      "Microsoft.Resources/subscriptions/resources/read",
      "Microsoft.Insights/metrics/read",
      "Microsoft.Insights/metricDefinitions/read",
      "Microsoft.Insights/diagnosticSettings/read",
      "Microsoft.Insights/diagnosticSettings/write"
    ]
    not_actions = []
    data_actions = []
    not_data_actions = []
  }

  assignable_scopes = [
    "/subscriptions/${var.subscription_id}"
  ]
}

# User-Assigned Managed Identity for Cost Optimizer
resource "azurerm_user_assigned_identity" "cost_optimizer_identity" {
  name                = "${var.resource_group_name}-cost-optimizer-identity"
  resource_group_name = azurerm_resource_group.rg.name
  location            = azurerm_resource_group.rg.location

  tags = {
    environment = var.environment
    application = "azure-cost-optimizer"
    purpose     = "managed-identity"
  }
}

# Role Assignment: Cost Optimization Reader to Managed Identity
resource "azurerm_role_assignment" "cost_optimizer_reader" {
  scope                = "/subscriptions/${var.subscription_id}"
  role_definition_id   = azurerm_role_definition.cost_optimization_reader.role_definition_resource_id
  principal_id         = azurerm_user_assigned_identity.cost_optimizer_identity.principal_id
}

# Role Assignment: Cost Optimization Contributor to Managed Identity (if automation enabled)
resource "azurerm_role_assignment" "cost_optimizer_contributor" {
  count              = var.enable_automation ? 1 : 0
  scope              = "/subscriptions/${var.subscription_id}"
  role_definition_id = azurerm_role_definition.cost_optimization_contributor.role_definition_resource_id
  principal_id       = azurerm_user_assigned_identity.cost_optimizer_identity.principal_id
}

# Multi-subscription role assignments for target subscriptions
resource "azurerm_role_assignment" "multi_sub_reader" {
  for_each           = var.target_subscriptions != null ? toset(var.target_subscriptions) : toset([])
  scope              = "/subscriptions/${each.value}"
  role_definition_id = azurerm_role_definition.cost_optimization_reader.role_definition_resource_id
  principal_id       = azurerm_user_assigned_identity.cost_optimizer_identity.principal_id
}

# Private DNS Zone for Key Vault (if private endpoints enabled)
resource "azurerm_private_dns_zone" "key_vault" {
  count               = var.enable_private_endpoints ? 1 : 0
  name                = "privatelink.vaultcore.azure.net"
  resource_group_name = azurerm_resource_group.rg.name

  tags = {
    environment = var.environment
    application = "azure-cost-optimizer"
  }
}

# Private DNS Zone for Storage Account (if private endpoints enabled)
resource "azurerm_private_dns_zone" "storage" {
  count               = var.enable_private_endpoints ? 1 : 0
  name                = "privatelink.blob.core.windows.net"
  resource_group_name = azurerm_resource_group.rg.name

  tags = {
    environment = var.environment
    application = "azure-cost-optimizer"
  }
}

# Private Endpoint for Key Vault
resource "azurerm_private_endpoint" "key_vault" {
  count               = var.enable_private_endpoints ? 1 : 0
  name                = "${azurerm_key_vault.kv.name}-pe"
  location            = azurerm_resource_group.rg.location
  resource_group_name = azurerm_resource_group.rg.name
  subnet_id           = var.private_endpoint_subnet_id

  private_service_connection {
    name                           = "${azurerm_key_vault.kv.name}-psc"
    private_connection_resource_id = azurerm_key_vault.kv.id
    subresource_names             = ["vault"]
    is_manual_connection          = false
  }

  private_dns_zone_group {
    name                 = "key-vault-dns-zone-group"
    private_dns_zone_ids = [azurerm_private_dns_zone.key_vault[0].id]
  }

  tags = {
    environment = var.environment
    application = "azure-cost-optimizer"
  }
}

# Private Endpoint for Storage Account
resource "azurerm_private_endpoint" "storage" {
  count               = var.enable_private_endpoints ? 1 : 0
  name                = "${azurerm_storage_account.cost_export_sa.name}-pe"
  location            = azurerm_resource_group.rg.location
  resource_group_name = azurerm_resource_group.rg.name
  subnet_id           = var.private_endpoint_subnet_id

  private_service_connection {
    name                           = "${azurerm_storage_account.cost_export_sa.name}-psc"
    private_connection_resource_id = azurerm_storage_account.cost_export_sa.id
    subresource_names             = ["blob"]
    is_manual_connection          = false
  }

  private_dns_zone_group {
    name                 = "storage-dns-zone-group"
    private_dns_zone_ids = [azurerm_private_dns_zone.storage[0].id]
  }

  tags = {
    environment = var.environment
    application = "azure-cost-optimizer"
  }
}

# Enhanced Key Vault Access Policy for Managed Identity
resource "azurerm_key_vault_access_policy" "managed_identity_access" {
  key_vault_id = azurerm_key_vault.kv.id
  tenant_id    = azurerm_user_assigned_identity.cost_optimizer_identity.tenant_id
  object_id    = azurerm_user_assigned_identity.cost_optimizer_identity.principal_id

  secret_permissions = [
    "Get", "List"
  ]
}

# Function App Managed Identity Access (if automation enabled)
resource "azurerm_key_vault_access_policy" "function_managed_identity_access" {
  count        = var.enable_automation ? 1 : 0
  key_vault_id = azurerm_key_vault.kv.id
  tenant_id    = azurerm_linux_function_app.cost_optimizer_functions[0].identity[0].tenant_id
  object_id    = azurerm_linux_function_app.cost_optimizer_functions[0].identity[0].principal_id

  secret_permissions = [
    "Get", "List"
  ]
}

# Network Security Group for Private Endpoints (if enabled)
resource "azurerm_network_security_group" "private_endpoints" {
  count               = var.enable_private_endpoints ? 1 : 0
  name                = "${var.resource_group_name}-pe-nsg"
  location            = azurerm_resource_group.rg.location
  resource_group_name = azurerm_resource_group.rg.name

  security_rule {
    name                       = "AllowHTTPS"
    priority                   = 100
    direction                  = "Inbound"
    access                     = "Allow"
    protocol                   = "Tcp"
    source_port_range          = "*"
    destination_port_range     = "443"
    source_address_prefix      = "VirtualNetwork"
    destination_address_prefix = "*"
  }

  tags = {
    environment = var.environment
    application = "azure-cost-optimizer"
  }
}

# Store Managed Identity details in Key Vault
resource "azurerm_key_vault_secret" "managed_identity_client_id" {
  name         = "managed-identity-client-id"
  value        = azurerm_user_assigned_identity.cost_optimizer_identity.client_id
  key_vault_id = azurerm_key_vault.kv.id
  
  depends_on = [
    azurerm_key_vault_access_policy.terraform_access
  ]
}

resource "azurerm_key_vault_secret" "managed_identity_principal_id" {
  name         = "managed-identity-principal-id"
  value        = azurerm_user_assigned_identity.cost_optimizer_identity.principal_id
  key_vault_id = azurerm_key_vault.kv.id
  
  depends_on = [
    azurerm_key_vault_access_policy.terraform_access
  ]
}