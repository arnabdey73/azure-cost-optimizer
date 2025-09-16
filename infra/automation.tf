# Automation Resources for Real-time Cost Optimization
# This file contains Logic Apps, Function Apps, and automation resources

# Storage account for Function App (if automation is enabled)
resource "azurerm_storage_account" "automation_storage" {
  count                    = var.enable_automation ? 1 : 0
  name                     = "${replace(var.resource_group_name, "-", "")}autosa"
  resource_group_name      = azurerm_resource_group.rg.name
  location                 = azurerm_resource_group.rg.location
  account_tier             = "Standard"
  account_replication_type = "LRS"
  min_tls_version          = "TLS1_2"
  https_traffic_only_enabled = true

  tags = {
    environment = var.environment
    application = "azure-cost-optimizer-automation"
    purpose     = "function-app-storage"
  }
}

# Service Plan for Function Apps
resource "azurerm_service_plan" "automation_plan" {
  count               = var.enable_automation ? 1 : 0
  name                = "${var.resource_group_name}-automation-plan"
  resource_group_name = azurerm_resource_group.rg.name
  location            = azurerm_resource_group.rg.location
  os_type             = "Linux"
  sku_name            = "Y1"  # Consumption plan for cost efficiency

  tags = {
    environment = var.environment
    application = "azure-cost-optimizer-automation"
  }
}

# Function App for Cost Optimization Automation
resource "azurerm_linux_function_app" "cost_optimizer_functions" {
  count               = var.enable_automation ? 1 : 0
  name                = "${var.resource_group_name}-functions"
  resource_group_name = azurerm_resource_group.rg.name
  location            = azurerm_resource_group.rg.location
  service_plan_id     = azurerm_service_plan.automation_plan[0].id
  storage_account_name       = azurerm_storage_account.automation_storage[0].name
  storage_account_access_key = azurerm_storage_account.automation_storage[0].primary_access_key

  site_config {
    application_stack {
      python_version = "3.9"
    }
    
    cors {
      allowed_origins = ["*"]
    }
  }

  app_settings = {
    "FUNCTIONS_WORKER_RUNTIME"     = "python"
    "WEBSITES_ENABLE_APP_SERVICE_STORAGE" = false
    "KEY_VAULT_URL"                = azurerm_key_vault.kv.vault_uri
    "LOG_ANALYTICS_WORKSPACE_ID"   = azurerm_log_analytics_workspace.law.workspace_id
    "COST_ANOMALY_THRESHOLD"       = var.cost_anomaly_threshold
    "ENABLE_SLACK_NOTIFICATIONS"   = contains(keys(var.webhook_endpoints), "slack") ? "true" : "false"
    "ENABLE_TEAMS_NOTIFICATIONS"   = contains(keys(var.webhook_endpoints), "teams") ? "true" : "false"
  }

  identity {
    type = "SystemAssigned"
  }

  tags = {
    environment = var.environment
    application = "azure-cost-optimizer-automation"
  }

  depends_on = [
    azurerm_storage_account.automation_storage,
    azurerm_service_plan.automation_plan
  ]
}

# Grant Function App access to Key Vault
resource "azurerm_key_vault_access_policy" "function_app_access" {
  count        = var.enable_automation ? 1 : 0
  key_vault_id = azurerm_key_vault.kv.id
  tenant_id    = azurerm_linux_function_app.cost_optimizer_functions[0].identity[0].tenant_id
  object_id    = azurerm_linux_function_app.cost_optimizer_functions[0].identity[0].principal_id

  secret_permissions = [
    "Get", "List"
  ]
}

# Logic App for Cost Anomaly Workflow
resource "azurerm_logic_app_workflow" "cost_anomaly_workflow" {
  count               = var.enable_automation ? 1 : 0
  name                = "${var.resource_group_name}-cost-anomaly-logic"
  location            = azurerm_resource_group.rg.location
  resource_group_name = azurerm_resource_group.rg.name

  tags = {
    environment = var.environment
    application = "azure-cost-optimizer-automation"
  }
}

# Action Group for Cost Alerts
resource "azurerm_monitor_action_group" "cost_alerts" {
  count               = var.enable_automation ? 1 : 0
  name                = "${var.resource_group_name}-cost-alerts"
  resource_group_name = azurerm_resource_group.rg.name
  short_name          = "cost-alert"

  # Webhook actions for each configured endpoint
  dynamic "webhook_receiver" {
    for_each = var.webhook_endpoints
    content {
      name                    = "webhook-${webhook_receiver.key}"
      service_uri             = webhook_receiver.value.url
      use_common_alert_schema = true
    }
  }

  # Function App receiver for processing alerts
  azure_function_receiver {
    name                     = "function-processor"
    function_app_resource_id = var.enable_automation ? azurerm_linux_function_app.cost_optimizer_functions[0].id : ""
    function_name            = "CostAnomalyProcessor"
    http_trigger_url         = var.enable_automation ? "${azurerm_linux_function_app.cost_optimizer_functions[0].default_hostname}/api/CostAnomalyProcessor" : ""
    use_common_alert_schema  = true
  }

  tags = {
    environment = var.environment
    application = "azure-cost-optimizer-automation"
  }
}

# Metric Alert for Daily Cost Threshold
resource "azurerm_monitor_metric_alert" "daily_cost_threshold" {
  count               = var.enable_automation ? 1 : 0
  name                = "${var.resource_group_name}-daily-cost-alert"
  resource_group_name = azurerm_resource_group.rg.name
  scopes              = ["/subscriptions/${var.subscription_id}"]
  description         = "Alert when daily costs exceed threshold"
  severity            = 2
  frequency           = "PT1H"
  window_size         = "PT24H"

  criteria {
    metric_namespace = "Microsoft.CostManagement/Billing"
    metric_name      = "ActualCost"
    aggregation      = "Total"
    operator         = "GreaterThan"
    threshold        = 1000  # This should be configurable based on budget
  }

  action {
    action_group_id = azurerm_monitor_action_group.cost_alerts[0].id
  }

  tags = {
    environment = var.environment
    application = "azure-cost-optimizer-automation"
  }
}

# Budget Alert for Subscription
resource "azurerm_consumption_budget_subscription" "automated_budget" {
  count           = var.enable_automation ? 1 : 0
  name            = "${var.resource_group_name}-automated-budget"
  subscription_id = var.subscription_id
  amount          = 5000  # This should be configurable
  time_grain      = "Monthly"

  time_period {
    start_date = "2025-01-01"
    end_date   = "2025-12-31"
  }

  notification {
    enabled         = true
    operator        = "GreaterThan"
    threshold       = 80
    contact_emails  = []  # Will be handled by webhook
    threshold_type  = "Percentage"
    
    # Link to Action Group for automated responses
    contact_groups = [azurerm_monitor_action_group.cost_alerts[0].id]
  }

  notification {
    enabled         = true
    operator        = "GreaterThan"
    threshold       = 100
    contact_emails  = []
    threshold_type  = "Percentage"
    
    contact_groups = [azurerm_monitor_action_group.cost_alerts[0].id]
  }
}

# Store webhook configurations in Key Vault
resource "azurerm_key_vault_secret" "webhook_configs" {
  for_each     = var.webhook_endpoints
  name         = "webhook-${each.key}-config"
  value        = jsonencode({
    url    = each.value.url
    type   = each.value.type
    secret = each.value.secret
  })
  key_vault_id = azurerm_key_vault.kv.id
  
  depends_on = [
    azurerm_key_vault_access_policy.terraform_access
  ]
}