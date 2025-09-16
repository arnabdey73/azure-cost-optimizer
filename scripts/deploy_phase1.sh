#!/bin/bash

# Azure Cost Optimizer Phase 1 Deployment Script
# This script automates the complete deployment of Phase 1 features

set -e  # Exit on any error

# Color codes for output
RED='\\033[0;31m'
GREEN='\\033[0;32m'
YELLOW='\\033[1;33m'
BLUE='\\033[0;34m'
NC='\\033[0m' # No Color

# Logging functions
log_info() {
    echo -e "${BLUE}[INFO]${NC} $1"
}

log_success() {
    echo -e "${GREEN}[SUCCESS]${NC} $1"
}

log_warning() {
    echo -e "${YELLOW}[WARNING]${NC} $1"
}

log_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# Configuration variables
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"
DEPLOYMENT_MODE="dev"  # dev, test, or prod
RESOURCE_GROUP=""
LOCATION="eastus"
SUBSCRIPTION_ID=""
SKIP_INFRASTRUCTURE=false
SKIP_VALIDATION=false

# Function to display usage
show_usage() {
    echo "Usage: $0 [OPTIONS]"
    echo ""
    echo "Options:"
    echo "  -s, --subscription-id ID    Azure subscription ID (required)"
    echo "  -g, --resource-group NAME   Resource group name (required)"
    echo "  -l, --location LOCATION     Azure region (default: eastus)"
    echo "  -m, --mode MODE            Deployment mode: dev, test, prod (default: dev)"
    echo "  --skip-infra               Skip infrastructure deployment"
    echo "  --skip-validation          Skip pre-deployment validation"
    echo "  -h, --help                 Show this help message"
    echo ""
    echo "Examples:"
    echo "  $0 -s \"subscription-id\" -g \"rg-cost-optimizer\" -m prod"
    echo "  $0 -s \"subscription-id\" -g \"rg-cost-optimizer\" --skip-infra"
}

# Parse command line arguments
parse_args() {
    while [[ $# -gt 0 ]]; do
        case $1 in
            -s|--subscription-id)
                SUBSCRIPTION_ID="$2"
                shift 2
                ;;
            -g|--resource-group)
                RESOURCE_GROUP="$2"
                shift 2
                ;;
            -l|--location)
                LOCATION="$2"
                shift 2
                ;;
            -m|--mode)
                DEPLOYMENT_MODE="$2"
                shift 2
                ;;
            --skip-infra)
                SKIP_INFRASTRUCTURE=true
                shift
                ;;
            --skip-validation)
                SKIP_VALIDATION=true
                shift
                ;;
            -h|--help)
                show_usage
                exit 0
                ;;
            *)
                log_error "Unknown option: $1"
                show_usage
                exit 1
                ;;
        esac
    done

    # Validate required parameters
    if [[ -z "$SUBSCRIPTION_ID" ]]; then
        log_error "Subscription ID is required"
        show_usage
        exit 1
    fi

    if [[ -z "$RESOURCE_GROUP" ]]; then
        log_error "Resource group name is required"
        show_usage
        exit 1
    fi

    # Validate deployment mode
    if [[ "$DEPLOYMENT_MODE" != "dev" && "$DEPLOYMENT_MODE" != "test" && "$DEPLOYMENT_MODE" != "prod" ]]; then
        log_error "Invalid deployment mode. Must be: dev, test, or prod"
        exit 1
    fi
}

# Check prerequisites
check_prerequisites() {
    log_info "Checking prerequisites..."

    # Check if Azure CLI is installed and authenticated
    if ! command -v az &> /dev/null; then
        log_error "Azure CLI is not installed. Please install it first."
        exit 1
    fi

    # Check Azure CLI authentication
    if ! az account show &> /dev/null; then
        log_error "Azure CLI is not authenticated. Please run 'az login' first."
        exit 1
    fi

    # Check if Terraform is installed
    if ! command -v terraform &> /dev/null; then
        log_error "Terraform is not installed. Please install it first."
        exit 1
    fi

    # Check if Python is installed
    if ! command -v python3 &> /dev/null && ! command -v python &> /dev/null; then
        log_error "Python is not installed. Please install Python 3.8 or later."
        exit 1
    fi

    # Check Python version
    PYTHON_CMD="python3"
    if ! command -v python3 &> /dev/null; then
        PYTHON_CMD="python"
    fi

    PYTHON_VERSION=$($PYTHON_CMD --version 2>&1 | grep -oE '[0-9]+\\.[0-9]+')
    if [[ $(echo "$PYTHON_VERSION >= 3.8" | bc -l 2>/dev/null || echo "0") != "1" ]]; then
        log_error "Python 3.8 or later is required. Current version: $PYTHON_VERSION"
        exit 1
    fi

    log_success "Prerequisites check completed"
}

# Set Azure subscription
set_azure_subscription() {
    log_info "Setting Azure subscription to $SUBSCRIPTION_ID..."
    
    az account set --subscription "$SUBSCRIPTION_ID" || {
        log_error "Failed to set Azure subscription"
        exit 1
    }
    
    # Verify subscription is set correctly
    CURRENT_SUB=$(az account show --query id --output tsv)
    if [[ "$CURRENT_SUB" != "$SUBSCRIPTION_ID" ]]; then
        log_error "Failed to verify subscription setting"
        exit 1
    fi
    
    log_success "Azure subscription set successfully"
}

# Create resource group if it doesn't exist
create_resource_group() {
    log_info "Creating resource group $RESOURCE_GROUP in $LOCATION..."
    
    # Check if resource group already exists
    if az group show --name "$RESOURCE_GROUP" &> /dev/null; then
        log_warning "Resource group $RESOURCE_GROUP already exists"
        return
    fi
    
    az group create \\
        --name "$RESOURCE_GROUP" \\
        --location "$LOCATION" || {
        log_error "Failed to create resource group"
        exit 1
    }
    
    log_success "Resource group created successfully"
}

# Validate Azure permissions
validate_permissions() {
    if [[ "$SKIP_VALIDATION" == true ]]; then
        log_warning "Skipping permission validation"
        return
    fi

    log_info "Validating Azure permissions..."

    # Check subscription-level permissions
    local required_actions=(
        "Microsoft.CostManagement/*/read"
        "Microsoft.Resources/*/read"
        "Microsoft.Compute/*/read"
        "Microsoft.Insights/*/read"
    )

    for action in "${required_actions[@]}"; do
        if ! az role assignment list \\
            --assignee "$(az account show --query user.name --output tsv)" \\
            --scope "/subscriptions/$SUBSCRIPTION_ID" \\
            --query "[?contains(roleDefinitionName, 'Reader') || contains(roleDefinitionName, 'Contributor') || contains(roleDefinitionName, 'Owner')]" \\
            --output tsv &> /dev/null; then
            log_warning "Cannot verify permission for action: $action"
        fi
    done

    log_success "Permission validation completed"
}

# Setup Python environment
setup_python_environment() {
    log_info "Setting up Python environment..."

    cd "$PROJECT_ROOT"

    # Create virtual environment if it doesn't exist
    if [[ ! -d "venv" ]]; then
        log_info "Creating Python virtual environment..."
        $PYTHON_CMD -m venv venv || {
            log_error "Failed to create virtual environment"
            exit 1
        }
    fi

    # Activate virtual environment
    source venv/bin/activate || source venv/Scripts/activate || {
        log_error "Failed to activate virtual environment"
        exit 1
    }

    # Upgrade pip
    log_info "Upgrading pip..."
    python -m pip install --upgrade pip

    # Install dependencies
    log_info "Installing Python dependencies..."
    pip install -r requirements.txt || {
        log_error "Failed to install Python dependencies"
        exit 1
    }

    log_success "Python environment setup completed"
}

# Deploy infrastructure using Terraform
deploy_infrastructure() {
    if [[ "$SKIP_INFRASTRUCTURE" == true ]]; then
        log_warning "Skipping infrastructure deployment"
        return
    fi

    log_info "Deploying infrastructure with Terraform..."

    cd "$PROJECT_ROOT/infra"

    # Initialize Terraform
    log_info "Initializing Terraform..."
    terraform init || {
        log_error "Terraform initialization failed"
        exit 1
    }

    # Create terraform.tfvars file based on deployment mode
    log_info "Creating Terraform variables file..."
    cat > terraform.tfvars << EOF
# Basic Configuration
subscription_id = "$SUBSCRIPTION_ID"
location = "$LOCATION"
resource_group_name = "$RESOURCE_GROUP"
environment = "$DEPLOYMENT_MODE"

# Deployment Mode Specific Settings
enable_function_app = $([ "$DEPLOYMENT_MODE" != "dev" ] && echo "true" || echo "false")
enable_logic_app = $([ "$DEPLOYMENT_MODE" == "prod" ] && echo "true" || echo "false")
enable_budget_alerts = $([ "$DEPLOYMENT_MODE" != "dev" ] && echo "true" || echo "false")

# Security Settings
enable_private_endpoints = $([ "$DEPLOYMENT_MODE" == "prod" ] && echo "true" || echo "false")
enable_managed_identity = true
key_vault_name = "kv-costopt-$DEPLOYMENT_MODE"

# Policy Settings  
enable_azure_policy = $([ "$DEPLOYMENT_MODE" != "dev" ] && echo "true" || echo "false")
required_tags = ["CostCenter", "Environment", "Owner"]
EOF

    # Terraform plan
    log_info "Creating Terraform execution plan..."
    terraform plan -out=tfplan || {
        log_error "Terraform planning failed"
        exit 1
    }

    # Terraform apply
    log_info "Applying Terraform configuration..."
    terraform apply tfplan || {
        log_error "Terraform deployment failed"
        exit 1
    }

    # Save outputs
    log_info "Saving Terraform outputs..."
    terraform output -json > "../terraform-outputs.json"

    cd "$PROJECT_ROOT"
    log_success "Infrastructure deployment completed"
}

# Configure application settings
configure_application() {
    log_info "Configuring application settings..."

    cd "$PROJECT_ROOT"

    # Create configuration file based on deployment mode
    local config_file="config.$DEPLOYMENT_MODE.json"
    
    log_info "Creating configuration file: $config_file"
    
    # Read Terraform outputs if available
    local key_vault_url=""
    local function_app_name=""
    
    if [[ -f "terraform-outputs.json" ]]; then
        key_vault_url=$(jq -r '.key_vault_url.value // ""' terraform-outputs.json)
        function_app_name=$(jq -r '.function_app_name.value // ""' terraform-outputs.json)
    fi

    # Create base configuration
    cat > "$config_file" << EOF
{
  "subscription_id": "$SUBSCRIPTION_ID",
  "target_subscriptions": ["$SUBSCRIPTION_ID"],
  "anomaly_percentage": $([ "$DEPLOYMENT_MODE" == "prod" ] && echo "120" || echo "150"),
  "cpu_threshold": 5.0,
  "max_concurrent_subscriptions": $([ "$DEPLOYMENT_MODE" == "prod" ] && echo "5" || echo "3"),
  "key_vault_url": "$key_vault_url",
  
  "security": {
    "use_managed_identity": $([ "$DEPLOYMENT_MODE" != "dev" ] && echo "true" || echo "false"),
    "enable_private_endpoints": $([ "$DEPLOYMENT_MODE" == "prod" ] && echo "true" || echo "false"),
    "require_https": true,
    "enable_rbac": true
  },
  
  "policy": {
    "enable_azure_policy": $([ "$DEPLOYMENT_MODE" != "dev" ] && echo "true" || echo "false"),
    "required_tags": ["CostCenter", "Environment", "Owner"],
    "enforce_resource_naming": $([ "$DEPLOYMENT_MODE" == "prod" ] && echo "true" || echo "false")
  },
  
  "automation": {
    "enable_automation": false,
    "auto_shutdown_idle_vms": false,
    "auto_delete_orphaned_disks": false,
    "approval_required": true,
    "dry_run_mode": $([ "$DEPLOYMENT_MODE" != "prod" ] && echo "true" || echo "false")
  },
  
  "webhooks": [],
  "notifications": {
    "enable_email": false,
    "email_recipients": [],
    "enable_sms": false,
    "sms_numbers": []
  }
}
EOF

    # Set environment variables
    export COST_OPTIMIZER_CONFIG_FILE="$config_file"
    export AZURE_SUBSCRIPTION_ID="$SUBSCRIPTION_ID"

    log_success "Application configuration completed"
}

# Validate deployment
validate_deployment() {
    if [[ "$SKIP_VALIDATION" == true ]]; then
        log_warning "Skipping deployment validation"
        return
    fi

    log_info "Validating deployment..."

    cd "$PROJECT_ROOT"

    # Activate virtual environment
    source venv/bin/activate || source venv/Scripts/activate

    # Test configuration loading
    log_info "Testing configuration loading..."
    python -c "
from src.config import EnhancedConfig
config = EnhancedConfig.from_file('config.$DEPLOYMENT_MODE.json')
issues = config.validate_configuration()
if issues:
    print('Configuration issues:', issues)
    exit(1)
print('Configuration validation passed')
" || {
        log_error "Configuration validation failed"
        exit 1
    }

    # Test Azure client initialization
    log_info "Testing Azure client initialization..."
    python -c "
from src.enhanced_azure_client import EnhancedAzureCostClient
try:
    client = EnhancedAzureCostClient(primary_subscription_id='$SUBSCRIPTION_ID')
    subscriptions = client.list_accessible_subscriptions()
    print(f'Successfully connected to Azure. Found {len(subscriptions)} accessible subscriptions.')
except Exception as e:
    print(f'Azure client initialization failed: {e}')
    exit(1)
" || {
        log_error "Azure client validation failed"
        exit 1
    }

    # Test basic cost analysis (dry run)
    log_info "Testing basic cost analysis..."
    python -c "
from src.enhanced_optimizer import EnhancedCostOptimizer
from src.config import EnhancedConfig
import asyncio

async def test_analysis():
    try:
        config = EnhancedConfig.from_file('config.$DEPLOYMENT_MODE.json')
        optimizer = EnhancedCostOptimizer(config)
        # Just test initialization, don't run full analysis
        print('Cost optimizer initialization successful')
        return True
    except Exception as e:
        print(f'Cost optimizer test failed: {e}')
        return False

result = asyncio.run(test_analysis())
exit(0 if result else 1)
" || {
        log_error "Cost optimizer validation failed"
        exit 1
    }

    log_success "Deployment validation completed"
}

# Generate deployment summary
generate_summary() {
    log_info "Generating deployment summary..."

    local summary_file="deployment-summary-$(date +%Y%m%d-%H%M%S).md"
    
    cat > "$summary_file" << EOF
# Azure Cost Optimizer Phase 1 Deployment Summary

**Deployment Date:** $(date)
**Deployment Mode:** $DEPLOYMENT_MODE
**Subscription ID:** $SUBSCRIPTION_ID
**Resource Group:** $RESOURCE_GROUP
**Location:** $LOCATION

## Deployment Status

✅ Prerequisites validated
✅ Azure subscription configured  
✅ Resource group created/verified
✅ Python environment setup
$([ "$SKIP_INFRASTRUCTURE" == true ] && echo "⏭️ Infrastructure deployment skipped" || echo "✅ Infrastructure deployed")
✅ Application configured
$([ "$SKIP_VALIDATION" == true ] && echo "⏭️ Deployment validation skipped" || echo "✅ Deployment validated")

## Configuration Files

- **Main Config:** \`config.$DEPLOYMENT_MODE.json\`
- **Terraform Outputs:** \`terraform-outputs.json\`
- **Python Environment:** \`venv/\`

## Next Steps

1. **Configure Webhooks:** Add Slack/Teams webhook URLs to the configuration file
2. **Set Target Subscriptions:** Update target_subscriptions in the config for multi-subscription analysis  
3. **Run Initial Analysis:** Execute \`python -m src.enhanced_optimizer\` to run your first cost analysis
4. **Setup Monitoring:** Configure alerts and dashboards for ongoing monitoring
5. **Schedule Regular Runs:** Setup cron jobs or Azure Functions for automated analysis

## Useful Commands

\`\`\`bash
# Activate Python environment
source venv/bin/activate  # Linux/Mac
# or
venv\\Scripts\\activate  # Windows

# Run cost analysis
python -m src.enhanced_optimizer

# Run with custom config
COST_OPTIMIZER_CONFIG_FILE="config.$DEPLOYMENT_MODE.json" python -m src.enhanced_optimizer

# Check configuration
python -c "from src.config import EnhancedConfig; config = EnhancedConfig(); print('Config OK' if not config.validate_configuration() else 'Config has issues')"
\`\`\`

## Support

- **Documentation:** See \`docs/phase1_implementation_guide.md\`  
- **Configuration:** Review \`config.$DEPLOYMENT_MODE.json\` for customization options
- **Logs:** Check \`cost_optimizer.log\` for runtime information
- **Infrastructure:** Use \`terraform output\` in \`infra/\` directory to view deployed resources

EOF

    log_success "Deployment summary saved to: $summary_file"
}

# Main deployment function
main() {
    log_info "Starting Azure Cost Optimizer Phase 1 deployment..."
    log_info "Deployment mode: $DEPLOYMENT_MODE"
    log_info "Target subscription: $SUBSCRIPTION_ID"
    log_info "Resource group: $RESOURCE_GROUP"
    log_info "Location: $LOCATION"

    # Execute deployment steps
    check_prerequisites
    set_azure_subscription
    create_resource_group
    validate_permissions
    setup_python_environment
    deploy_infrastructure
    configure_application
    validate_deployment
    generate_summary

    log_success "🎉 Azure Cost Optimizer Phase 1 deployment completed successfully!"
    log_info ""
    log_info "Next steps:"
    log_info "1. Review the deployment summary for configuration details"
    log_info "2. Configure webhook URLs in your config file if needed"
    log_info "3. Run your first cost analysis: python -m src.enhanced_optimizer"
    log_info ""
    log_info "For detailed usage instructions, see docs/phase1_implementation_guide.md"
}

# Script entry point
if [[ "${BASH_SOURCE[0]}" == "${0}" ]]; then
    parse_args "$@"
    main
fi