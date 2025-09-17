# Cost Governance Infrastructure
# This file contains resources for cost governance, budgets, and cost management

# Data source for current billing account (if needed)
data "azurerm_billing_enrollment_account_scope" "main" {
  count                = var.enable_cost_guardrails ? 1 : 0
  billing_account_name = var.subscription_id  # This will need to be adjusted based on your billing setup
  enrollment_account_name = var.subscription_id
}

# Budget for primary subscription
resource "azurerm_consumption_budget_subscription" "main_budget" {
  count           = var.enable_cost_guardrails ? 1 : 0
  name            = "cost-optimizer-budget-${var.environment}"
  subscription_id = var.subscription_id

  amount     = var.budget_governance_settings.monthly_spend_limit
  time_grain = "Monthly"

  time_period {
    start_date = formatdate("YYYY-MM-01", timestamp())
    end_date   = formatdate("YYYY-MM-01", timeadd(timestamp(), "8760h")) # 1 year from now
  }

  # Warning threshold
  notification {
    enabled   = true
    threshold = var.budget_governance_settings.budget_threshold_warning
    operator  = "GreaterThan"
    threshold_type = "Actual"

    contact_emails = concat(
      var.budget_governance_settings.emergency_contact_emails,
      ["cost-alerts@company.com"] # Add your default email
    )

    contact_groups = []
    contact_roles  = ["Owner", "Contributor"]
  }

  # Critical threshold
  notification {
    enabled   = true
    threshold = var.budget_governance_settings.budget_threshold_critical
    operator  = "GreaterThan"
    threshold_type = "Actual"

    contact_emails = var.budget_governance_settings.emergency_contact_emails
    contact_groups = []
    contact_roles  = ["Owner"]
  }

  # Forecast threshold
  notification {
    enabled   = var.compliance_settings.enable_forecast_alerts
    threshold = 100
    operator  = "GreaterThan"
    threshold_type = "Forecasted"

    contact_emails = var.budget_governance_settings.emergency_contact_emails
    contact_groups = []
    contact_roles  = ["Owner"]
  }
}

# Budgets for individual cost centers
resource "azurerm_consumption_budget_subscription" "cost_center_budgets" {
  for_each        = var.cost_centers
  name            = "budget-${each.key}-${var.environment}"
  subscription_id = var.subscription_id

  amount     = each.value.monthly_budget
  time_grain = "Monthly"

  time_period {
    start_date = formatdate("YYYY-MM-01", timestamp())
    end_date   = formatdate("YYYY-MM-01", timeadd(timestamp(), "8760h"))
  }

  filter {
    dimension {
      name = "ResourceGroupName"
      operator = "In"
      values = [for k, v in var.cost_centers : "${each.key}-*"] # Assumes RG naming convention
    }

    tag {
      name = "CostCenter"
      operator = "In"
      values = [each.key]
    }
  }

  # Multiple thresholds for each cost center
  dynamic "notification" {
    for_each = each.value.alert_thresholds
    content {
      enabled   = true
      threshold = notification.value
      operator  = "GreaterThan"
      threshold_type = "Actual"

      contact_emails = [each.value.owner_email]
      contact_groups = []
      contact_roles  = ["Owner"]
    }
  }
}

# Cost anomaly detection (using Action Groups)
resource "azurerm_monitor_action_group" "cost_anomaly_alerts" {
  count               = var.compliance_settings.enable_cost_anomaly_detection ? 1 : 0
  name                = "cost-anomaly-alerts-${var.environment}"
  resource_group_name = var.resource_group_name
  short_name          = "costanomaly"

  # Email notifications
  dynamic "email_receiver" {
    for_each = var.budget_governance_settings.emergency_contact_emails
    content {
      name          = "email-${email_receiver.key}"
      email_address = email_receiver.value
    }
  }

  # Webhook for escalation
  dynamic "webhook_receiver" {
    for_each = var.budget_governance_settings.escalation_webhook_url != "" ? [1] : []
    content {
      name                    = "escalation-webhook"
      service_uri            = var.budget_governance_settings.escalation_webhook_url
      use_common_alert_schema = true
    }
  }

  # Azure Function for automated response
  dynamic "azure_function_receiver" {
    for_each = var.enable_automation ? [1] : []
    content {
      name                     = "cost-response-function"
      function_app_resource_id = azurerm_windows_function_app.cost_optimizer[0].id
      function_name           = "CostAnomalyResponse"
      http_trigger_url        = "https://${azurerm_windows_function_app.cost_optimizer[0].name}.azurewebsites.net/api/CostAnomalyResponse"
      use_common_alert_schema = true
    }
  }
}

# Cost Management Exports for detailed analysis
resource "azurerm_cost_management_export_subscription" "detailed_cost_export" {
  count           = var.enable_cost_guardrails ? 1 : 0
  name            = "detailed-cost-export-${var.environment}"
  subscription_id = var.subscription_id

  recurrence_type = "Daily"
  recurrence_period_start_date = formatdate("YYYY-MM-DD", timestamp())
  recurrence_period_end_date   = formatdate("YYYY-MM-DD", timeadd(timestamp(), "8760h"))

  delivery_info {
    storage_account_id = azurerm_storage_account.cost_data.id
    container_name     = "cost-governance-exports"
    root_folder_path   = "cost-governance"
  }

  query {
    type       = "ActualCost"
    time_frame = "MonthToDate"
    
    dataset {
      granularity = "Daily"
      aggregation {
        column_name = "Cost"
        name        = "Cost"
      }
      aggregation {
        column_name = "UsageQuantity" 
        name        = "UsageQuantity"
      }
      
      # Group by cost center and project for allocation
      grouping {
        column_type = "Tag"
        name        = "CostCenter"
      }
      grouping {
        column_type = "Tag" 
        name        = "Project"
      }
      grouping {
        column_type = "Dimension"
        name        = "ResourceGroup"
      }
    }
  }
}

# Log Analytics Workspace for cost governance monitoring
resource "azurerm_log_analytics_workspace" "cost_governance" {
  count               = var.compliance_settings.enable_compliance_monitoring ? 1 : 0
  name                = "law-cost-governance-${var.environment}"
  location            = var.location
  resource_group_name = var.resource_group_name
  sku                 = "PerGB2018"
  retention_in_days   = var.compliance_settings.audit_log_retention_days

  tags = {
    Environment = var.environment
    Purpose     = "CostGovernance"
    CostCenter  = "IT-Operations"
  }
}

# Application Insights for cost optimization function monitoring
resource "azurerm_application_insights" "cost_governance" {
  count               = var.enable_automation ? 1 : 0
  name                = "appi-cost-governance-${var.environment}"
  location            = var.location
  resource_group_name = var.resource_group_name
  workspace_id        = azurerm_log_analytics_workspace.cost_governance[0].id
  application_type    = "web"

  tags = {
    Environment = var.environment
    Purpose     = "CostGovernanceMonitoring"
    CostCenter  = "IT-Operations" 
  }
}

# Alert rules for cost governance violations
resource "azurerm_monitor_metric_alert" "high_daily_spend" {
  count               = var.enable_cost_guardrails ? 1 : 0
  name                = "high-daily-spend-${var.environment}"
  resource_group_name = var.resource_group_name
  scopes              = ["/subscriptions/${var.subscription_id}"]
  description         = "Alert when daily spend exceeds threshold"
  severity           = 1
  frequency          = "PT1H"
  window_size        = "PT4H"

  criteria {
    metric_namespace = "Microsoft.Consumption/subscriptions"
    metric_name      = "ActualCost"
    aggregation      = "Total"
    operator         = "GreaterThan"
    threshold        = var.cost_guardrails_config.max_daily_spend
  }

  action {
    action_group_id = azurerm_monitor_action_group.cost_anomaly_alerts[0].id
  }

  tags = {
    Environment = var.environment
    AlertType   = "CostGovernance"
  }
}

# Resource quota monitoring (example for VMs)
resource "azurerm_monitor_metric_alert" "vm_quota_alert" {
  count               = var.resource_governance_rules.enable_resource_quotas ? 1 : 0
  name                = "vm-quota-alert-${var.environment}"
  resource_group_name = var.resource_group_name
  scopes              = ["/subscriptions/${var.subscription_id}"]
  description         = "Alert when VM quota usage is high"
  severity           = 2
  frequency          = "PT15M"
  window_size        = "PT1H"

  criteria {
    metric_namespace = "Microsoft.Compute/virtualMachines"
    metric_name      = "Percentage CPU"
    aggregation      = "Average"
    operator         = "LessThan"
    threshold        = var.resource_governance_rules.idle_vm_cpu_threshold

    dimension {
      name     = "VMName"
      operator = "Include"
      values   = ["*"]
    }
  }

  action {
    action_group_id = azurerm_monitor_action_group.cost_anomaly_alerts[0].id
  }

  tags = {
    Environment = var.environment
    AlertType   = "ResourceGovernance"
  }
}

# Emergency brake Logic App (stops all non-critical resources)
resource "azurerm_logic_app_workflow" "emergency_cost_brake" {
  count               = var.enable_cost_guardrails && var.enable_automation ? 1 : 0
  name                = "emergency-cost-brake-${var.environment}"
  location            = var.location
  resource_group_name = var.resource_group_name

  tags = {
    Environment = var.environment
    Purpose     = "EmergencyCostControl"
    CriticalSystem = "true"
  }
}

# Cost center compliance dashboard (using workbook)
resource "azurerm_application_insights_workbook" "cost_governance_dashboard" {
  count               = var.compliance_settings.enable_compliance_monitoring ? 1 : 0
  name                = "cost-governance-dashboard-${var.environment}"
  resource_group_name = var.resource_group_name
  location            = var.location
  display_name       = "Cost Governance Dashboard"
  data_json = jsonencode({
    version = "Notebook/1.0"
    items = [
      {
        type = 1
        content = {
          json = "# Cost Governance Dashboard\n\nThis dashboard provides an overview of cost governance metrics, budget compliance, and optimization opportunities."
        }
      }
      # Additional dashboard configuration would go here
    ]
  })

  tags = {
    Environment = var.environment
    Purpose     = "CostGovernanceDashboard"
  }
}