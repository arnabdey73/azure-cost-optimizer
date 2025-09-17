# Primary subscription configuration
variable "subscription_id" {
  description = "The primary subscription ID to deploy resources into"
  type        = string
}

# Multi-subscription support
variable "target_subscriptions" {
  description = "List of subscription IDs to monitor for cost optimization"
  type        = list(string)
  default     = []
  validation {
    condition     = length(var.target_subscriptions) <= 100
    error_message = "Maximum of 100 subscriptions can be monitored."
  }
}

variable "management_group_id" {
  description = "Management Group ID for organization-wide cost analysis (optional)"
  type        = string
  default     = ""
}

variable "resource_group_name" {
  description = "Name of the resource group"
  type        = string
  default     = "cost-optimizer-rg"
}

variable "location" {
  description = "Azure region"
  type        = string
  default     = "West Europe"
}

variable "storage_account_name" {
  description = "Name of the storage account for cost exports"
  type        = string
}

variable "container_name" {
  description = "Name of the blob container for cost exports"
  type        = string
  default     = "cost-exports"
}

variable "workspace_name" {
  description = "Name of the Log Analytics Workspace"
  type        = string
  default     = "cost-optimizer-law"
}

variable "client_secret" {
  description = "Service Principal client secret to store in Key Vault"
  type        = string
  sensitive   = true
  default     = ""  # Should be provided during deployment
}

variable "allowed_ip_ranges" {
  description = "List of IP addresses or CIDR blocks allowed to access Key Vault"
  type        = list(string)
  default     = []  # Should be configured during deployment
}

# Automation and notification configuration
variable "enable_automation" {
  description = "Enable automated cost optimization responses"
  type        = bool
  default     = false
}

variable "webhook_endpoints" {
  description = "Map of webhook endpoints for notifications (Slack, Teams, etc.)"
  type = map(object({
    url    = string
    secret = string
    type   = string # slack, teams, generic
  }))
  default   = {}
  sensitive = true
}

variable "cost_anomaly_threshold" {
  description = "Percentage threshold for cost anomaly detection"
  type        = number
  default     = 150
  validation {
    condition     = var.cost_anomaly_threshold >= 100 && var.cost_anomaly_threshold <= 500
    error_message = "Cost anomaly threshold must be between 100% and 500%."
  }
}

# Security and governance configuration
variable "enable_private_endpoints" {
  description = "Enable private endpoints for storage and key vault"
  type        = bool
  default     = false
}

variable "virtual_network_id" {
  description = "Virtual Network ID for private endpoints (required if enable_private_endpoints is true)"
  type        = string
  default     = ""
}

variable "private_endpoint_subnet_id" {
  description = "Subnet ID for private endpoints (required if enable_private_endpoints is true)"
  type        = string
  default     = ""
}

variable "enable_azure_policy" {
  description = "Enable Azure Policy integration for cost governance"
  type        = bool
  default     = true
}

variable "cost_governance_policies" {
  description = "List of cost governance policies to enforce"
  type = list(object({
    name               = string
    display_name       = string
    description        = string
    policy_rule        = string
    parameters         = map(any)
    management_group_id = optional(string)
  }))
  default = []
}

# Tagging governance
variable "required_tags" {
  description = "List of tags required for cost allocation and governance"
  type = list(object({
    tag_name     = string
    tag_values   = list(string)
    enforcement  = string # audit, deny, modify
  }))
  default = [
    {
      tag_name    = "Environment"
      tag_values  = ["dev", "test", "staging", "prod"]
      enforcement = "audit"
    },
    {
      tag_name    = "CostCenter"
      tag_values  = []
      enforcement = "audit"
    },
    {
      tag_name    = "Owner"
      tag_values  = []
      enforcement = "audit"
    }
  ]
}

# Cost allocation and chargeback configuration
variable "cost_allocation_tags" {
  description = "Tags used for cost allocation and chargeback reporting"
  type = map(object({
    tag_name            = string
    allocation_method   = string # equal, usage, custom
    default_allocation  = number # percentage for unknown/untagged resources
    require_values      = list(string)
  }))
  default = {
    "CostCenter" = {
      tag_name           = "CostCenter"
      allocation_method  = "usage"
      default_allocation = 0 # Don't allocate untagged resources
      require_values     = []
    }
    "Project" = {
      tag_name           = "Project"
      allocation_method  = "equal"
      default_allocation = 10 # 10% to overhead for untagged
      require_values     = []
    }
  }
}

# Budget controls and governance
variable "budget_governance_settings" {
  description = "Configuration for automated budget controls and governance"
  type = object({
    enable_auto_budgets        = bool
    budget_threshold_warning   = number # percentage
    budget_threshold_critical  = number # percentage
    auto_shutdown_threshold    = number # percentage - auto shutdown at this spend level
    enable_spend_limits        = bool
    monthly_spend_limit        = number # in currency units
    emergency_contact_emails   = list(string)
    escalation_webhook_url     = string
  })
  default = {
    enable_auto_budgets        = true
    budget_threshold_warning   = 80
    budget_threshold_critical  = 95
    auto_shutdown_threshold    = 110 # emergency shutdown
    enable_spend_limits        = false
    monthly_spend_limit        = 10000 # default $10k limit
    emergency_contact_emails   = []
    escalation_webhook_url     = ""
  }
}

# Resource governance policies
variable "resource_governance_rules" {
  description = "Rules for resource governance and cost optimization"
  type = object({
    max_vm_size                    = string
    allowed_vm_skus               = list(string)
    max_storage_size_gb           = number
    require_backup_tags           = bool
    auto_delete_orphaned_disks    = bool
    auto_shutdown_idle_vms        = bool
    idle_vm_cpu_threshold         = number # percentage
    idle_vm_days_threshold        = number
    enforce_resource_naming       = bool
    allowed_resource_locations    = list(string)
  })
  default = {
    max_vm_size                   = "Standard_D4s_v3"
    allowed_vm_skus              = [] # empty means all allowed
    max_storage_size_gb          = 1024
    require_backup_tags          = true
    auto_delete_orphaned_disks   = false
    auto_shutdown_idle_vms       = false
    idle_vm_cpu_threshold        = 5.0
    idle_vm_days_threshold       = 7
    enforce_resource_naming      = false
    allowed_resource_locations   = []
  }
}

# Compliance and audit configuration  
variable "compliance_settings" {
  description = "Compliance monitoring and audit configuration"
  type = object({
    enable_compliance_monitoring   = bool
    audit_log_retention_days      = number
    enable_cost_anomaly_detection = bool
    anomaly_detection_sensitivity = string # low, medium, high
    enable_forecast_alerts        = bool
    forecast_accuracy_threshold   = number # percentage
    compliance_report_frequency   = string # daily, weekly, monthly
    enable_policy_exemptions      = bool
    max_exemption_duration_days   = number
  })
  default = {
    enable_compliance_monitoring   = true
    audit_log_retention_days      = 90
    enable_cost_anomaly_detection = true
    anomaly_detection_sensitivity = "medium"
    enable_forecast_alerts        = true
    forecast_accuracy_threshold   = 85
    compliance_report_frequency   = "weekly"
    enable_policy_exemptions      = false
    max_exemption_duration_days   = 30
  }
}

# Cost center management
variable "cost_centers" {
  description = "Cost center definitions for allocation and reporting"
  type = map(object({
    name                = string
    description         = string
    owner_email         = string
    monthly_budget      = number
    alert_thresholds    = list(number) # percentage thresholds
    allowed_services    = list(string)
    restricted_locations = list(string)
    approval_required   = bool
    auto_shutdown_enabled = bool
  }))
  default = {}
  
  # Example cost center configuration:
  # "IT-001" = {
  #   name                = "IT Operations"
  #   description         = "IT infrastructure and operations"
  #   owner_email         = "it-ops@company.com"
  #   monthly_budget      = 5000
  #   alert_thresholds    = [50, 80, 95]
  #   allowed_services    = ["Microsoft.Compute", "Microsoft.Storage", "Microsoft.Network"]
  #   restricted_locations = ["eastasia", "southeastasia"] # restrict high-cost regions
  #   approval_required   = true
  #   auto_shutdown_enabled = true
  # }
}

# Multi-environment support
variable "environment" {
  description = "Environment name (dev, test, staging, prod)"
  type        = string
  default     = "dev"
  validation {
    condition     = contains(["dev", "test", "staging", "prod"], var.environment)
    error_message = "Environment must be one of: dev, test, staging, prod."
  }
}

variable "deploy_to_multiple_regions" {
  description = "Enable deployment to multiple Azure regions for high availability"
  type        = bool
  default     = false
}

variable "secondary_location" {
  description = "Secondary Azure region for disaster recovery"
  type        = string
  default     = "North Europe"
}

# Advanced cost governance features
variable "enable_cost_guardrails" {
  description = "Enable advanced cost guardrails and preventive controls"
  type        = bool
  default     = true
}

variable "cost_guardrails_config" {
  description = "Configuration for cost guardrails and preventive controls"
  type = object({
    max_daily_spend           = number
    max_weekly_spend          = number
    max_monthly_spend         = number
    enable_resource_quotas    = bool
    enable_service_limits     = bool
    emergency_brake_threshold = number # percentage of monthly budget
    auto_scale_limits         = object({
      max_vm_instances     = number
      max_storage_accounts = number
      max_app_service_plans = number
    })
  })
  default = {
    max_daily_spend           = 1000
    max_weekly_spend          = 5000
    max_monthly_spend         = 20000
    enable_resource_quotas    = true
    enable_service_limits     = true
    emergency_brake_threshold = 120 # 120% of monthly budget triggers emergency brake
    auto_scale_limits = {
      max_vm_instances     = 50
      max_storage_accounts = 20
      max_app_service_plans = 10
    }
  }
}

# Subscription-level governance
variable "subscription_governance" {
  description = "Per-subscription governance settings"
  type = map(object({
    subscription_id         = string
    governance_level       = string # strict, moderate, permissive
    custom_policies        = list(string)
    budget_limit           = number
    cost_center           = string
    environment           = string
    auto_tagging_rules    = map(string)
    exemptions            = list(string)
  }))
  default = {}
}

# Cost optimization automation
variable "cost_optimization_automation" {
  description = "Automated cost optimization settings"
  type = object({
    enable_rightsizing           = bool
    enable_idle_resource_cleanup = bool
    enable_reserved_instance_recommendations = bool
    enable_spot_instance_suggestions = bool
    automation_schedule          = string # cron expression
    dry_run_mode                = bool
    approval_workflow_enabled   = bool
    auto_apply_recommendations  = bool
    recommendation_confidence_threshold = number # 0-100
  })
  default = {
    enable_rightsizing           = true
    enable_idle_resource_cleanup = true
    enable_reserved_instance_recommendations = true
    enable_spot_instance_suggestions = true
    automation_schedule          = "0 2 * * *" # daily at 2 AM
    dry_run_mode                = true
    approval_workflow_enabled   = true
    auto_apply_recommendations  = false
    recommendation_confidence_threshold = 80
  }
}
