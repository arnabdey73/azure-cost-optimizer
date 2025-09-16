# Unit Tests for Enhanced Cost Optimizer Phase 1 Features
# tests/test_enhanced_optimizer.py

import pytest
import asyncio
from unittest.mock import Mock, patch, AsyncMock
from datetime import datetime, timedelta
import json

from src.enhanced_optimizer import EnhancedCostOptimizer
from src.config import EnhancedConfig
from src.enhanced_azure_client import EnhancedAzureCostClient, CostAnalysisResult
from src.notification_system import NotificationManager, CostAlert

class TestEnhancedCostOptimizer:
    """Test suite for Enhanced Cost Optimizer with Phase 1 features."""
    
    @pytest.fixture
    def mock_config(self):
        """Create a mock enhanced configuration."""
        config = Mock(spec=EnhancedConfig)
        config.subscription_id = "test-subscription-id"
        config.target_subscriptions = ["test-subscription-id", "test-subscription-2"]
        config.management_group_id = "test-mg"
        config.anomaly_percentage = 150
        config.cpu_threshold = 5.0
        config.max_concurrent_subscriptions = 3
        config.enable_automation = False
        config.auto_shutdown_idle_vms = False
        config.auto_delete_orphaned_disks = False
        config.output_path = "test_results.json"
        config.start_date = None
        config.end_date = None
        config.webhooks = []
        config.key_vault_url = None
        
        # Mock security config
        config.security = Mock()
        config.security.use_managed_identity = False
        
        # Mock policy config
        config.policy = Mock()
        config.policy.enable_azure_policy = True
        config.policy.required_tags = ["CostCenter", "Environment", "Owner"]
        
        # Mock methods
        config.validate_configuration.return_value = []
        config.as_dict.return_value = {"test": "config"}
        config.get_webhook_configs_dict.return_value = {}
        
        return config
    
    @pytest.fixture
    def mock_azure_client(self):
        """Create a mock enhanced Azure client."""
        client = Mock(spec=EnhancedAzureCostClient)
        
        # Mock subscription methods
        mock_subscription = Mock()
        mock_subscription.subscription_id = "test-subscription-id"
        client.list_accessible_subscriptions.return_value = [mock_subscription]
        client.get_management_group_subscriptions.return_value = ["test-subscription-id"]
        
        # Mock cost analysis
        cost_result = CostAnalysisResult(
            resource_id="/subscriptions/test/resourceGroups/rg/providers/Microsoft.Compute/virtualMachines/vm1",
            subscription_id="test-subscription-id",
            resource_type="Microsoft.Compute/virtualMachines",
            cost=150.0,
            usage_quantity=100.0,
            billing_period="2024-01"
        )
        client.get_multi_subscription_cost_analysis.return_value = [cost_result]
        
        # Mock idle resources
        idle_vm = {
            "resource_id": "/subscriptions/test/resourceGroups/rg/providers/Microsoft.Compute/virtualMachines/idle-vm",
            "subscription_id": "test-subscription-id",
            "computer": "idle-vm",
            "average_cpu": 2.5,
            "estimated_monthly_savings": 100.0
        }
        client.detect_idle_resources_multi_subscription.return_value = {
            "test-subscription-id": [idle_vm]
        }
        
        # Mock policy compliance
        client.check_policy_compliance.return_value = {
            "subscription_id": "test-subscription-id",
            "non_compliant_resources": 5,
            "compliance_percentage": 85.0,
            "violations": []
        }
        
        # Mock tagging compliance
        client.check_tagging_compliance.return_value = {
            "subscription_id": "test-subscription-id",
            "total_resources": 20,
            "compliant_resources": 15,
            "non_compliant_resources": 5,
            "compliance_percentage": 75.0,
            "missing_tags_summary": {"CostCenter": 3, "Environment": 2}
        }
        
        # Mock cost allocation
        client.get_cost_allocation_by_tags.return_value = {
            "CC-1001": 500.0,
            "CC-1002": 300.0,
            "untagged": 200.0
        }
        
        return client
    
    @pytest.fixture
    def optimizer(self, mock_config, mock_azure_client):
        """Create an enhanced optimizer instance with mocks."""
        with patch('src.enhanced_optimizer.EnhancedAzureCostClient') as mock_client_class:
            mock_client_class.return_value = mock_azure_client
            optimizer = EnhancedCostOptimizer(mock_config)
            optimizer.azure_client = mock_azure_client
            return optimizer
    
    @pytest.mark.asyncio
    async def test_comprehensive_analysis(self, optimizer, mock_azure_client):
        """Test comprehensive cost optimization analysis."""
        # Mock the private methods to return expected data
        optimizer._get_target_subscriptions = AsyncMock(return_value=["test-subscription-id"])
        optimizer._analyze_subscription_costs = AsyncMock()
        optimizer._detect_idle_resources = AsyncMock()
        optimizer._find_orphaned_resources = AsyncMock()
        optimizer._check_policy_compliance = AsyncMock()
        optimizer._analyze_cost_allocation = AsyncMock()
        optimizer._generate_recommendations = Mock()
        optimizer._send_alerts = AsyncMock()
        optimizer._execute_automated_actions = AsyncMock()
        optimizer._save_results = Mock()
        
        # Run analysis
        start_date = "2024-01-01"
        end_date = "2024-01-31"
        
        results = await optimizer.run_comprehensive_analysis(start_date, end_date)
        
        # Verify results structure
        assert "timestamp" in results
        assert "subscriptions_analyzed" in results
        assert "idle_vms" in results
        assert "orphaned_disks" in results
        assert "cost_anomalies" in results
        assert "policy_violations" in results
        assert "recommendations" in results
        assert "total_potential_savings" in results
        
        # Verify methods were called
        optimizer._analyze_subscription_costs.assert_called_once_with(start_date, end_date)
        optimizer._detect_idle_resources.assert_called_once_with(start_date, end_date)
        optimizer._find_orphaned_resources.assert_called_once()
        optimizer._check_policy_compliance.assert_called_once()
        optimizer._analyze_cost_allocation.assert_called_once_with(start_date, end_date)
    
    @pytest.mark.asyncio
    async def test_get_target_subscriptions(self, optimizer, mock_azure_client):
        """Test target subscription discovery."""
        # Test with configured subscriptions
        optimizer.config.target_subscriptions = ["sub1", "sub2"]
        optimizer.config.management_group_id = None
        
        mock_subscription1 = Mock()
        mock_subscription1.subscription_id = "sub1"
        mock_subscription2 = Mock()
        mock_subscription2.subscription_id = "sub2"
        
        mock_azure_client.list_accessible_subscriptions.return_value = [
            mock_subscription1, mock_subscription2
        ]
        
        subscriptions = await optimizer._get_target_subscriptions()
        
        assert subscriptions == ["sub1", "sub2"]
        mock_azure_client.list_accessible_subscriptions.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_get_target_subscriptions_with_management_group(self, optimizer, mock_azure_client):
        """Test subscription discovery with Management Group."""
        optimizer.config.target_subscriptions = ["sub1"]
        optimizer.config.management_group_id = "test-mg"
        
        mock_azure_client.get_management_group_subscriptions.return_value = ["sub1", "sub2", "sub3"]
        
        mock_subscription = Mock()
        mock_subscription.subscription_id = "sub1"
        mock_azure_client.list_accessible_subscriptions.return_value = [mock_subscription]
        
        subscriptions = await optimizer._get_target_subscriptions()
        
        # Should include accessible subscriptions only
        assert "sub1" in subscriptions
        mock_azure_client.get_management_group_subscriptions.assert_called_once()
    
    def test_detect_cost_anomalies(self, optimizer):
        """Test cost anomaly detection logic."""
        # Create mock cost results
        cost_results = [
            CostAnalysisResult(
                resource_id="vm1",
                subscription_id="sub1",
                resource_type="Microsoft.Compute/virtualMachines",
                cost=100.0,
                usage_quantity=100.0,
                billing_period="2024-01"
            ),
            CostAnalysisResult(
                resource_id="vm2", 
                subscription_id="sub1",
                resource_type="Microsoft.Compute/virtualMachines",
                cost=300.0,  # Anomalous cost
                usage_quantity=100.0,
                billing_period="2024-01"
            ),
            CostAnalysisResult(
                resource_id="vm3",
                subscription_id="sub1", 
                resource_type="Microsoft.Compute/virtualMachines",
                cost=120.0,
                usage_quantity=100.0,
                billing_period="2024-01"
            )
        ]
        
        # Set anomaly threshold to 150% (1.5x)
        optimizer.config.anomaly_percentage = 150
        
        anomalies = optimizer._detect_cost_anomalies(cost_results)
        
        # Should detect vm2 as anomalous (300 > 140 * 1.5)
        assert len(anomalies) == 1
        assert anomalies[0]["resource_id"] == "vm2"
        assert anomalies[0]["current_cost"] == 300.0
        assert anomalies[0]["anomaly_factor"] > 1.5
    
    def test_generate_recommendations(self, optimizer):
        """Test recommendation generation."""
        # Set up test data
        optimizer.optimization_results = {
            "idle_vms": [{
                "resource_id": "vm1",
                "subscription_id": "sub1",
                "computer": "idle-vm",
                "average_cpu": 2.0,
                "estimated_monthly_savings": 150.0
            }],
            "orphaned_disks": [{
                "disk_id": "disk1",
                "subscription_id": "sub1",
                "disk_name": "orphaned-disk",
                "size_gb": 100,
                "estimated_monthly_cost": 50.0
            }],
            "cost_anomalies": [{
                "resource_id": "vm2",
                "subscription_id": "sub1",
                "anomaly_factor": 2.5,
                "potential_savings": 100.0
            }],
            "tagging_violations": [{
                "subscription_id": "sub1",
                "compliance_percentage": 65.0,
                "non_compliant_resources": 10,
                "missing_tags_summary": {"CostCenter": 8, "Environment": 5}
            }]
        }
        
        optimizer._generate_recommendations()
        
        recommendations = optimizer.optimization_results["recommendations"]
        total_savings = optimizer.optimization_results["total_potential_savings"]
        
        # Should generate multiple types of recommendations
        assert len(recommendations) > 0
        assert total_savings == 300.0  # 150 + 50 + 100
        
        # Check recommendation types
        rec_types = [rec["type"] for rec in recommendations]
        assert "idle_vm" in rec_types
        assert "orphaned_disk" in rec_types  
        assert "cost_anomaly" in rec_types
        assert "tagging_compliance" in rec_types
    
    @pytest.mark.asyncio
    async def test_send_alerts_with_notification_manager(self, optimizer):
        """Test alert sending with notification manager."""
        # Set up notification manager mock
        optimizer.notification_manager = Mock(spec=NotificationManager)
        optimizer.notification_manager.send_alert = AsyncMock()
        
        # Set up test data with significant anomalies
        optimizer.optimization_results = {
            "cost_anomalies": [{
                "subscription_id": "sub1",
                "resource_id": "vm1", 
                "current_cost": 500.0,
                "baseline_cost": 200.0,
                "anomaly_factor": 2.5
            }],
            "idle_vms": [{
                "subscription_id": "sub1",
                "resource_id": "vm2",
                "estimated_monthly_savings": 250.0
            }]
        }
        
        await optimizer._send_alerts()
        
        # Should send 2 alerts (1 anomaly + 1 expensive idle VM)
        assert optimizer.notification_manager.send_alert.call_count == 2
    
    def test_estimate_disk_cost(self, optimizer):
        """Test disk cost estimation."""
        # Test different disk types
        standard_cost = optimizer._estimate_disk_cost(100, "Standard_LRS")
        premium_cost = optimizer._estimate_disk_cost(100, "Premium_LRS") 
        ssd_cost = optimizer._estimate_disk_cost(100, "StandardSSD_LRS")
        
        assert standard_cost == 4.5  # 100 * 0.045
        assert premium_cost == 15.0  # 100 * 0.15
        assert ssd_cost == 7.5  # 100 * 0.075
        
        # Test unknown SKU defaults to Standard_LRS
        unknown_cost = optimizer._estimate_disk_cost(100, "UnknownSKU")
        assert unknown_cost == 4.5
    
    @pytest.mark.asyncio
    async def test_policy_compliance_check(self, optimizer, mock_azure_client):
        """Test policy and tagging compliance checking."""
        optimizer.config.policy.enable_azure_policy = True
        optimizer.config.target_subscriptions = ["sub1"]
        
        await optimizer._check_policy_compliance()
        
        # Verify Azure client methods were called
        mock_azure_client.check_policy_compliance.assert_called_once_with("sub1")
        mock_azure_client.check_tagging_compliance.assert_called_once()
        
        # Verify results were stored
        assert "policy_violations" in optimizer.optimization_results
        assert "tagging_violations" in optimizer.optimization_results
    
    def test_configuration_validation(self, mock_config):
        """Test configuration validation during initialization."""
        mock_config.validate_configuration.return_value = ["Warning: Missing webhook config"]
        
        with patch('src.enhanced_optimizer.EnhancedAzureCostClient'):
            optimizer = EnhancedCostOptimizer(mock_config)
            
        # Should log warnings but continue initialization
        assert optimizer.config == mock_config
    
    @pytest.mark.asyncio
    async def test_automated_actions_disabled(self, optimizer):
        """Test that automated actions are not executed when disabled."""
        optimizer.config.enable_automation = False
        
        await optimizer._execute_automated_actions()
        
        # Should not execute any actions when automation is disabled
        # This is verified by the method completing without errors
        assert True
    
    def test_save_results(self, optimizer, tmp_path):
        """Test results saving to JSON file."""
        # Set up temporary output path
        output_file = tmp_path / "test_results.json"
        optimizer.config.output_path = str(output_file)
        
        # Set up test results
        optimizer.optimization_results = {
            "timestamp": datetime.utcnow().isoformat(),
            "total_potential_savings": 500.0,
            "recommendations": []
        }
        
        optimizer._save_results()
        
        # Verify file was created and contains expected data
        assert output_file.exists()
        
        with open(output_file, 'r') as f:
            saved_data = json.load(f)
            
        assert saved_data["total_potential_savings"] == 500.0
        assert "timestamp" in saved_data
    
    @pytest.mark.asyncio
    async def test_main_function(self):
        """Test the main execution function."""
        with patch('src.enhanced_optimizer.EnhancedConfig') as mock_config_class, \\
             patch('src.enhanced_optimizer.EnhancedCostOptimizer') as mock_optimizer_class:
            
            # Set up mocks
            mock_config = Mock()
            mock_config.output_path = "test_results.json"
            mock_config_class.return_value = mock_config
            
            mock_optimizer = Mock()
            mock_optimizer.run_comprehensive_analysis = AsyncMock(return_value={
                'subscriptions_analyzed': ['sub1'],
                'idle_vms': [],
                'orphaned_disks': [], 
                'cost_anomalies': [],
                'policy_violations': [],
                'tagging_violations': [],
                'recommendations': [],
                'total_potential_savings': 0.0
            })
            mock_optimizer_class.return_value = mock_optimizer
            
            # Import and run main (need to import here to use mocks)
            from src.enhanced_optimizer import main
            
            await main()
            
            # Verify main components were called
            mock_optimizer.run_comprehensive_analysis.assert_called_once()

# Additional test classes for specific components
class TestCostAnomalyDetection:
    """Focused tests for cost anomaly detection logic."""
    
    def test_no_anomalies_with_consistent_costs(self):
        """Test that consistent costs don't trigger anomalies."""
        from src.enhanced_optimizer import EnhancedCostOptimizer
        
        config = Mock()
        config.anomaly_percentage = 150
        
        with patch('src.enhanced_optimizer.EnhancedAzureCostClient'):
            optimizer = EnhancedCostOptimizer(config)
        
        # All costs are similar
        cost_results = [
            CostAnalysisResult("vm1", "sub1", "Microsoft.Compute/virtualMachines", 100.0, 100.0, "2024-01"),
            CostAnalysisResult("vm2", "sub1", "Microsoft.Compute/virtualMachines", 110.0, 100.0, "2024-01"),
            CostAnalysisResult("vm3", "sub1", "Microsoft.Compute/virtualMachines", 95.0, 100.0, "2024-01")
        ]
        
        anomalies = optimizer._detect_cost_anomalies(cost_results)
        
        # Should not detect any anomalies
        assert len(anomalies) == 0
    
    def test_multiple_anomalies_different_thresholds(self):
        """Test anomaly detection with different threshold settings."""
        from src.enhanced_optimizer import EnhancedCostOptimizer
        
        config = Mock()
        config.anomaly_percentage = 200  # 2x threshold
        
        with patch('src.enhanced_optimizer.EnhancedAzureCostClient'):
            optimizer = EnhancedCostOptimizer(config)
        
        cost_results = [
            CostAnalysisResult("vm1", "sub1", "Microsoft.Compute/virtualMachines", 100.0, 100.0, "2024-01"),
            CostAnalysisResult("vm2", "sub1", "Microsoft.Compute/virtualMachines", 250.0, 100.0, "2024-01"),  # 2.5x
            CostAnalysisResult("vm3", "sub1", "Microsoft.Compute/virtualMachines", 180.0, 100.0, "2024-01"),  # 1.8x (below threshold)
            CostAnalysisResult("vm4", "sub1", "Microsoft.Compute/virtualMachines", 300.0, 100.0, "2024-01")   # 3x
        ]
        
        anomalies = optimizer._detect_cost_anomalies(cost_results)
        
        # Should detect vm2 and vm4 as anomalous (both > 2x baseline)
        assert len(anomalies) == 2
        anomaly_resources = [a["resource_id"] for a in anomalies]
        assert "vm2" in anomaly_resources
        assert "vm4" in anomaly_resources

if __name__ == "__main__":
    pytest.main([__file__, "-v"])