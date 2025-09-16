# Enhanced Configuration for Azure Cost Optimizer - Phase 1
# src/config.py

import os
import json
import logging
from typing import List, Dict, Optional, Any
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)

@dataclass
class WebhookConfig:
    """Configuration for webhook notifications"""
    url: str
    type: str  # slack, teams, generic
    secret: Optional[str] = None
    channel: Optional[str] = None  # For Slack
    enabled: bool = True

@dataclass
class SecurityConfig:
    """Security and authentication configuration"""
    use_managed_identity: bool = True
    managed_identity_client_id: Optional[str] = None
    enable_private_endpoints: bool = False
    virtual_network_id: Optional[str] = None
    private_endpoint_subnet_id: Optional[str] = None
    allowed_ip_ranges: List[str] = field(default_factory=list)

@dataclass
class PolicyConfig:
    """Azure Policy configuration"""
    enable_azure_policy: bool = True
    required_tags: List[Dict[str, Any]] = field(default_factory=lambda: [
        {"tag_name": "Environment", "enforcement": "audit"},
        {"tag_name": "CostCenter", "enforcement": "audit"},
        {"tag_name": "Owner", "enforcement": "audit"}
    ])
    allowed_vm_sizes: List[str] = field(default_factory=lambda: [
        "Standard_B2s", "Standard_B2ms", "Standard_D2s_v3", "Standard_D4s_v3"
    ])

class EnhancedConfig:
    """
    Enhanced Configuration for Azure Cost Optimizer with Phase 1 features.
    Supports multi-subscription, automation, security, and governance configurations.
    """
    
    def __init__(self, config_file: Optional[str] = None):
        """
        Initialize configuration from environment variables and optional config file.
        
        Args:
            config_file: Optional JSON configuration file path
        """
        # Load base configuration from environment
        self._load_base_config()
        
        # Load enhanced Phase 1 configurations
        self._load_multi_subscription_config()
        self._load_automation_config()
        self._load_security_config()
        self._load_policy_config()
        self._load_notification_config()
        
        # Override with config file if provided
        if config_file and os.path.exists(config_file):
            self._load_config_file(config_file)
        
        # Load from Key Vault if available
        if self.key_vault_url:
            self._load_key_vault_config()
    
    def _load_base_config(self):
        """Load basic configuration from environment variables"""
        # Primary Azure configuration
        self.subscription_id = os.getenv("AZURE_SUBSCRIPTION_ID")
        self.client_id = os.getenv("AZURE_CLIENT_ID")
        self.tenant_id = os.getenv("AZURE_TENANT_ID")
        self.client_secret = os.getenv("AZURE_CLIENT_SECRET")
        
        # Key Vault and Log Analytics
        self.key_vault_url = os.getenv("AZURE_KEY_VAULT_URL")
        self.log_analytics_workspace_id = os.getenv("LOG_ANALYTICS_WORKSPACE_ID")
        
        # Basic optimization thresholds
        self.cpu_threshold = float(os.getenv("CPU_THRESHOLD", "5.0"))
        self.disk_age_threshold = int(os.getenv("DISK_AGE_THRESHOLD_DAYS", "30"))
        self.anomaly_percentage = float(os.getenv("ANOMALY_PERCENTAGE_THRESHOLD", "150"))
        
        # Date range and output
        self.start_date = os.getenv("START_DATE")
        self.end_date = os.getenv("END_DATE")
        self.output_path = os.getenv("OUTPUT_PATH", "artifacts/recommendations.json")
        
        # Environment and deployment
        self.environment = os.getenv("ENVIRONMENT", "dev")
    
    def _load_multi_subscription_config(self):
        """Load multi-subscription configuration"""
        # Target subscriptions for cost monitoring
        target_subs_env = os.getenv("TARGET_SUBSCRIPTIONS")
        if target_subs_env:
            try:
                self.target_subscriptions = json.loads(target_subs_env)
            except json.JSONDecodeError:
                # Fallback to comma-separated list
                self.target_subscriptions = [s.strip() for s in target_subs_env.split(",")]
        else:
            self.target_subscriptions = []
        
        # Management Group configuration
        self.management_group_id = os.getenv("MANAGEMENT_GROUP_ID", "")
        
        # Multi-subscription processing settings
        self.max_concurrent_subscriptions = int(os.getenv("MAX_CONCURRENT_SUBSCRIPTIONS", "10"))
        self.subscription_timeout = int(os.getenv("SUBSCRIPTION_TIMEOUT_SECONDS", "300"))
    
    def _load_automation_config(self):
        """Load automation and alerting configuration"""
        self.enable_automation = os.getenv("ENABLE_AUTOMATION", "false").lower() == "true"
        self.enable_real_time_alerts = os.getenv("ENABLE_REAL_TIME_ALERTS", "false").lower() == "true"
        
        # Cost thresholds for automation
        self.daily_cost_threshold = float(os.getenv("DAILY_COST_THRESHOLD", "1000"))
        self.monthly_budget_threshold = float(os.getenv("MONTHLY_BUDGET_THRESHOLD", "5000"))
        
        # Automation actions
        self.auto_shutdown_idle_vms = os.getenv("AUTO_SHUTDOWN_IDLE_VMS", "false").lower() == "true"
        self.auto_delete_orphaned_disks = os.getenv("AUTO_DELETE_ORPHANED_DISKS", "false").lower() == "true"
        self.auto_downsize_overprovisioned = os.getenv("AUTO_DOWNSIZE_OVERPROVISIONED", "false").lower() == "true"
        
        # Approval requirements
        self.require_approval_for_actions = os.getenv("REQUIRE_APPROVAL_FOR_ACTIONS", "true").lower() == "true"
        self.approval_timeout_hours = int(os.getenv("APPROVAL_TIMEOUT_HOURS", "24"))
    
    def _load_security_config(self):
        """Load security configuration"""
        self.security = SecurityConfig(
            use_managed_identity=os.getenv("USE_MANAGED_IDENTITY", "true").lower() == "true",
            managed_identity_client_id=os.getenv("MANAGED_IDENTITY_CLIENT_ID"),
            enable_private_endpoints=os.getenv("ENABLE_PRIVATE_ENDPOINTS", "false").lower() == "true",
            virtual_network_id=os.getenv("VIRTUAL_NETWORK_ID"),
            private_endpoint_subnet_id=os.getenv("PRIVATE_ENDPOINT_SUBNET_ID"),
            allowed_ip_ranges=os.getenv("ALLOWED_IP_RANGES", "").split(",") if os.getenv("ALLOWED_IP_RANGES") else []
        )
    
    def _load_policy_config(self):
        """Load Azure Policy configuration"""
        self.policy = PolicyConfig(
            enable_azure_policy=os.getenv("ENABLE_AZURE_POLICY", "true").lower() == "true"
        )
        
        # Load custom required tags if configured
        required_tags_env = os.getenv("REQUIRED_TAGS")
        if required_tags_env:
            try:
                self.policy.required_tags = json.loads(required_tags_env)
            except json.JSONDecodeError:
                logger.warning("Invalid REQUIRED_TAGS JSON, using defaults")
        
        # Load allowed VM sizes if configured
        vm_sizes_env = os.getenv("ALLOWED_VM_SIZES")
        if vm_sizes_env:
            self.policy.allowed_vm_sizes = [s.strip() for s in vm_sizes_env.split(",")]
    
    def _load_notification_config(self):
        """Load notification configuration"""
        self.webhooks: Dict[str, WebhookConfig] = {}
        
        # Load webhook configurations from environment variables
        webhook_configs_env = os.getenv("WEBHOOK_CONFIGS")
        if webhook_configs_env:
            try:
                webhook_data = json.loads(webhook_configs_env)
                for name, config in webhook_data.items():
                    self.webhooks[name] = WebhookConfig(**config)
            except json.JSONDecodeError:
                logger.warning("Invalid WEBHOOK_CONFIGS JSON")
        
        # Individual webhook configurations (for backward compatibility)
        slack_webhook = os.getenv("SLACK_WEBHOOK_URL")
        if slack_webhook:
            self.webhooks["slack"] = WebhookConfig(
                url=slack_webhook,
                type="slack",
                channel=os.getenv("SLACK_CHANNEL"),
                secret=os.getenv("SLACK_WEBHOOK_SECRET")
            )
        
        teams_webhook = os.getenv("TEAMS_WEBHOOK_URL")
        if teams_webhook:
            self.webhooks["teams"] = WebhookConfig(
                url=teams_webhook,
                type="teams",
                secret=os.getenv("TEAMS_WEBHOOK_SECRET")
            )
        
        # Notification routing and thresholds
        self.notification_severity_threshold = os.getenv("NOTIFICATION_SEVERITY_THRESHOLD", "medium")
        self.notification_rate_limit = int(os.getenv("NOTIFICATION_RATE_LIMIT_PER_HOUR", "10"))
    
    def _load_config_file(self, config_file: str):
        """Load configuration from JSON file"""
        try:
            with open(config_file, 'r') as f:
                config_data = json.load(f)
            
            # Override environment variables with config file values
            for key, value in config_data.items():
                if hasattr(self, key):
                    setattr(self, key, value)
            
            logger.info(f"Loaded configuration from {config_file}")
            
        except Exception as e:
            logger.warning(f"Error loading config file {config_file}: {e}")
    
    def _load_key_vault_config(self):
        """Load configuration from Azure Key Vault"""
        try:
            from azure.identity import DefaultAzureCredential
            from azure.keyvault.secrets import SecretClient
            
            credential = DefaultAzureCredential()
            secret_client = SecretClient(vault_url=self.key_vault_url, credential=credential)
            
            # Load target subscriptions
            if not self.target_subscriptions:
                try:
                    target_subs_secret = secret_client.get_secret("target-subscriptions")
                    self.target_subscriptions = json.loads(target_subs_secret.value)
                    logger.info(f"Loaded {len(self.target_subscriptions)} target subscriptions from Key Vault")
                except Exception:
                    logger.debug("No target subscriptions found in Key Vault")
            
            # Load management group ID
            if not self.management_group_id:
                try:
                    mg_secret = secret_client.get_secret("management-group-id")
                    self.management_group_id = mg_secret.value
                    logger.info("Loaded management group ID from Key Vault")
                except Exception:
                    logger.debug("No management group ID found in Key Vault")
            
            # Load webhook configurations
            for webhook_name in ["slack", "teams"]:
                try:
                    webhook_secret = secret_client.get_secret(f"webhook-{webhook_name}-config")
                    webhook_data = json.loads(webhook_secret.value)
                    self.webhooks[webhook_name] = WebhookConfig(**webhook_data)
                    logger.info(f"Loaded {webhook_name} webhook config from Key Vault")
                except Exception:
                    logger.debug(f"No {webhook_name} webhook config found in Key Vault")
            
            # Load managed identity client ID
            if not self.security.managed_identity_client_id:
                try:
                    mi_secret = secret_client.get_secret("managed-identity-client-id")
                    self.security.managed_identity_client_id = mi_secret.value
                    logger.info("Loaded managed identity client ID from Key Vault")
                except Exception:
                    logger.debug("No managed identity client ID found in Key Vault")
                    
        except Exception as e:
            logger.warning(f"Error loading configuration from Key Vault: {e}")
    
    def get_webhook_configs_dict(self) -> Dict[str, Dict[str, Any]]:
        """Get webhook configurations as dictionary for NotificationManager"""
        webhook_dict = {}
        for name, config in self.webhooks.items():
            if config.enabled:
                webhook_dict[name] = {
                    "url": config.url,
                    "type": config.type,
                    "secret": config.secret,
                    "channel": config.channel
                }
        return webhook_dict
    
    def validate_configuration(self) -> List[str]:
        """Validate configuration and return list of warnings/errors"""
        issues = []
        
        # Required configurations
        if not self.subscription_id and not self.target_subscriptions:
            issues.append("No subscription ID or target subscriptions configured")
        
        # Multi-subscription validation
        if len(self.target_subscriptions) > 100:
            issues.append("Too many target subscriptions (max 100)")
        
        # Automation validation
        if self.enable_automation and not any([
            self.auto_shutdown_idle_vms,
            self.auto_delete_orphaned_disks,
            self.auto_downsize_overprovisioned
        ]):
            issues.append("Automation enabled but no automated actions configured")
        
        # Security validation
        if self.security.enable_private_endpoints:
            if not self.security.virtual_network_id:
                issues.append("Private endpoints enabled but no virtual network configured")
            if not self.security.private_endpoint_subnet_id:
                issues.append("Private endpoints enabled but no subnet configured")
        
        # Notification validation
        if self.enable_real_time_alerts and not self.webhooks:
            issues.append("Real-time alerts enabled but no webhook endpoints configured")
        
        return issues
    
    def as_dict(self) -> Dict[str, Any]:
        """Return configuration as dictionary for logging or debugging"""
        config_dict = {
            # Basic configuration
            "subscription_id": self.subscription_id,
            "environment": self.environment,
            "target_subscriptions_count": len(self.target_subscriptions),
            "management_group_id": self.management_group_id,
            
            # Thresholds
            "cpu_threshold": self.cpu_threshold,
            "disk_age_threshold": self.disk_age_threshold,
            "anomaly_percentage": self.anomaly_percentage,
            
            # Features
            "enable_automation": self.enable_automation,
            "enable_real_time_alerts": self.enable_real_time_alerts,
            "enable_azure_policy": self.policy.enable_azure_policy,
            "use_managed_identity": self.security.use_managed_identity,
            "enable_private_endpoints": self.security.enable_private_endpoints,
            
            # Webhook endpoints (without secrets)
            "webhook_endpoints": list(self.webhooks.keys()),
            
            # Validation
            "configuration_issues": self.validate_configuration()
        }
        
        return config_dict

# Maintain backward compatibility
Config = EnhancedConfig
