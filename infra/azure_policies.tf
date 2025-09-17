# Azure Policy Definitions for Cost Governance
# This file contains policy definitions and assignments for cost optimization and governance

# Data source for Management Group (if specified)
data "azurerm_management_group" "main" {
  count = var.management_group_id != "" ? 1 : 0
  name  = var.management_group_id
}

# Custom Policy Definition: Require Cost Center Tag
resource "azurerm_policy_definition" "require_cost_center_tag" {
  count           = var.enable_azure_policy ? 1 : 0
  name            = "require-cost-center-tag"
  policy_type     = "Custom"
  mode            = "Indexed"
  display_name    = "Require Cost Center Tag"
  description     = "Requires resources to have a Cost Center tag for proper cost allocation"
  management_group_id = var.management_group_id != "" ? var.management_group_id : null

  policy_rule = jsonencode({
    if = {
      allOf = [
        {
          field  = "type"
          in     = [
            "Microsoft.Compute/virtualMachines",
            "Microsoft.Storage/storageAccounts",
            "Microsoft.Web/sites",
            "Microsoft.Sql/servers",
            "Microsoft.DocumentDB/databaseAccounts"
          ]
        }
      ]
    }
    then = {
      effect = "audit"
      details = {
        type = "Microsoft.Resources/tags"
        name = "CostCenter"
      }
    }
  })

  parameters = jsonencode({
    costCenterTagName = {
      type = "String"
      metadata = {
        displayName = "Cost Center Tag Name"
        description = "Name of the Cost Center tag"
      }
      defaultValue = "CostCenter"
    }
  })
}

# Custom Policy Definition: VM Size Restrictions
resource "azurerm_policy_definition" "vm_size_restrictions" {
  count           = var.enable_azure_policy ? 1 : 0
  name            = "vm-size-restrictions"
  policy_type     = "Custom"
  mode            = "Indexed"
  display_name    = "VM Size Restrictions for Cost Control"
  description     = "Restricts VM sizes to approved SKUs to control costs"
  management_group_id = var.management_group_id != "" ? var.management_group_id : null

  policy_rule = jsonencode({
    if = {
      allOf = [
        {
          field = "type"
          equals = "Microsoft.Compute/virtualMachines"
        },
        {
          not = {
            field = "Microsoft.Compute/virtualMachines/sku.name"
            in = "[parameters('allowedVMSizes')]"
          }
        }
      ]
    }
    then = {
      effect = "deny"
    }
  })

  parameters = jsonencode({
    allowedVMSizes = {
      type = "Array"
      metadata = {
        displayName = "Allowed VM Sizes"
        description = "List of allowed VM sizes for cost control"
      }
      defaultValue = [
        "Standard_B2s",
        "Standard_B2ms",
        "Standard_D2s_v3",
        "Standard_D4s_v3"
      ]
    }
  })
}

# Custom Policy Definition: Unused Disk Detection
resource "azurerm_policy_definition" "unused_disk_detection" {
  count           = var.enable_azure_policy ? 1 : 0
  name            = "unused-disk-detection"
  policy_type     = "Custom"
  mode            = "Indexed"
  display_name    = "Detect Unused Managed Disks"
  description     = "Identifies unattached managed disks for cost optimization"
  management_group_id = var.management_group_id != "" ? var.management_group_id : null

  policy_rule = jsonencode({
    if = {
      allOf = [
        {
          field = "type"
          equals = "Microsoft.Compute/disks"
        },
        {
          field = "Microsoft.Compute/disks/diskState"
          equals = "Unattached"
        }
      ]
    }
    then = {
      effect = "auditIfNotExists"
      details = {
        type = "Microsoft.Insights/diagnosticSettings"
        existenceCondition = {
          field = "Microsoft.Insights/diagnosticSettings/logs[*].category"
          contains = "UnusedDisk"
        }
      }
    }
  })
}

# Policy Assignment: Cost Center Tag Requirement
resource "azurerm_subscription_policy_assignment" "require_cost_center_tag" {
  count                = var.enable_azure_policy ? 1 : 0
  name                 = "require-cost-center-tag"
  policy_definition_id = azurerm_policy_definition.require_cost_center_tag[0].id
  subscription_id      = var.subscription_id
  display_name         = "Require Cost Center Tag"
  description          = "Ensures all resources have proper cost allocation tags"
  
  parameters = jsonencode({
    costCenterTagName = {
      value = "CostCenter"
    }
  })
}

# Policy Assignment: VM Size Restrictions
resource "azurerm_subscription_policy_assignment" "vm_size_restrictions" {
  count                = var.enable_azure_policy ? 1 : 0
  name                 = "vm-size-restrictions"
  policy_definition_id = azurerm_policy_definition.vm_size_restrictions[0].id
  subscription_id      = var.subscription_id
  display_name         = "VM Size Restrictions"
  description          = "Controls VM sizes for cost optimization"
  
  parameters = jsonencode({
    allowedVMSizes = {
      value = [
        "Standard_B2s",
        "Standard_B2ms",
        "Standard_D2s_v3",
        "Standard_D4s_v3",
        "Standard_D8s_v3"
      ]
    }
  })
}

# Management Group Policy Assignments (if Management Group is specified)
resource "azurerm_management_group_policy_assignment" "mg_cost_center_tag" {
  count                = var.enable_azure_policy && var.management_group_id != "" ? 1 : 0
  name                 = "mg-require-cost-center-tag"
  policy_definition_id = azurerm_policy_definition.require_cost_center_tag[0].id
  management_group_id  = var.management_group_id
  display_name         = "Management Group - Require Cost Center Tag"
  description          = "Organization-wide cost center tag requirement"
  
  parameters = jsonencode({
    costCenterTagName = {
      value = "CostCenter"
    }
  })
}

resource "azurerm_management_group_policy_assignment" "mg_vm_size_restrictions" {
  count                = var.enable_azure_policy && var.management_group_id != "" ? 1 : 0
  name                 = "mg-vm-size-restrictions"
  policy_definition_id = azurerm_policy_definition.vm_size_restrictions[0].id
  management_group_id  = var.management_group_id
  display_name         = "Management Group - VM Size Restrictions"
  description          = "Organization-wide VM size cost controls"
  
  parameters = jsonencode({
    allowedVMSizes = {
      value = [
        "Standard_B2s",
        "Standard_B2ms",
        "Standard_D2s_v3",
        "Standard_D4s_v3",
        "Standard_D8s_v3"
      ]
    }
  })
}

# Advanced Cost Governance Policies

# Policy Definition: Enforce Cost Center Allocation
resource "azurerm_policy_definition" "enforce_cost_allocation_tags" {
  count           = var.enable_azure_policy && var.enable_cost_guardrails ? 1 : 0
  name            = "enforce-cost-allocation-tags"
  policy_type     = "Custom"
  mode            = "Indexed"
  display_name    = "Enforce Cost Allocation Tags"
  description     = "Enforces that resources have proper tags for cost allocation and chargeback"
  management_group_id = var.management_group_id != "" ? var.management_group_id : null

  policy_rule = jsonencode({
    if = {
      allOf = [
        {
          field = "type"
          in = [
            "Microsoft.Compute/virtualMachines",
            "Microsoft.Storage/storageAccounts", 
            "Microsoft.Web/sites",
            "Microsoft.Sql/servers",
            "Microsoft.DocumentDB/databaseAccounts",
            "Microsoft.KeyVault/vaults",
            "Microsoft.Network/applicationGateways"
          ]
        }
      ]
    }
    then = {
      effect = "deny"
      details = {
        type = "Microsoft.Resources/tags"
        requiredTags = ["CostCenter", "Project", "Environment", "Owner"]
      }
    }
  })

  parameters = jsonencode({
    requiredTags = {
      type = "Array"
      metadata = {
        displayName = "Required Cost Allocation Tags"
        description = "List of tags required for cost allocation"
      }
      defaultValue = ["CostCenter", "Project", "Environment", "Owner"]
    }
  })
}

# Policy Definition: Prevent High-Cost Resource Deployment
resource "azurerm_policy_definition" "prevent_high_cost_resources" {
  count           = var.enable_azure_policy && var.enable_cost_guardrails ? 1 : 0
  name            = "prevent-high-cost-resources"
  policy_type     = "Custom"
  mode            = "Indexed"
  display_name    = "Prevent High-Cost Resource Deployment"
  description     = "Prevents deployment of resources that exceed cost thresholds"
  management_group_id = var.management_group_id != "" ? var.management_group_id : null

  policy_rule = jsonencode({
    if = {
      anyOf = [
        {
          allOf = [
            {
              field = "type"
              equals = "Microsoft.Compute/virtualMachines"
            },
            {
              field = "Microsoft.Compute/virtualMachines/hardwareProfile.vmSize"
              in = [
                "Standard_E64s_v3",
                "Standard_E64s_v4", 
                "Standard_M128s",
                "Standard_M128ms",
                "Standard_GS5"
              ]
            }
          ]
        },
        {
          allOf = [
            {
              field = "type"
              equals = "Microsoft.Storage/storageAccounts"
            },
            {
              field = "Microsoft.Storage/storageAccounts/sku.name"
              in = ["Premium_LRS", "Premium_ZRS"]
            }
          ]
        }
      ]
    }
    then = {
      effect = "deny"
    }
  })
}

# Policy Definition: Auto-Tag Resources with Cost Center
resource "azurerm_policy_definition" "auto_tag_cost_center" {
  count           = var.enable_azure_policy ? 1 : 0
  name            = "auto-tag-cost-center"
  policy_type     = "Custom"
  mode            = "Indexed"
  display_name    = "Auto-Tag Resources with Cost Center"
  description     = "Automatically tags resources with cost center based on resource group tags"
  management_group_id = var.management_group_id != "" ? var.management_group_id : null

  policy_rule = jsonencode({
    if = {
      allOf = [
        {
          field = "type"
          notEquals = "Microsoft.Resources/resourceGroups"
        },
        {
          field = "tags['CostCenter']"
          exists = "false"
        }
      ]
    }
    then = {
      effect = "modify"
      details = {
        roleDefinitionIds = [
          "/providers/microsoft.authorization/roleDefinitions/b24988ac-6180-42a0-ab88-20f7382dd24c"
        ]
        operations = [
          {
            operation = "addOrReplace"
            field = "tags['CostCenter']"
            value = "[resourceGroup().tags['CostCenter']]"
          }
        ]
      }
    }
  })
}

# Policy Definition: Enforce Resource Naming Convention for Cost Tracking
resource "azurerm_policy_definition" "enforce_cost_tracking_naming" {
  count           = var.enable_azure_policy && var.resource_governance_rules.enforce_resource_naming ? 1 : 0
  name            = "enforce-cost-tracking-naming"
  policy_type     = "Custom"
  mode            = "Indexed" 
  display_name    = "Enforce Resource Naming for Cost Tracking"
  description     = "Enforces naming conventions that include cost center information"
  management_group_id = var.management_group_id != "" ? var.management_group_id : null

  policy_rule = jsonencode({
    if = {
      anyOf = [
        {
          field = "type"
          equals = "Microsoft.Compute/virtualMachines"
        },
        {
          field = "type"
          equals = "Microsoft.Storage/storageAccounts"
        }
      ]
    }
    then = {
      effect = "deny"
      details = {
        type = "Microsoft.Resources/resourceNaming"
        pattern = "[concat(parameters('costCenterPrefix'), '-', field('name'))]"
      }
    }
  })

  parameters = jsonencode({
    costCenterPrefix = {
      type = "String"
      metadata = {
        displayName = "Cost Center Prefix"
        description = "Required cost center prefix for resource names"
      }
    }
  })
}

# Policy Assignment: Cost Allocation Tags (Subscription Level)
resource "azurerm_subscription_policy_assignment" "enforce_cost_allocation_tags" {
  count                = var.enable_azure_policy && var.enable_cost_guardrails ? length(var.target_subscriptions) : 0
  name                 = "enforce-cost-allocation-tags-${count.index}"
  subscription_id      = "/subscriptions/${var.target_subscriptions[count.index]}"
  policy_definition_id = azurerm_policy_definition.enforce_cost_allocation_tags[0].id
  display_name        = "Enforce Cost Allocation Tags"
  description         = "Enforces cost allocation tags for proper chargeback"

  parameters = jsonencode({
    requiredTags = {
      value = [for tag_config in var.required_tags : tag_config.tag_name]
    }
  })
}

# Policy Assignment: High-Cost Resource Prevention (Management Group Level)
resource "azurerm_management_group_policy_assignment" "prevent_high_cost_resources" {
  count                = var.enable_azure_policy && var.enable_cost_guardrails && var.management_group_id != "" ? 1 : 0
  name                 = "prevent-high-cost-resources"
  management_group_id  = var.management_group_id
  policy_definition_id = azurerm_policy_definition.prevent_high_cost_resources[0].id
  display_name        = "Prevent High-Cost Resource Deployment"
  description         = "Organization-wide prevention of high-cost resource deployment"
}