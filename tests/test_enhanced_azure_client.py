# Unit Tests for Enhanced Azure Client
# tests/test_enhanced_azure_client.py

import pytest
from unittest.mock import Mock, patch, AsyncMock
from datetime import datetime

from src.enhanced_azure_client import EnhancedAzureCostClient, CostAnalysisResult

class TestEnhancedAzureCostClient:
    """Test suite for Enhanced Azure Cost Client."""
    
    @pytest.fixture
    def mock_credentials(self):
        """Mock Azure credentials."""
        with patch('src.enhanced_azure_client.DefaultAzureCredential') as mock_default, \\
             patch('src.enhanced_azure_client.ManagedIdentityCredential') as mock_managed:
            yield mock_default, mock_managed
    
    @pytest.fixture
    def client(self, mock_credentials):
        """Create enhanced Azure client with mocked credentials."""
        mock_default, _ = mock_credentials
        
        client = EnhancedAzureCostClient(
            primary_subscription_id="primary-sub",
            target_subscriptions=["primary-sub", "target-sub"],
            management_group_id="test-mg",
            use_managed_identity=False
        )
        
        return client
    
    def test_initialization_with_managed_identity(self, mock_credentials):
        """Test client initialization with managed identity."""
        _, mock_managed = mock_credentials
        
        client = EnhancedAzureCostClient(
            primary_subscription_id="test-sub",
            use_managed_identity=True
        )
        
        mock_managed.assert_called_once()
        assert client.primary_subscription_id == "test-sub"
        assert client.use_managed_identity is True
    
    def test_initialization_with_key_vault(self, mock_credentials):
        """Test client initialization with Key Vault URL."""
        client = EnhancedAzureCostClient(
            primary_subscription_id="test-sub",
            key_vault_url="https://test-kv.vault.azure.net/"
        )
        
        assert client.key_vault_url == "https://test-kv.vault.azure.net/"
    
    def test_get_resource_client(self, client):
        """Test resource client creation."""
        with patch('src.enhanced_azure_client.ResourceManagementClient') as mock_resource_client:
            resource_client = client.get_resource_client("test-sub")
            
            mock_resource_client.assert_called_once_with(client.credential, "test-sub")
            assert resource_client is not None
    
    def test_get_cost_management_client(self, client):
        """Test cost management client creation.""" 
        with patch('src.enhanced_azure_client.CostManagementClient') as mock_cost_client:
            cost_client = client.get_cost_management_client("test-sub")
            
            mock_cost_client.assert_called_once_with(client.credential, "test-sub") 
            assert cost_client is not None
    
    def test_get_compute_client(self, client):
        """Test compute client creation."""
        with patch('src.enhanced_azure_client.ComputeManagementClient') as mock_compute_client:
            compute_client = client.get_compute_client("test-sub")
            
            mock_compute_client.assert_called_once_with(client.credential, "test-sub")
            assert compute_client is not None
    
    def test_get_policy_client(self, client):
        """Test policy client creation."""
        with patch('src.enhanced_azure_client.PolicyClient') as mock_policy_client:
            policy_client = client.get_policy_client("test-sub")
            
            mock_policy_client.assert_called_once_with(client.credential, "test-sub")
            assert policy_client is not None
    
    def test_list_accessible_subscriptions(self, client):
        """Test listing accessible subscriptions."""
        mock_subscription1 = Mock()
        mock_subscription1.subscription_id = "sub1"
        mock_subscription1.display_name = "Subscription 1"
        
        mock_subscription2 = Mock() 
        mock_subscription2.subscription_id = "sub2"
        mock_subscription2.display_name = "Subscription 2"
        
        with patch('src.enhanced_azure_client.SubscriptionClient') as mock_sub_client:
            mock_client_instance = Mock()
            mock_client_instance.subscriptions.list.return_value = [mock_subscription1, mock_subscription2]
            mock_sub_client.return_value = mock_client_instance
            
            subscriptions = client.list_accessible_subscriptions()
            
            assert len(subscriptions) == 2
            assert subscriptions[0].subscription_id == "sub1"
            assert subscriptions[1].subscription_id == "sub2"
    
    def test_get_management_group_subscriptions(self, client):
        """Test getting subscriptions from Management Group."""
        client.management_group_id = "test-mg"
        
        mock_mg_entity1 = Mock()
        mock_mg_entity1.type = "/subscriptions"
        mock_mg_entity1.name = "sub1"
        
        mock_mg_entity2 = Mock()
        mock_mg_entity2.type = "/subscriptions" 
        mock_mg_entity2.name = "sub2"
        
        mock_mg_entity3 = Mock()
        mock_mg_entity3.type = "/providers/Microsoft.Management/managementGroups"
        mock_mg_entity3.name = "child-mg"
        
        with patch('src.enhanced_azure_client.ManagementGroupsAPI') as mock_mg_client:
            mock_client_instance = Mock()
            mock_client_instance.entities.list.return_value = [mock_mg_entity1, mock_mg_entity2, mock_mg_entity3]
            mock_mg_client.return_value = mock_client_instance
            
            subscriptions = client.get_management_group_subscriptions()
            
            assert len(subscriptions) == 2
            assert "sub1" in subscriptions
            assert "sub2" in subscriptions
            assert "child-mg" not in subscriptions  # Should exclude management groups
    
    @pytest.mark.asyncio
    async def test_get_multi_subscription_cost_analysis(self, client):
        """Test multi-subscription cost analysis."""
        # Mock cost analysis results for each subscription
        mock_cost_result1 = CostAnalysisResult(
            resource_id="vm1",
            subscription_id="primary-sub", 
            resource_type="Microsoft.Compute/virtualMachines",
            cost=100.0,
            usage_quantity=100.0,
            billing_period="2024-01"
        )
        
        mock_cost_result2 = CostAnalysisResult(
            resource_id="vm2",
            subscription_id="target-sub",
            resource_type="Microsoft.Compute/virtualMachines", 
            cost=200.0,
            usage_quantity=200.0,
            billing_period="2024-01"
        )
        
        with patch.object(client, 'get_cost_analysis_for_subscription', new_callable=AsyncMock) as mock_cost_analysis:
            mock_cost_analysis.side_effect = [
                [mock_cost_result1],  # Results for primary-sub
                [mock_cost_result2]   # Results for target-sub
            ]
            
            results = await client.get_multi_subscription_cost_analysis(
                start_date="2024-01-01",
                end_date="2024-01-31",
                max_workers=2
            )
            
            assert len(results) == 2
            assert results[0].subscription_id == "primary-sub"
            assert results[1].subscription_id == "target-sub"
            assert results[0].cost == 100.0
            assert results[1].cost == 200.0
    
    def test_detect_idle_resources_multi_subscription(self, client):
        """Test idle resource detection across subscriptions."""
        mock_idle_vm = {
            "resource_id": "vm1",
            "subscription_id": "primary-sub",
            "computer": "idle-vm", 
            "average_cpu": 2.0
        }
        
        with patch.object(client, 'detect_idle_vms_in_subscription') as mock_detect_idle:
            mock_detect_idle.return_value = [mock_idle_vm]
            
            results = client.detect_idle_resources_multi_subscription(
                start_date="2024-01-01",
                end_date="2024-01-31",
                cpu_threshold=5.0
            )
            
            assert "primary-sub" in results
            assert "target-sub" in results
            assert len(results["primary-sub"]) == 1
            assert results["primary-sub"][0]["resource_id"] == "vm1"
            
            # Should be called for each target subscription
            assert mock_detect_idle.call_count == 2
    
    def test_detect_idle_vms_in_subscription(self, client):
        """Test idle VM detection in a single subscription.""" 
        with patch.object(client, 'get_compute_client') as mock_get_compute:
            mock_vm1 = Mock()
            mock_vm1.id = "vm1"
            mock_vm1.name = "test-vm-1"
            mock_vm1.hardware_profile = Mock()
            mock_vm1.hardware_profile.vm_size = "Standard_D2s_v3"
            
            mock_vm2 = Mock()
            mock_vm2.id = "vm2" 
            mock_vm2.name = "test-vm-2"
            mock_vm2.hardware_profile = Mock()
            mock_vm2.hardware_profile.vm_size = "Standard_B2s"
            
            mock_compute_client = Mock()
            mock_compute_client.virtual_machines.list_all.return_value = [mock_vm1, mock_vm2]
            mock_get_compute.return_value = mock_compute_client
            
            with patch.object(client, '_get_vm_cpu_metrics') as mock_get_metrics:
                # Mock VM1 as idle, VM2 as active
                mock_get_metrics.side_effect = [2.5, 15.0]  # CPU percentages
                
                idle_vms = client.detect_idle_vms_in_subscription(
                    subscription_id="test-sub",
                    start_date="2024-01-01",
                    end_date="2024-01-31", 
                    cpu_threshold=5.0
                )
                
                # Should only return VM1 as idle
                assert len(idle_vms) == 1
                assert idle_vms[0]["resource_id"] == "vm1"
                assert idle_vms[0]["average_cpu"] == 2.5
    
    def test_get_vm_cpu_metrics(self, client):
        """Test VM CPU metrics retrieval."""
        with patch('src.enhanced_azure_client.MonitorManagementClient') as mock_monitor:
            mock_client_instance = Mock()
            
            # Mock metric data
            mock_metric_value = Mock()
            mock_metric_value.average = 10.5
            
            mock_timeseries = Mock()
            mock_timeseries.data = [mock_metric_value, mock_metric_value]
            
            mock_metric = Mock()
            mock_metric.timeseries = [mock_timeseries]
            
            mock_client_instance.metrics.list.return_value = [mock_metric]
            mock_monitor.return_value = mock_client_instance
            
            avg_cpu = client._get_vm_cpu_metrics(
                subscription_id="test-sub",
                vm_resource_id="vm1", 
                start_date="2024-01-01",
                end_date="2024-01-31"
            )
            
            assert avg_cpu == 10.5
    
    def test_check_policy_compliance(self, client):
        """Test Azure Policy compliance checking."""
        compliance_data = client.check_policy_compliance("test-sub")
        
        # Should return compliance structure
        assert "subscription_id" in compliance_data
        assert "compliant_resources" in compliance_data
        assert "non_compliant_resources" in compliance_data
        assert "compliance_percentage" in compliance_data
        assert compliance_data["subscription_id"] == "test-sub"
    
    def test_check_tagging_compliance(self, client):
        """Test tagging compliance checking."""
        required_tags = ["CostCenter", "Environment", "Owner"]
        
        # Mock resource with missing tags
        mock_resource1 = Mock()
        mock_resource1.id = "resource1"
        mock_resource1.name = "test-resource-1"
        mock_resource1.type = "Microsoft.Compute/virtualMachines"
        mock_resource1.tags = {"Environment": "prod"}  # Missing CostCenter and Owner
        
        # Mock resource with all required tags
        mock_resource2 = Mock()
        mock_resource2.id = "resource2"
        mock_resource2.name = "test-resource-2" 
        mock_resource2.type = "Microsoft.Storage/storageAccounts"
        mock_resource2.tags = {"CostCenter": "CC-1001", "Environment": "prod", "Owner": "test@example.com"}
        
        with patch.object(client, 'get_resource_client') as mock_get_resource:
            mock_resource_client = Mock()
            mock_resource_client.resources.list.return_value = [mock_resource1, mock_resource2]
            mock_get_resource.return_value = mock_resource_client
            
            compliance_results = client.check_tagging_compliance("test-sub", required_tags)
            
            assert compliance_results["subscription_id"] == "test-sub"
            assert compliance_results["total_resources"] == 2
            assert compliance_results["compliant_resources"] == 1
            assert compliance_results["non_compliant_resources"] == 1
            assert compliance_results["compliance_percentage"] == 50.0
            
            # Check missing tags summary
            assert compliance_results["missing_tags_summary"]["CostCenter"] == 1
            assert compliance_results["missing_tags_summary"]["Owner"] == 1
            assert compliance_results["missing_tags_summary"]["Environment"] == 0
    
    def test_get_cost_allocation_by_tags(self, client):
        """Test cost allocation by tags."""
        allocation_data = client.get_cost_allocation_by_tags(
            start_date="2024-01-01",
            end_date="2024-01-31",
            tag_name="CostCenter"
        )
        
        # Should return allocation structure
        assert isinstance(allocation_data, dict)
        # This is a placeholder implementation, so just verify it returns a dict
        
    @pytest.mark.asyncio
    async def test_get_cost_analysis_for_subscription_error_handling(self, client):
        """Test error handling in cost analysis."""
        with patch.object(client, 'get_cost_management_client') as mock_get_client:
            mock_client = Mock()
            mock_client.usage.list.side_effect = Exception("API Error")
            mock_get_client.return_value = mock_client
            
            # Should handle errors gracefully and return empty list
            results = await client.get_cost_analysis_for_subscription(
                subscription_id="test-sub",
                start_date="2024-01-01", 
                end_date="2024-01-31"
            )
            
            assert results == []
    
    def test_detect_idle_vms_error_handling(self, client):
        """Test error handling in idle VM detection."""
        with patch.object(client, 'get_compute_client') as mock_get_compute:
            mock_compute_client = Mock()
            mock_compute_client.virtual_machines.list_all.side_effect = Exception("Compute API Error")
            mock_get_compute.return_value = mock_compute_client
            
            # Should handle errors gracefully and return empty list
            idle_vms = client.detect_idle_vms_in_subscription(
                subscription_id="test-sub",
                start_date="2024-01-01",
                end_date="2024-01-31",
                cpu_threshold=5.0
            )
            
            assert idle_vms == []
    
    def test_check_tagging_compliance_error_handling(self, client):
        """Test error handling in tagging compliance check."""
        with patch.object(client, 'get_resource_client') as mock_get_resource:
            mock_resource_client = Mock()
            mock_resource_client.resources.list.side_effect = Exception("Resource API Error")
            mock_get_resource.return_value = mock_resource_client
            
            compliance_results = client.check_tagging_compliance("test-sub", ["CostCenter"])
            
            # Should return error in results
            assert "error" in compliance_results

class TestCostAnalysisResult:
    """Test suite for CostAnalysisResult data class."""
    
    def test_cost_analysis_result_creation(self):
        """Test CostAnalysisResult creation."""
        result = CostAnalysisResult(
            resource_id="test-vm-id",
            subscription_id="test-sub-id",
            resource_type="Microsoft.Compute/virtualMachines", 
            cost=150.75,
            usage_quantity=100.0,
            billing_period="2024-01"
        )
        
        assert result.resource_id == "test-vm-id"
        assert result.subscription_id == "test-sub-id"
        assert result.resource_type == "Microsoft.Compute/virtualMachines"
        assert result.cost == 150.75
        assert result.usage_quantity == 100.0
        assert result.billing_period == "2024-01"
    
    def test_cost_analysis_result_equality(self):
        """Test CostAnalysisResult equality comparison."""
        result1 = CostAnalysisResult("vm1", "sub1", "Microsoft.Compute/virtualMachines", 100.0, 100.0, "2024-01")
        result2 = CostAnalysisResult("vm1", "sub1", "Microsoft.Compute/virtualMachines", 100.0, 100.0, "2024-01") 
        result3 = CostAnalysisResult("vm2", "sub1", "Microsoft.Compute/virtualMachines", 100.0, 100.0, "2024-01")
        
        assert result1 == result2
        assert result1 != result3
    
    def test_cost_analysis_result_string_representation(self):
        """Test CostAnalysisResult string representation."""
        result = CostAnalysisResult(
            resource_id="vm1",
            subscription_id="sub1", 
            resource_type="Microsoft.Compute/virtualMachines",
            cost=100.0,
            usage_quantity=100.0,
            billing_period="2024-01"
        )
        
        str_repr = str(result)
        assert "vm1" in str_repr
        assert "sub1" in str_repr
        assert "100.0" in str_repr

if __name__ == "__main__":
    pytest.main([__file__, "-v"])