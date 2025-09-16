@echo off
REM Azure Cost Optimizer Phase 1 Deployment Script (Batch)
REM Simple deployment script for Windows users

setlocal enabledelayedexpansion

REM Check if parameters are provided
if "%~1"=="" (
    echo Usage: deploy_phase1.bat ^<subscription_id^> ^<resource_group^> [location] [mode]
    echo.
    echo Parameters:
    echo   subscription_id  - Your Azure subscription ID
    echo   resource_group   - Resource group name to create/use
    echo   location         - Azure region ^(default: eastus^)
    echo   mode            - Deployment mode: dev, test, prod ^(default: dev^)
    echo.
    echo Examples:
    echo   deploy_phase1.bat "your-sub-id" "rg-cost-optimizer"
    echo   deploy_phase1.bat "your-sub-id" "rg-cost-optimizer" "westus2" "prod"
    exit /b 1
)

REM Set parameters
set SUBSCRIPTION_ID=%~1
set RESOURCE_GROUP=%~2
set LOCATION=%~3
set MODE=%~4

REM Set defaults
if "%LOCATION%"=="" set LOCATION=eastus
if "%MODE%"=="" set MODE=dev

echo [INFO] Starting Azure Cost Optimizer Phase 1 deployment...
echo [INFO] Subscription: %SUBSCRIPTION_ID%
echo [INFO] Resource Group: %RESOURCE_GROUP%
echo [INFO] Location: %LOCATION%
echo [INFO] Mode: %MODE%
echo.

REM Check prerequisites
echo [INFO] Checking prerequisites...

REM Check Azure CLI
az --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Azure CLI is not installed. Please install it first.
    exit /b 1
)

REM Check authentication
az account show >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Azure CLI is not authenticated. Please run 'az login' first.
    exit /b 1
)

REM Check Terraform
terraform version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Terraform is not installed. Please install it first.
    exit /b 1
)

REM Check Python
python --version >nul 2>&1
if errorlevel 1 (
    python3 --version >nul 2>&1
    if errorlevel 1 (
        echo [ERROR] Python is not installed. Please install Python 3.8 or later.
        exit /b 1
    )
    set PYTHON_CMD=python3
) else (
    set PYTHON_CMD=python
)

echo [SUCCESS] Prerequisites check completed

REM Set Azure subscription
echo [INFO] Setting Azure subscription...
az account set --subscription "%SUBSCRIPTION_ID%"
if errorlevel 1 (
    echo [ERROR] Failed to set Azure subscription
    exit /b 1
)
echo [SUCCESS] Azure subscription set

REM Create resource group
echo [INFO] Creating resource group...
az group show --name "%RESOURCE_GROUP%" >nul 2>&1
if errorlevel 1 (
    az group create --name "%RESOURCE_GROUP%" --location "%LOCATION%"
    if errorlevel 1 (
        echo [ERROR] Failed to create resource group
        exit /b 1
    )
    echo [SUCCESS] Resource group created
) else (
    echo [WARNING] Resource group already exists
)

REM Setup Python environment
echo [INFO] Setting up Python environment...
if not exist "venv" (
    echo [INFO] Creating Python virtual environment...
    %PYTHON_CMD% -m venv venv
    if errorlevel 1 (
        echo [ERROR] Failed to create virtual environment
        exit /b 1
    )
)

REM Activate virtual environment
call venv\Scripts\activate.bat
if errorlevel 1 (
    echo [ERROR] Failed to activate virtual environment
    exit /b 1
)

REM Install dependencies
echo [INFO] Installing Python dependencies...
python -m pip install --upgrade pip
if errorlevel 1 (
    echo [ERROR] Failed to upgrade pip
    exit /b 1
)

pip install -r requirements.txt
if errorlevel 1 (
    echo [ERROR] Failed to install Python dependencies
    exit /b 1
)

echo [SUCCESS] Python environment setup completed

REM Deploy infrastructure
echo [INFO] Deploying infrastructure with Terraform...
pushd infra

REM Initialize Terraform
echo [INFO] Initializing Terraform...
terraform init
if errorlevel 1 (
    echo [ERROR] Terraform initialization failed
    popd
    exit /b 1
)

REM Create terraform.tfvars
echo [INFO] Creating Terraform variables...
(
echo subscription_id = "%SUBSCRIPTION_ID%"
echo location = "%LOCATION%"
echo resource_group_name = "%RESOURCE_GROUP%"
echo environment = "%MODE%"
echo enable_function_app = false
echo enable_logic_app = false
echo enable_budget_alerts = false
echo enable_private_endpoints = false
echo enable_managed_identity = true
echo enable_azure_policy = false
echo required_tags = ["CostCenter", "Environment", "Owner"]
) > terraform.tfvars

REM Terraform plan and apply
echo [INFO] Planning Terraform deployment...
terraform plan -out=tfplan
if errorlevel 1 (
    echo [ERROR] Terraform planning failed
    popd
    exit /b 1
)

echo [INFO] Applying Terraform configuration...
terraform apply tfplan
if errorlevel 1 (
    echo [ERROR] Terraform deployment failed
    popd
    exit /b 1
)

REM Save outputs
terraform output -json > ..\terraform-outputs.json

popd
echo [SUCCESS] Infrastructure deployment completed

REM Create configuration
echo [INFO] Creating application configuration...
(
echo {
echo   "subscription_id": "%SUBSCRIPTION_ID%",
echo   "target_subscriptions": ["%SUBSCRIPTION_ID%"],
echo   "anomaly_percentage": 150,
echo   "cpu_threshold": 5.0,
echo   "max_concurrent_subscriptions": 3,
echo   "security": {
echo     "use_managed_identity": false,
echo     "enable_private_endpoints": false,
echo     "require_https": true,
echo     "enable_rbac": false
echo   },
echo   "policy": {
echo     "enable_azure_policy": false,
echo     "required_tags": ["CostCenter", "Environment", "Owner"],
echo     "enforce_resource_naming": false
echo   },
echo   "automation": {
echo     "enable_automation": false,
echo     "auto_shutdown_idle_vms": false,
echo     "auto_delete_orphaned_disks": false,
echo     "approval_required": true,
echo     "dry_run_mode": true
echo   },
echo   "webhooks": [],
echo   "notifications": {
echo     "enable_email": false,
echo     "email_recipients": [],
echo     "enable_sms": false,
echo     "sms_numbers": []
echo   }
echo }
) > config.%MODE%.json

echo [SUCCESS] Application configuration completed

REM Basic validation
echo [INFO] Running basic validation...
%PYTHON_CMD% -c "from src.config import EnhancedConfig; config = EnhancedConfig.from_file('config.%MODE%.json'); issues = config.validate_configuration(); print('Validation passed' if not issues else 'Config issues: ' + str(issues))"
if errorlevel 1 (
    echo [WARNING] Configuration validation had issues
) else (
    echo [SUCCESS] Configuration validation passed
)

REM Generate summary
echo [INFO] Generating deployment summary...
set TIMESTAMP=%date:~-4,4%%date:~-10,2%%date:~-7,2%-%time:~0,2%%time:~3,2%
set TIMESTAMP=%TIMESTAMP: =0%

(
echo # Azure Cost Optimizer Phase 1 Deployment Summary
echo.
echo **Deployment Date:** %date% %time%
echo **Deployment Mode:** %MODE%
echo **Subscription ID:** %SUBSCRIPTION_ID%
echo **Resource Group:** %RESOURCE_GROUP%
echo **Location:** %LOCATION%
echo.
echo ## Status: COMPLETED
echo.
echo ## Next Steps:
echo.
echo 1. Configure webhooks in config.%MODE%.json if needed
echo 2. Run first analysis: python -m src.enhanced_optimizer
echo 3. Review logs in cost_optimizer.log
echo.
echo ## Commands:
echo.
echo ```batch
echo REM Activate environment
echo call venv\Scripts\activate.bat
echo.
echo REM Run analysis
echo python -m src.enhanced_optimizer
echo ```
) > deployment-summary-%TIMESTAMP%.md

echo.
echo [SUCCESS] ============================================
echo [SUCCESS] Azure Cost Optimizer Phase 1 deployment completed!
echo [SUCCESS] ============================================
echo.
echo [INFO] Next steps:
echo [INFO] 1. Review deployment-summary-%TIMESTAMP%.md
echo [INFO] 2. Configure webhooks in config.%MODE%.json if needed
echo [INFO] 3. Run: python -m src.enhanced_optimizer
echo.
echo [INFO] For help: see docs\phase1_implementation_guide.md

pause