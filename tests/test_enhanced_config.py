# Unit Tests for Enhanced Configuration System
# tests/test_enhanced_config.py

import pytest
import os
import json
from unittest.mock import Mock, patch, mock_open
from pathlib import Path

from src.config import (
    EnhancedConfig, SecurityConfig, PolicyConfig, WebhookConfig, 
    NotificationConfig, AutomationConfig
)

class TestEnhancedConfig:
    """Test suite for Enhanced Configuration System."""
    
    @pytest.fixture
    def sample_config_dict(self):
        """Sample configuration dictionary for testing."""
        return {
            "subscription_id": "test-subscription-id",
            "target_subscriptions": ["sub1", "sub2", "sub3"],
            "management_group_id": "test-mg-id",
            "anomaly_percentage": 175,
            "cpu_threshold": 3.0,
            "max_concurrent_subscriptions": 5,
            "key_vault_url": "https://test-kv.vault.azure.net/",
            "security": {
                "use_managed_identity": True,
                "enable_private_endpoints": True,
                "require_https": True,
                "enable_rbac": True
            },
            "policy": {
                "enable_azure_policy": True,
                "required_tags": ["CostCenter", "Environment", "Owner"],
                "allowed_vm_sizes": ["Standard_B2s", "Standard_D2s_v3"],
                "enforce_resource_naming": True,
                "naming_pattern": "^[a-z0-9-]{3,24}$"
            },
            "webhooks": [
                {
                    "name": "slack-alerts",
                    "type": "slack", 
                    "url": "https://hooks.slack.com/services/test",
                    "enabled": True,
                    "alert_types": ["cost_anomaly", "idle_resource"]
                },
                {
                    "name": "teams-notifications",
                    "type": "teams",
                    "url": "https://outlook.office.com/webhook/test", 
                    "enabled": True,
                    "alert_types": ["cost_anomaly"]
                }
            ],
            "notifications": {
                "enable_email": True,
                "email_recipients": ["admin@example.com", "finance@example.com"],
                "enable_sms": False,
                "sms_numbers": []
            },
            "automation": {
                "enable_automation": True,
                "auto_shutdown_idle_vms": False,
                "auto_delete_orphaned_disks": False,
                "approval_required": True,
                "dry_run_mode": True
            }
        }
    
    @pytest.fixture
    def sample_env_vars(self):
        """Sample environment variables for testing."""
        return {
            "AZURE_SUBSCRIPTION_ID": "env-subscription-id",
            "AZURE_CLIENT_ID": "env-client-id",
            "AZURE_CLIENT_SECRET": "env-client-secret",
            "AZURE_TENANT_ID": "env-tenant-id",
            "COST_OPTIMIZER_CONFIG_FILE": "custom-config.json",
            "COST_OPTIMIZER_ANOMALY_PERCENTAGE": "200",
            "COST_OPTIMIZER_CPU_THRESHOLD": "2.5",
            "COST_OPTIMIZER_OUTPUT_PATH": "custom-output.json"
        }
    
    def test_enhanced_config_default_initialization(self):
        """Test default configuration initialization."""
        config = EnhancedConfig()
        
        # Test default values
        assert config.anomaly_percentage == 150
        assert config.cpu_threshold == 5.0
        assert config.max_concurrent_subscriptions == 3
        assert config.enable_automation is False
        assert config.auto_shutdown_idle_vms is False
        assert config.auto_delete_orphaned_disks is False
        assert config.output_path == "cost_optimization_results.json"
        
        # Test nested config objects
        assert isinstance(config.security, SecurityConfig)
        assert isinstance(config.policy, PolicyConfig)
        assert isinstance(config.notifications, NotificationConfig)
        assert isinstance(config.automation, AutomationConfig)
        
        # Test default security config
        assert config.security.use_managed_identity is False
        assert config.security.enable_private_endpoints is False
        assert config.security.require_https is True
        assert config.security.enable_rbac is True
        
        # Test default policy config
        assert config.policy.enable_azure_policy is True
        assert "CostCenter" in config.policy.required_tags
        assert "Environment" in config.policy.required_tags
        assert config.policy.enforce_resource_naming is False
    
    def test_enhanced_config_from_dict(self, sample_config_dict):
        """Test configuration creation from dictionary."""
        config = EnhancedConfig.from_dict(sample_config_dict)
        
        # Test main config values
        assert config.subscription_id == "test-subscription-id"
        assert config.target_subscriptions == ["sub1", "sub2", "sub3"]
        assert config.management_group_id == "test-mg-id"
        assert config.anomaly_percentage == 175
        assert config.cpu_threshold == 3.0
        assert config.max_concurrent_subscriptions == 5
        
        # Test security config
        assert config.security.use_managed_identity is True
        assert config.security.enable_private_endpoints is True
        
        # Test policy config
        assert config.policy.enable_azure_policy is True
        assert config.policy.required_tags == ["CostCenter", "Environment", "Owner"]
        assert config.policy.allowed_vm_sizes == ["Standard_B2s", "Standard_D2s_v3"]
        
        # Test webhooks
        assert len(config.webhooks) == 2
        assert config.webhooks[0].name == "slack-alerts"
        assert config.webhooks[0].type == "slack"
        assert config.webhooks[1].name == "teams-notifications"
        
        # Test automation config
        assert config.automation.enable_automation is True
        assert config.automation.approval_required is True
        assert config.automation.dry_run_mode is True
    
    def test_enhanced_config_from_file(self, sample_config_dict, tmp_path):
        """Test configuration loading from JSON file."""
        # Create temporary config file
        config_file = tmp_path / "test_config.json"
        with open(config_file, 'w') as f:
            json.dump(sample_config_dict, f)
        
        config = EnhancedConfig.from_file(str(config_file))
        
        assert config.subscription_id == "test-subscription-id"
        assert config.anomaly_percentage == 175
        assert len(config.target_subscriptions) == 3
    
    def test_enhanced_config_from_environment(self, sample_env_vars):
        """Test configuration loading from environment variables."""
        with patch.dict(os.environ, sample_env_vars):
            config = EnhancedConfig()
            
            assert config.subscription_id == "env-subscription-id"
            assert config.anomaly_percentage == 200  # From env var
            assert config.cpu_threshold == 2.5  # From env var
            assert config.output_path == "custom-output.json"  # From env var
    
    def test_enhanced_config_environment_override(self, sample_config_dict, sample_env_vars, tmp_path):
        """Test that environment variables override file configuration."""
        # Create config file
        config_file = tmp_path / "test_config.json"
        with open(config_file, 'w') as f:
            json.dump(sample_config_dict, f)
        
        # Set environment variables that should override file values
        with patch.dict(os.environ, sample_env_vars):
            config = EnhancedConfig.from_file(str(config_file))
            
            # Environment should override file values
            assert config.subscription_id == "env-subscription-id"  # From env
            assert config.anomaly_percentage == 200  # From env (file has 175)
            assert config.cpu_threshold == 2.5  # From env (file has 3.0)
            
            # File values should still be used for non-overridden settings
            assert config.target_subscriptions == ["sub1", "sub2", "sub3"]  # From file
            assert config.management_group_id == "test-mg-id"  # From file
    
    def test_enhanced_config_validation_success(self, sample_config_dict):
        """Test successful configuration validation."""
        config = EnhancedConfig.from_dict(sample_config_dict)
        issues = config.validate_configuration()
        
        # Should have no validation issues with valid config
        assert len(issues) == 0
    
    def test_enhanced_config_validation_failures(self):
        """Test configuration validation with invalid values."""
        # Test invalid anomaly percentage
        config = EnhancedConfig()
        config.anomaly_percentage = 50  # Invalid: < 100
        
        issues = config.validate_configuration()
        assert any("anomaly_percentage" in issue for issue in issues)
        
        # Test invalid CPU threshold
        config = EnhancedConfig()
        config.cpu_threshold = -5.0  # Invalid: negative
        
        issues = config.validate_configuration()
        assert any("cpu_threshold" in issue for issue in issues)
        
        # Test invalid max_concurrent_subscriptions
        config = EnhancedConfig()
        config.max_concurrent_subscriptions = 0  # Invalid: must be > 0
        
        issues = config.validate_configuration()
        assert any("max_concurrent_subscriptions" in issue for issue in issues)
    
    def test_enhanced_config_as_dict(self, sample_config_dict):
        """Test configuration serialization to dictionary."""
        config = EnhancedConfig.from_dict(sample_config_dict)
        result_dict = config.as_dict()
        
        # Test main values are preserved
        assert result_dict["subscription_id"] == "test-subscription-id"
        assert result_dict["anomaly_percentage"] == 175
        assert result_dict["target_subscriptions"] == ["sub1", "sub2", "sub3"]
        
        # Test nested objects are serialized
        assert "security" in result_dict
        assert result_dict["security"]["use_managed_identity"] is True
        
        assert "policy" in result_dict
        assert result_dict["policy"]["enable_azure_policy"] is True
        
        assert "webhooks" in result_dict
        assert len(result_dict["webhooks"]) == 2
    
    def test_enhanced_config_get_webhook_configs_dict(self, sample_config_dict):
        """Test webhook configuration extraction."""
        config = EnhancedConfig.from_dict(sample_config_dict)
        webhook_configs = config.get_webhook_configs_dict()
        
        assert len(webhook_configs) == 2
        assert "slack-alerts" in webhook_configs
        assert "teams-notifications" in webhook_configs
        
        slack_config = webhook_configs["slack-alerts"]
        assert slack_config["type"] == "slack"
        assert slack_config["url"] == "https://hooks.slack.com/services/test"
        assert slack_config["enabled"] is True
    
    def test_enhanced_config_missing_file_handling(self):
        """Test handling of missing configuration file."""
        # Should return default config when file doesn't exist
        config = EnhancedConfig.from_file("nonexistent_config.json")
        
        # Should still create valid default config
        assert config.anomaly_percentage == 150  # Default value
        assert config.cpu_threshold == 5.0  # Default value
    
    def test_enhanced_config_invalid_json_handling(self, tmp_path):
        """Test handling of invalid JSON in configuration file."""
        # Create file with invalid JSON
        config_file = tmp_path / "invalid_config.json"
        with open(config_file, 'w') as f:
            f.write('{"invalid": json content}')  # Invalid JSON
        
        # Should return default config when JSON is invalid
        config = EnhancedConfig.from_file(str(config_file))
        
        # Should still create valid default config
        assert config.anomaly_percentage == 150  # Default value
    
    @patch('src.config.SecretClient')
    def test_enhanced_config_key_vault_integration(self, mock_secret_client):
        """Test Key Vault integration for secrets."""
        # Mock Key Vault client
        mock_client_instance = Mock()
        mock_secret = Mock()
        mock_secret.value = "secret-webhook-url"
        mock_client_instance.get_secret.return_value = mock_secret
        mock_secret_client.return_value = mock_client_instance
        
        config = EnhancedConfig()
        config.key_vault_url = "https://test-kv.vault.azure.net/"
        
        # Test secret retrieval
        secrets = config.get_secrets_from_keyvault(["webhook-url"])
        
        assert "webhook-url" in secrets
        assert secrets["webhook-url"] == "secret-webhook-url"
        mock_client_instance.get_secret.assert_called_once_with("webhook-url")

class TestSecurityConfig:
    """Test suite for SecurityConfig data class."""
    
    def test_security_config_defaults(self):
        """Test SecurityConfig default values."""
        security = SecurityConfig()
        
        assert security.use_managed_identity is False
        assert security.enable_private_endpoints is False
        assert security.require_https is True
        assert security.enable_rbac is True
    
    def test_security_config_from_dict(self):
        """Test SecurityConfig creation from dictionary."""
        data = {
            "use_managed_identity": True,
            "enable_private_endpoints": True,
            "require_https": False,
            "enable_rbac": False
        }
        
        security = SecurityConfig.from_dict(data)
        
        assert security.use_managed_identity is True
        assert security.enable_private_endpoints is True
        assert security.require_https is False
        assert security.enable_rbac is False
    
    def test_security_config_as_dict(self):
        """Test SecurityConfig serialization."""
        security = SecurityConfig(
            use_managed_identity=True,
            enable_private_endpoints=True
        )
        
        result = security.as_dict()
        
        assert result["use_managed_identity"] is True
        assert result["enable_private_endpoints"] is True
        assert result["require_https"] is True  # Default value
        assert result["enable_rbac"] is True  # Default value

class TestPolicyConfig:
    """Test suite for PolicyConfig data class."""
    
    def test_policy_config_defaults(self):
        """Test PolicyConfig default values."""
        policy = PolicyConfig()
        
        assert policy.enable_azure_policy is True
        assert "CostCenter" in policy.required_tags
        assert "Environment" in policy.required_tags
        assert "Owner" in policy.required_tags
        assert policy.enforce_resource_naming is False
    
    def test_policy_config_from_dict(self):
        """Test PolicyConfig creation from dictionary."""
        data = {
            "enable_azure_policy": False,
            "required_tags": ["CustomTag1", "CustomTag2"],
            "allowed_vm_sizes": ["Standard_B1s", "Standard_B2s"],
            "enforce_resource_naming": True,
            "naming_pattern": "^custom-[a-z0-9-]+$"
        }
        
        policy = PolicyConfig.from_dict(data)
        
        assert policy.enable_azure_policy is False
        assert policy.required_tags == ["CustomTag1", "CustomTag2"]
        assert policy.allowed_vm_sizes == ["Standard_B1s", "Standard_B2s"]
        assert policy.enforce_resource_naming is True
        assert policy.naming_pattern == "^custom-[a-z0-9-]+$"
    
    def test_policy_config_as_dict(self):
        """Test PolicyConfig serialization."""
        policy = PolicyConfig(
            enable_azure_policy=False,
            required_tags=["Tag1", "Tag2"],
            allowed_vm_sizes=["Standard_B1s"]
        )
        
        result = policy.as_dict()
        
        assert result["enable_azure_policy"] is False
        assert result["required_tags"] == ["Tag1", "Tag2"]
        assert result["allowed_vm_sizes"] == ["Standard_B1s"]

class TestWebhookConfig:
    """Test suite for WebhookConfig data class."""
    
    def test_webhook_config_creation(self):
        """Test WebhookConfig creation."""
        webhook = WebhookConfig(
            name="test-webhook",
            type="slack",
            url="https://hooks.slack.com/services/test",
            enabled=True,
            alert_types=["cost_anomaly", "idle_resource"]
        )
        
        assert webhook.name == "test-webhook"
        assert webhook.type == "slack"
        assert webhook.url == "https://hooks.slack.com/services/test"
        assert webhook.enabled is True
        assert webhook.alert_types == ["cost_anomaly", "idle_resource"]
    
    def test_webhook_config_from_dict(self):
        """Test WebhookConfig creation from dictionary."""
        data = {
            "name": "teams-webhook",
            "type": "teams",
            "url": "https://outlook.office.com/webhook/test",
            "enabled": False,
            "alert_types": ["cost_anomaly"]
        }
        
        webhook = WebhookConfig.from_dict(data)
        
        assert webhook.name == "teams-webhook"
        assert webhook.type == "teams"
        assert webhook.enabled is False
        assert webhook.alert_types == ["cost_anomaly"]
    
    def test_webhook_config_as_dict(self):
        """Test WebhookConfig serialization."""
        webhook = WebhookConfig(
            name="generic-webhook",
            type="generic",
            url="https://api.example.com/webhook"
        )
        
        result = webhook.as_dict()
        
        assert result["name"] == "generic-webhook"
        assert result["type"] == "generic"
        assert result["url"] == "https://api.example.com/webhook"
        assert result["enabled"] is True  # Default value
        assert result["alert_types"] == []  # Default value

class TestNotificationConfig:
    """Test suite for NotificationConfig data class."""
    
    def test_notification_config_defaults(self):
        """Test NotificationConfig default values."""
        notifications = NotificationConfig()
        
        assert notifications.enable_email is False
        assert notifications.email_recipients == []
        assert notifications.enable_sms is False
        assert notifications.sms_numbers == []
    
    def test_notification_config_from_dict(self):
        """Test NotificationConfig creation from dictionary."""
        data = {
            "enable_email": True,
            "email_recipients": ["admin@example.com", "finance@example.com"],
            "enable_sms": True,
            "sms_numbers": ["+1234567890", "+0987654321"]
        }
        
        notifications = NotificationConfig.from_dict(data)
        
        assert notifications.enable_email is True
        assert notifications.email_recipients == ["admin@example.com", "finance@example.com"]
        assert notifications.enable_sms is True
        assert notifications.sms_numbers == ["+1234567890", "+0987654321"]

class TestAutomationConfig:
    """Test suite for AutomationConfig data class."""
    
    def test_automation_config_defaults(self):
        """Test AutomationConfig default values."""
        automation = AutomationConfig()
        
        assert automation.enable_automation is False
        assert automation.auto_shutdown_idle_vms is False
        assert automation.auto_delete_orphaned_disks is False
        assert automation.approval_required is True
        assert automation.dry_run_mode is True
    
    def test_automation_config_from_dict(self):
        """Test AutomationConfig creation from dictionary."""
        data = {
            "enable_automation": True,
            "auto_shutdown_idle_vms": True,
            "auto_delete_orphaned_disks": False,
            "approval_required": False,
            "dry_run_mode": False
        }
        
        automation = AutomationConfig.from_dict(data)
        
        assert automation.enable_automation is True
        assert automation.auto_shutdown_idle_vms is True
        assert automation.auto_delete_orphaned_disks is False
        assert automation.approval_required is False
        assert automation.dry_run_mode is False

if __name__ == "__main__":
    pytest.main([__file__, "-v"])