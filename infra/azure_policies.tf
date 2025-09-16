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