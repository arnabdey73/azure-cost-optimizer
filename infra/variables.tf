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
