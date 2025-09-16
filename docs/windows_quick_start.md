# Quick Start Guide for Windows Users

This guide helps you get Azure Cost Optimizer Phase 1 running on Windows quickly.

## Prerequisites

### 1. Install Required Software

Download and install these tools (if not already installed):

- **Azure CLI**: [Download from Microsoft](https://aka.ms/installazurecliwindows)
- **Terraform**: [Download from HashiCorp](https://www.terraform.io/downloads.html)
- **Python 3.8+**: [Download from Python.org](https://www.python.org/downloads/)
- **Git**: [Download from Git-SCM](https://git-scm.com/download/win)

### 2. Setup Azure Authentication

Open PowerShell or Command Prompt and authenticate with Azure:

```bash
az login
```

Follow the prompts to sign in to your Azure account.

## Quick Installation Options

### Option 1: PowerShell Script (Recommended)

Use the PowerShell script for full functionality:

```powershell
# Navigate to project directory
cd "C:\path\to\azure-cost-optimizer"

# Run deployment script
.\scripts\deploy_phase1.ps1 -SubscriptionId "your-subscription-id" -ResourceGroup "rg-cost-optimizer"

# Or with custom settings
.\scripts\deploy_phase1.ps1 -SubscriptionId "your-sub-id" -ResourceGroup "rg-cost-optimizer" -Location "westus2" -Mode "prod"
```

### Option 2: Batch Script (Simple)

Use the batch script for basic deployment:

```cmd
# Navigate to project directory
cd "C:\path\to\azure-cost-optimizer"

# Run deployment script
scripts\deploy_phase1.bat "your-subscription-id" "rg-cost-optimizer"

# Or with custom settings
scripts\deploy_phase1.bat "your-subscription-id" "rg-cost-optimizer" "westus2" "prod"
```

### Option 3: Manual Installation

If you prefer manual control:

```powershell
# 1. Set Azure subscription
az account set --subscription "your-subscription-id"

# 2. Create resource group
az group create --name "rg-cost-optimizer" --location "eastus"

# 3. Setup Python environment
python -m venv venv
venv\Scripts\Activate.ps1
pip install --upgrade pip
pip install -r requirements.txt

# 4. Deploy infrastructure
cd infra
terraform init
terraform plan -out=tfplan
terraform apply tfplan
cd ..

# 5. Create configuration
copy docs\config.example.json config.dev.json
# Edit config.dev.json with your settings

# 6. Test installation
python -m src.enhanced_optimizer --help
```

## Running Your First Analysis

After installation, run your first cost analysis:

```powershell
# Activate Python environment (if not already active)
venv\Scripts\Activate.ps1

# Run cost analysis
python -m src.enhanced_optimizer

# Or with specific config
$env:COST_OPTIMIZER_CONFIG_FILE="config.dev.json"
python -m src.enhanced_optimizer
```

## Configuration

### Basic Configuration File

Create or edit `config.dev.json`:

```json
{
  "subscription_id": "your-subscription-id",
  "target_subscriptions": ["your-subscription-id"],
  "anomaly_percentage": 150,
  "cpu_threshold": 5.0,
  "automation": {
    "enable_automation": false,
    "dry_run_mode": true
  }
}
```

### Add Slack Notifications

To receive notifications in Slack:

```json
{
  "webhooks": [
    {
      "name": "slack-alerts",
      "url": "https://hooks.slack.com/services/YOUR/SLACK/WEBHOOK",
      "type": "slack"
    }
  ]
}
```

### Add Teams Notifications

To receive notifications in Microsoft Teams:

```json
{
  "webhooks": [
    {
      "name": "teams-alerts", 
      "url": "https://your-tenant.webhook.office.com/webhookb2/YOUR-TEAMS-WEBHOOK",
      "type": "teams"
    }
  ]
}
```

## Common Commands

### Environment Management

```powershell
# Activate Python environment
venv\Scripts\Activate.ps1

# Deactivate Python environment
deactivate

# Update dependencies
pip install --upgrade -r requirements.txt
```

### Running Analysis

```powershell
# Basic analysis
python -m src.enhanced_optimizer

# Analysis with custom config
python -m src.enhanced_optimizer --config config.prod.json

# Dry run mode (no actual changes)
python -m src.enhanced_optimizer --dry-run

# Verbose output
python -m src.enhanced_optimizer --verbose
```

### Infrastructure Management

```powershell
# Check Terraform state
cd infra
terraform show

# View Terraform outputs  
terraform output

# Update infrastructure
terraform plan
terraform apply

# Destroy infrastructure (careful!)
terraform destroy
```

## Troubleshooting

### Common Issues

#### Python Environment Issues

```powershell
# If venv activation fails
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser

# If packages fail to install
python -m pip install --upgrade pip setuptools wheel
pip install -r requirements.txt
```

#### Azure Authentication Issues

```bash
# Check current authentication
az account show

# Re-authenticate
az login --use-device-code

# Set correct subscription
az account set --subscription "your-subscription-id"
```

#### Terraform Issues

```bash
# Refresh Terraform state
terraform refresh

# Reinitialize if needed
rm -rf .terraform/
terraform init

# Check for syntax errors
terraform validate
```

### Log Files

Check these files for detailed error information:

- `cost_optimizer.log` - Application logs
- `terraform.tfstate` - Infrastructure state
- `deployment-summary-*.md` - Deployment results

## Next Steps

1. **Review Results**: Check the generated reports in your project directory
2. **Setup Monitoring**: Configure regular runs using Windows Task Scheduler
3. **Customize Policies**: Modify the Azure policies in `infra/azure_policies.tf`
4. **Scale Up**: Add more subscriptions to `target_subscriptions` in your config
5. **Automate**: Enable automation features after testing in dry-run mode

## Getting Help

- **Documentation**: See `docs\phase1_implementation_guide.md` for detailed information
- **Configuration**: Review `config.example.json` for all available options
- **Issues**: Check the troubleshooting section in the implementation guide
- **Logs**: Enable verbose logging for detailed troubleshooting

## Security Notes for Windows

- Always run PowerShell scripts from trusted sources
- Keep your Azure credentials secure and never commit them to version control
- Use Azure Key Vault for production secrets
- Enable Windows Defender and keep it updated
- Consider using Windows Subsystem for Linux (WSL) for better compatibility with Linux-based tools