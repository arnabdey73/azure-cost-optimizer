# Azure Cost Optimizer Phase 1 Deployment Script (PowerShell)
# This script automates the complete deployment of Phase 1 features on Windows

param(
    [Parameter(Mandatory=$true)]
    [string]$SubscriptionId,
    
    [Parameter(Mandatory=$true)]
    [string]$ResourceGroup,
    
    [Parameter(Mandatory=$false)]
    [string]$Location = "eastus",
    
    [Parameter(Mandatory=$false)]
    [ValidateSet("dev", "test", "prod")]
    [string]$Mode = "dev",
    
    [Parameter(Mandatory=$false)]
    [switch]$SkipInfrastructure,
    
    [Parameter(Mandatory=$false)]
    [switch]$SkipValidation,
    
    [Parameter(Mandatory=$false)]
    [switch]$Help
)

# Color functions for output
function Write-InfoLog {
    param([string]$Message)
    Write-Host "[INFO] $Message" -ForegroundColor Blue
}

function Write-SuccessLog {
    param([string]$Message)
    Write-Host "[SUCCESS] $Message" -ForegroundColor Green
}

function Write-WarningLog {
    param([string]$Message)
    Write-Host "[WARNING] $Message" -ForegroundColor Yellow
}

function Write-ErrorLog {
    param([string]$Message)
    Write-Host "[ERROR] $Message" -ForegroundColor Red
}

# Show usage information
function Show-Usage {
    Write-Host "Azure Cost Optimizer Phase 1 Deployment Script"
    Write-Host ""
    Write-Host "Usage: .\\deploy_phase1.ps1 -SubscriptionId <ID> -ResourceGroup <NAME> [OPTIONS]"
    Write-Host ""
    Write-Host "Parameters:"
    Write-Host "  -SubscriptionId <ID>       Azure subscription ID (required)"
    Write-Host "  -ResourceGroup <NAME>      Resource group name (required)"
    Write-Host "  -Location <LOCATION>       Azure region (default: eastus)"
    Write-Host "  -Mode <MODE>              Deployment mode: dev, test, prod (default: dev)"
    Write-Host "  -SkipInfrastructure       Skip infrastructure deployment"
    Write-Host "  -SkipValidation           Skip pre-deployment validation"
    Write-Host "  -Help                     Show this help message"
    Write-Host ""
    Write-Host "Examples:"
    Write-Host "  .\\deploy_phase1.ps1 -SubscriptionId 'sub-id' -ResourceGroup 'rg-cost-optimizer' -Mode prod"
    Write-Host "  .\\deploy_phase1.ps1 -SubscriptionId 'sub-id' -ResourceGroup 'rg-cost-optimizer' -SkipInfrastructure"
}

# Check if help was requested
if ($Help) {
    Show-Usage
    exit 0
}

# Script variables
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$ProjectRoot = Split-Path -Parent $ScriptDir
$ErrorActionPreference = "Stop"

Write-InfoLog "Starting Azure Cost Optimizer Phase 1 deployment..."
Write-InfoLog "Deployment mode: $Mode"
Write-InfoLog "Target subscription: $SubscriptionId"
Write-InfoLog "Resource group: $ResourceGroup"
Write-InfoLog "Location: $Location"

# Check prerequisites
function Test-Prerequisites {
    Write-InfoLog "Checking prerequisites..."

    # Check if Azure CLI is installed
    try {
        $null = Get-Command az -ErrorAction Stop
    } catch {
        Write-ErrorLog "Azure CLI is not installed. Please install it first."
        exit 1
    }

    # Check Azure CLI authentication
    try {
        $null = az account show 2>$null
        if ($LASTEXITCODE -ne 0) {
            throw "Not authenticated"
        }
    } catch {
        Write-ErrorLog "Azure CLI is not authenticated. Please run 'az login' first."
        exit 1
    }

    # Check if Terraform is installed
    try {
        $null = Get-Command terraform -ErrorAction Stop
    } catch {
        Write-ErrorLog "Terraform is not installed. Please install it first."
        exit 1
    }

    # Check if Python is installed
    $pythonCmd = $null
    try {
        $pythonCmd = Get-Command python -ErrorAction Stop
    } catch {
        try {
            $pythonCmd = Get-Command python3 -ErrorAction Stop
        } catch {
            Write-ErrorLog "Python is not installed. Please install Python 3.8 or later."
            exit 1
        }
    }

    # Check Python version
    $pythonVersion = & $pythonCmd.Source --version
    $versionMatch = [regex]::Match($pythonVersion, "(\d+)\.(\d+)")
    if ($versionMatch.Success) {
        $major = [int]$versionMatch.Groups[1].Value
        $minor = [int]$versionMatch.Groups[2].Value
        if ($major -lt 3 -or ($major -eq 3 -and $minor -lt 8)) {
            Write-ErrorLog "Python 3.8 or later is required. Current version: $pythonVersion"
            exit 1
        }
    }

    Write-SuccessLog "Prerequisites check completed"
    return $pythonCmd.Source
}

# Set Azure subscription
function Set-AzureSubscription {
    Write-InfoLog "Setting Azure subscription to $SubscriptionId..."
    
    try {
        az account set --subscription $SubscriptionId
        if ($LASTEXITCODE -ne 0) {
            throw "Failed to set subscription"
        }
    } catch {
        Write-ErrorLog "Failed to set Azure subscription"
        exit 1
    }
    
    # Verify subscription is set correctly
    $currentSub = az account show --query id --output tsv
    if ($currentSub -ne $SubscriptionId) {
        Write-ErrorLog "Failed to verify subscription setting"
        exit 1
    }
    
    Write-SuccessLog "Azure subscription set successfully"
}

# Create resource group if it doesn't exist
function New-ResourceGroupIfNotExists {
    Write-InfoLog "Creating resource group $ResourceGroup in $Location..."
    
    # Check if resource group already exists
    $existing = az group show --name $ResourceGroup 2>$null
    if ($LASTEXITCODE -eq 0) {
        Write-WarningLog "Resource group $ResourceGroup already exists"
        return
    }
    
    try {
        az group create --name $ResourceGroup --location $Location
        if ($LASTEXITCODE -ne 0) {
            throw "Failed to create resource group"
        }
    } catch {
        Write-ErrorLog "Failed to create resource group"
        exit 1
    }
    
    Write-SuccessLog "Resource group created successfully"
}

# Setup Python environment
function Initialize-PythonEnvironment {
    param([string]$PythonCommand)
    
    Write-InfoLog "Setting up Python environment..."

    Push-Location $ProjectRoot
    
    try {
        # Create virtual environment if it doesn't exist
        if (!(Test-Path "venv")) {
            Write-InfoLog "Creating Python virtual environment..."
            & $PythonCommand -m venv venv
            if ($LASTEXITCODE -ne 0) {
                throw "Failed to create virtual environment"
            }
        }

        # Activate virtual environment
        $activateScript = "venv\\Scripts\\Activate.ps1"
        if (Test-Path $activateScript) {
            & $activateScript
        } else {
            Write-ErrorLog "Failed to find activation script: $activateScript"
            exit 1
        }

        # Upgrade pip
        Write-InfoLog "Upgrading pip..."
        python -m pip install --upgrade pip
        if ($LASTEXITCODE -ne 0) {
            throw "Failed to upgrade pip"
        }

        # Install dependencies
        Write-InfoLog "Installing Python dependencies..."
        pip install -r requirements.txt
        if ($LASTEXITCODE -ne 0) {
            throw "Failed to install Python dependencies"
        }

        Write-SuccessLog "Python environment setup completed"
    }
    catch {
        Write-ErrorLog "Python environment setup failed: $_"
        exit 1
    }
    finally {
        Pop-Location
    }
}

# Deploy infrastructure using Terraform
function Deploy-Infrastructure {
    if ($SkipInfrastructure) {
        Write-WarningLog "Skipping infrastructure deployment"
        return
    }

    Write-InfoLog "Deploying infrastructure with Terraform..."

    Push-Location "$ProjectRoot\\infra"
    
    try {
        # Initialize Terraform
        Write-InfoLog "Initializing Terraform..."
        terraform init
        if ($LASTEXITCODE -ne 0) {
            throw "Terraform initialization failed"
        }

        # Create terraform.tfvars file based on deployment mode
        Write-InfoLog "Creating Terraform variables file..."
        $enableFunctionApp = if ($Mode -ne "dev") { "true" } else { "false" }
        $enableLogicApp = if ($Mode -eq "prod") { "true" } else { "false" }
        $enableBudgetAlerts = if ($Mode -ne "dev") { "true" } else { "false" }
        $enablePrivateEndpoints = if ($Mode -eq "prod") { "true" } else { "false" }
        $enableAzurePolicy = if ($Mode -ne "dev") { "true" } else { "false" }

        $tfvarsContent = @"
# Basic Configuration
subscription_id = "$SubscriptionId"
location = "$Location"
resource_group_name = "$ResourceGroup"
environment = "$Mode"

# Deployment Mode Specific Settings
enable_function_app = $enableFunctionApp
enable_logic_app = $enableLogicApp
enable_budget_alerts = $enableBudgetAlerts

# Security Settings
enable_private_endpoints = $enablePrivateEndpoints
enable_managed_identity = true
key_vault_name = "kv-costopt-$Mode"

# Policy Settings  
enable_azure_policy = $enableAzurePolicy
required_tags = ["CostCenter", "Environment", "Owner"]
"@

        Set-Content -Path "terraform.tfvars" -Value $tfvarsContent

        # Terraform plan
        Write-InfoLog "Creating Terraform execution plan..."
        terraform plan -out=tfplan
        if ($LASTEXITCODE -ne 0) {
            throw "Terraform planning failed"
        }

        # Terraform apply
        Write-InfoLog "Applying Terraform configuration..."
        terraform apply tfplan
        if ($LASTEXITCODE -ne 0) {
            throw "Terraform deployment failed"
        }

        # Save outputs
        Write-InfoLog "Saving Terraform outputs..."
        terraform output -json | Out-File -FilePath "..\\terraform-outputs.json"

        Write-SuccessLog "Infrastructure deployment completed"
    }
    catch {
        Write-ErrorLog "Infrastructure deployment failed: $_"
        exit 1
    }
    finally {
        Pop-Location
    }
}

# Configure application settings
function Set-ApplicationConfiguration {
    Write-InfoLog "Configuring application settings..."

    Push-Location $ProjectRoot
    
    try {
        # Create configuration file based on deployment mode
        $configFile = "config.$Mode.json"
        
        Write-InfoLog "Creating configuration file: $configFile"
        
        # Read Terraform outputs if available
        $keyVaultUrl = ""
        $functionAppName = ""
        
        if (Test-Path "terraform-outputs.json") {
            $terraformOutputs = Get-Content "terraform-outputs.json" | ConvertFrom-Json
            if ($terraformOutputs.key_vault_url) {
                $keyVaultUrl = $terraformOutputs.key_vault_url.value
            }
            if ($terraformOutputs.function_app_name) {
                $functionAppName = $terraformOutputs.function_app_name.value
            }
        }

        # Create base configuration
        $anomalyPercentage = if ($Mode -eq "prod") { 120 } else { 150 }
        $maxConcurrentSubs = if ($Mode -eq "prod") { 5 } else { 3 }
        $useManagedIdentity = if ($Mode -ne "dev") { "true" } else { "false" }
        $enablePrivateEndpoints = if ($Mode -eq "prod") { "true" } else { "false" }
        $enableAzurePolicy = if ($Mode -ne "dev") { "true" } else { "false" }
        $enforceResourceNaming = if ($Mode -eq "prod") { "true" } else { "false" }
        $dryRunMode = if ($Mode -ne "prod") { "true" } else { "false" }

        $configContent = @"
{
  "subscription_id": "$SubscriptionId",
  "target_subscriptions": ["$SubscriptionId"],
  "anomaly_percentage": $anomalyPercentage,
  "cpu_threshold": 5.0,
  "max_concurrent_subscriptions": $maxConcurrentSubs,
  "key_vault_url": "$keyVaultUrl",
  
  "security": {
    "use_managed_identity": $useManagedIdentity,
    "enable_private_endpoints": $enablePrivateEndpoints,
    "require_https": true,
    "enable_rbac": true
  },
  
  "policy": {
    "enable_azure_policy": $enableAzurePolicy,
    "required_tags": ["CostCenter", "Environment", "Owner"],
    "enforce_resource_naming": $enforceResourceNaming
  },
  
  "automation": {
    "enable_automation": false,
    "auto_shutdown_idle_vms": false,
    "auto_delete_orphaned_disks": false,
    "approval_required": true,
    "dry_run_mode": $dryRunMode
  },
  
  "webhooks": [],
  "notifications": {
    "enable_email": false,
    "email_recipients": [],
    "enable_sms": false,
    "sms_numbers": []
  }
}
"@

        Set-Content -Path $configFile -Value $configContent

        # Set environment variables
        $env:COST_OPTIMIZER_CONFIG_FILE = $configFile
        $env:AZURE_SUBSCRIPTION_ID = $SubscriptionId

        Write-SuccessLog "Application configuration completed"
    }
    catch {
        Write-ErrorLog "Application configuration failed: $_"
        exit 1
    }
    finally {
        Pop-Location
    }
}

# Validate deployment
function Test-Deployment {
    if ($SkipValidation) {
        Write-WarningLog "Skipping deployment validation"
        return
    }

    Write-InfoLog "Validating deployment..."

    Push-Location $ProjectRoot
    
    try {
        # Activate virtual environment
        & "venv\\Scripts\\Activate.ps1"

        # Test configuration loading
        Write-InfoLog "Testing configuration loading..."
        $configTest = @"
from src.config import EnhancedConfig
config = EnhancedConfig.from_file('config.$Mode.json')
issues = config.validate_configuration()
if issues:
    print('Configuration issues:', issues)
    exit(1)
print('Configuration validation passed')
"@

        $configTest | python
        if ($LASTEXITCODE -ne 0) {
            throw "Configuration validation failed"
        }

        # Test Azure client initialization
        Write-InfoLog "Testing Azure client initialization..."
        $clientTest = @"
from src.enhanced_azure_client import EnhancedAzureCostClient
try:
    client = EnhancedAzureCostClient(primary_subscription_id='$SubscriptionId')
    subscriptions = client.list_accessible_subscriptions()
    print(f'Successfully connected to Azure. Found {len(subscriptions)} accessible subscriptions.')
except Exception as e:
    print(f'Azure client initialization failed: {e}')
    exit(1)
"@

        $clientTest | python
        if ($LASTEXITCODE -ne 0) {
            throw "Azure client validation failed"
        }

        # Test basic cost analysis (dry run)
        Write-InfoLog "Testing basic cost analysis..."
        $optimizerTest = @"
from src.enhanced_optimizer import EnhancedCostOptimizer
from src.config import EnhancedConfig
import asyncio

async def test_analysis():
    try:
        config = EnhancedConfig.from_file('config.$Mode.json')
        optimizer = EnhancedCostOptimizer(config)
        # Just test initialization, don't run full analysis
        print('Cost optimizer initialization successful')
        return True
    except Exception as e:
        print(f'Cost optimizer test failed: {e}')
        return False

result = asyncio.run(test_analysis())
exit(0 if result else 1)
"@

        $optimizerTest | python
        if ($LASTEXITCODE -ne 0) {
            throw "Cost optimizer validation failed"
        }

        Write-SuccessLog "Deployment validation completed"
    }
    catch {
        Write-ErrorLog "Deployment validation failed: $_"
        exit 1
    }
    finally {
        Pop-Location
    }
}

# Generate deployment summary
function New-DeploymentSummary {
    Write-InfoLog "Generating deployment summary..."

    $timestamp = Get-Date -Format "yyyyMMdd-HHmmss"
    $summaryFile = "deployment-summary-$timestamp.md"
    
    $currentDate = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
    $infraStatus = if ($SkipInfrastructure) { "⏭️ Infrastructure deployment skipped" } else { "✅ Infrastructure deployed" }
    $validationStatus = if ($SkipValidation) { "⏭️ Deployment validation skipped" } else { "✅ Deployment validated" }

    $summaryContent = @"
# Azure Cost Optimizer Phase 1 Deployment Summary

**Deployment Date:** $currentDate
**Deployment Mode:** $Mode
**Subscription ID:** $SubscriptionId
**Resource Group:** $ResourceGroup
**Location:** $Location

## Deployment Status

✅ Prerequisites validated
✅ Azure subscription configured  
✅ Resource group created/verified
✅ Python environment setup
$infraStatus
✅ Application configured
$validationStatus

## Configuration Files

- **Main Config:** ``config.$Mode.json``
- **Terraform Outputs:** ``terraform-outputs.json``
- **Python Environment:** ``venv\``

## Next Steps

1. **Configure Webhooks:** Add Slack/Teams webhook URLs to the configuration file
2. **Set Target Subscriptions:** Update target_subscriptions in the config for multi-subscription analysis  
3. **Run Initial Analysis:** Execute ``python -m src.enhanced_optimizer`` to run your first cost analysis
4. **Setup Monitoring:** Configure alerts and dashboards for ongoing monitoring
5. **Schedule Regular Runs:** Setup scheduled tasks or Azure Functions for automated analysis

## Useful Commands

````powershell
# Activate Python environment
venv\Scripts\Activate.ps1

# Run cost analysis
python -m src.enhanced_optimizer

# Run with custom config
`$env:COST_OPTIMIZER_CONFIG_FILE="config.$Mode.json"; python -m src.enhanced_optimizer

# Check configuration
python -c "from src.config import EnhancedConfig; config = EnhancedConfig(); print('Config OK' if not config.validate_configuration() else 'Config has issues')"
````

## Support

- **Documentation:** See ``docs\phase1_implementation_guide.md``  
- **Configuration:** Review ``config.$Mode.json`` for customization options
- **Logs:** Check ``cost_optimizer.log`` for runtime information
- **Infrastructure:** Use ``terraform output`` in ``infra\`` directory to view deployed resources

"@

    Set-Content -Path $summaryFile -Value $summaryContent
    Write-SuccessLog "Deployment summary saved to: $summaryFile"
}

# Main deployment function
function Invoke-MainDeployment {
    try {
        # Execute deployment steps
        $pythonCmd = Test-Prerequisites
        Set-AzureSubscription
        New-ResourceGroupIfNotExists
        Initialize-PythonEnvironment -PythonCommand $pythonCmd
        Deploy-Infrastructure
        Set-ApplicationConfiguration
        Test-Deployment
        New-DeploymentSummary

        Write-SuccessLog "🎉 Azure Cost Optimizer Phase 1 deployment completed successfully!"
        Write-Host ""
        Write-InfoLog "Next steps:"
        Write-InfoLog "1. Review the deployment summary for configuration details"
        Write-InfoLog "2. Configure webhook URLs in your config file if needed"
        Write-InfoLog "3. Run your first cost analysis: python -m src.enhanced_optimizer"
        Write-Host ""
        Write-InfoLog "For detailed usage instructions, see docs\phase1_implementation_guide.md"
    }
    catch {
        Write-ErrorLog "Deployment failed: $_"
        exit 1
    }
}

# Execute main deployment
Invoke-MainDeployment