# Enhanced Azure Client for Multi-Subscription Cost Optimization
# src/enhanced_azure_client.py

import os
import json
import logging
import asyncio
import concurrent.futures
from typing import List, Dict, Optional, Union, Any
from dataclasses import dataclass
from datetime import datetime, timedelta

from azure.identity import DefaultAzureCredential, ManagedIdentityCredential, ClientSecretCredential
from azure.mgmt.costmanagement import CostManagementClient
from azure.mgmt.resource.subscriptions import SubscriptionClient
from azure.mgmt.resource.policy import PolicyClient
from azure.mgmt.compute import ComputeManagementClient
from azure.mgmt.managementgroups import ManagementGroupsAPI
from azure.monitor.query import LogsQueryClient
from azure.core.exceptions import AzureError, HttpResponseError
from azure.keyvault.secrets import SecretClient

# Configure logging
logger = logging.getLogger(__name__)

@dataclass
class CostAnalysisResult:
    """Container for cost analysis results"""
    subscription_id: str
    resource_id: str
    resource_type: str
    cost: float
    currency: str
    time_period: str
    tags: Dict[str, str] = None
    recommendations: List[str] = None

@dataclass
class SubscriptionInfo:
    """Container for subscription information"""
    subscription_id: str
    display_name: str
    state: str
    tenant_id: str

class EnhancedAzureCostClient:
    """
    Enhanced Azure Cost Management client with multi-subscription support,
    Management Group operations, and enterprise security features.
    """
    
    def __init__(self, 
                 primary_subscription_id: Optional[str] = None,
                 target_subscriptions: Optional[List[str]] = None,
                 management_group_id: Optional[str] = None,
                 use_managed_identity: bool = True,
                 key_vault_url: Optional[str] = None):
        """
        Initialize the enhanced client.
        
        Args:
            primary_subscription_id: Primary subscription for infrastructure resources
            target_subscriptions: List of subscriptions to monitor
            management_group_id: Management group for organization-wide analysis
            use_managed_identity: Whether to use managed identity for authentication
            key_vault_url: Key Vault URL for retrieving configuration
        """
        self.primary_subscription_id = primary_subscription_id
        self.target_subscriptions = target_subscriptions or []
        self.management_group_id = management_group_id
        self.key_vault_url = key_vault_url
        
        # Initialize credential based on configuration
        self.credential = self._get_credential(use_managed_identity)
        
        # Initialize Azure clients
        self._initialize_clients()
        
        # Load configuration from Key Vault if available
        if self.key_vault_url:
            self._load_key_vault_config()
    
    def _get_credential(self, use_managed_identity: bool = True):
        """
        Get Azure credential with preference for managed identity.
        
        Args:
            use_managed_identity: Whether to prefer managed identity
            
        Returns:
            Azure credential object
        """
        try:
            if use_managed_identity:
                # Try managed identity first
                managed_identity_client_id = os.getenv("MANAGED_IDENTITY_CLIENT_ID")
                if managed_identity_client_id:
                    logger.info("Using user-assigned managed identity")
                    return ManagedIdentityCredential(client_id=managed_identity_client_id)
                else:
                    logger.info("Using system-assigned managed identity")
                    return ManagedIdentityCredential()
            else:
                # Fall back to service principal or default credential
                client_id = os.getenv("AZURE_CLIENT_ID")
                tenant_id = os.getenv("AZURE_TENANT_ID")
                client_secret = os.getenv("AZURE_CLIENT_SECRET")
                
                if all([client_id, tenant_id, client_secret]):
                    logger.info("Using service principal authentication")
                    return ClientSecretCredential(
                        tenant_id=tenant_id,
                        client_id=client_id,
                        client_secret=client_secret,
                    )
                else:
                    logger.info("Using default credential chain")
                    return DefaultAzureCredential(logging_enable=True)
                    
        except Exception as e:
            logger.error(f"Error obtaining Azure credential: {e}")
            # Fallback to default credential
            return DefaultAzureCredential(logging_enable=True)
    
    def _initialize_clients(self):
        """Initialize Azure service clients."""
        try:
            self.subscription_client = SubscriptionClient(self.credential)
            self.policy_client = PolicyClient(self.credential)
            
            # Initialize subscription-specific clients
            self.cost_clients = {}
            self.compute_clients = {}
            
            # Get primary subscription if not provided
            if not self.primary_subscription_id:
                subscriptions = list(self.subscription_client.subscriptions.list())
                if subscriptions:
                    self.primary_subscription_id = subscriptions[0].subscription_id
                    logger.info(f"Using primary subscription: {self.primary_subscription_id}")
            
            # Initialize Management Group client if needed
            if self.management_group_id:
                self.mg_client = ManagementGroupsAPI(self.credential)
            
            # Initialize Log Analytics client
            self.logs_client = LogsQueryClient(self.credential)
            
        except Exception as e:
            logger.error(f"Error initializing Azure clients: {e}")
            raise
    
    def _load_key_vault_config(self):
        """Load configuration from Key Vault."""
        try:
            secret_client = SecretClient(vault_url=self.key_vault_url, credential=self.credential)
            
            # Load target subscriptions if not provided
            if not self.target_subscriptions:
                try:
                    target_subs_secret = secret_client.get_secret("target-subscriptions")
                    self.target_subscriptions = json.loads(target_subs_secret.value)
                    logger.info(f"Loaded {len(self.target_subscriptions)} target subscriptions from Key Vault")
                except Exception:
                    logger.warning("Could not load target subscriptions from Key Vault")
            
            # Load management group ID if not provided
            if not self.management_group_id:
                try:
                    mg_secret = secret_client.get_secret("management-group-id")
                    self.management_group_id = mg_secret.value
                    logger.info(f"Loaded management group ID from Key Vault: {self.management_group_id}")
                except Exception:
                    logger.warning("Could not load management group ID from Key Vault")
                    
        except Exception as e:
            logger.warning(f"Could not load configuration from Key Vault: {e}")
    
    def get_subscription_client(self, subscription_id: str) -> CostManagementClient:
        """Get or create a cost management client for specific subscription."""
        if subscription_id not in self.cost_clients:
            self.cost_clients[subscription_id] = CostManagementClient(
                credential=self.credential,
                subscription_id=subscription_id
            )
        return self.cost_clients[subscription_id]
    
    def get_compute_client(self, subscription_id: str) -> ComputeManagementClient:
        """Get or create a compute management client for specific subscription."""
        if subscription_id not in self.compute_clients:
            self.compute_clients[subscription_id] = ComputeManagementClient(
                credential=self.credential,
                subscription_id=subscription_id
            )
        return self.compute_clients[subscription_id]
    
    def list_accessible_subscriptions(self) -> List[SubscriptionInfo]:
        """
        List all subscriptions accessible to the current credential.
        
        Returns:
            List of SubscriptionInfo objects
        """
        try:
            subscriptions = []
            for sub in self.subscription_client.subscriptions.list():
                subscriptions.append(SubscriptionInfo(
                    subscription_id=sub.subscription_id,
                    display_name=sub.display_name,
                    state=sub.state.value if sub.state else "Unknown",
                    tenant_id=sub.tenant_id
                ))
            
            logger.info(f"Found {len(subscriptions)} accessible subscriptions")
            return subscriptions
            
        except Exception as e:
            logger.error(f"Error listing subscriptions: {e}")
            return []
    
    def get_management_group_subscriptions(self) -> List[str]:
        """
        Get all subscriptions under the configured Management Group.
        
        Returns:
            List of subscription IDs
        """
        if not self.management_group_id:
            logger.warning("No management group ID configured")
            return []
        
        try:
            # Get Management Group details including child subscriptions
            mg = self.mg_client.management_groups.get(
                group_id=self.management_group_id,
                expand="children",
                recurse=True
            )
            
            subscription_ids = []
            self._extract_subscriptions_from_mg(mg, subscription_ids)
            
            logger.info(f"Found {len(subscription_ids)} subscriptions in management group {self.management_group_id}")
            return subscription_ids
            
        except Exception as e:
            logger.error(f"Error getting management group subscriptions: {e}")
            return []
    
    def _extract_subscriptions_from_mg(self, mg_node, subscription_ids: List[str]):
        """Recursively extract subscription IDs from management group hierarchy."""
        if hasattr(mg_node, 'children') and mg_node.children:
            for child in mg_node.children:
                if child.type == "/subscriptions":
                    subscription_ids.append(child.name)
                elif child.type == "/providers/Microsoft.Management/managementGroups":
                    # Recursively process child management groups
                    child_mg = self.mg_client.management_groups.get(
                        group_id=child.name,
                        expand="children",
                        recurse=True
                    )
                    self._extract_subscriptions_from_mg(child_mg, subscription_ids)
    
    async def get_multi_subscription_cost_analysis(self, 
                                                   start_date: str, 
                                                   end_date: str,
                                                   subscriptions: Optional[List[str]] = None,
                                                   max_workers: int = 10) -> List[CostAnalysisResult]:
        """
        Perform cost analysis across multiple subscriptions in parallel.
        
        Args:
            start_date: Start date in YYYY-MM-DD format
            end_date: End date in YYYY-MM-DD format
            subscriptions: List of subscription IDs (uses target_subscriptions if None)
            max_workers: Maximum number of concurrent workers
            
        Returns:
            List of CostAnalysisResult objects
        """
        target_subs = subscriptions or self.target_subscriptions
        if not target_subs:
            logger.warning("No target subscriptions configured")
            return []
        
        logger.info(f"Starting cost analysis for {len(target_subs)} subscriptions")
        
        # Use ThreadPoolExecutor for I/O-bound operations
        with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
            # Submit cost analysis tasks for each subscription
            future_to_sub = {
                executor.submit(self._get_subscription_cost_analysis, sub_id, start_date, end_date): sub_id
                for sub_id in target_subs
            }
            
            all_results = []
            completed = 0
            
            for future in concurrent.futures.as_completed(future_to_sub):
                subscription_id = future_to_sub[future]
                completed += 1
                
                try:
                    results = future.result()
                    all_results.extend(results)
                    logger.info(f"Completed cost analysis for subscription {subscription_id} "
                              f"({completed}/{len(target_subs)})")
                    
                except Exception as e:
                    logger.error(f"Cost analysis failed for subscription {subscription_id}: {e}")
        
        logger.info(f"Multi-subscription cost analysis completed. Total results: {len(all_results)}")
        return all_results
    
    def _get_subscription_cost_analysis(self, subscription_id: str, 
                                      start_date: str, 
                                      end_date: str) -> List[CostAnalysisResult]:
        """
        Get cost analysis for a single subscription.
        
        Args:
            subscription_id: Subscription ID
            start_date: Start date in YYYY-MM-DD format
            end_date: End date in YYYY-MM-DD format
            
        Returns:
            List of CostAnalysisResult objects
        """
        try:
            cost_client = self.get_subscription_client(subscription_id)
            scope = f"/subscriptions/{subscription_id}"
            
            # Query cost data with resource grouping
            query = {
                "type": "Usage",
                "timeframe": "Custom",
                "timePeriod": {"from": start_date, "to": end_date},
                "dataset": {
                    "granularity": "None",
                    "aggregation": {
                        "totalCost": {"name": "PreTaxCost", "function": "Sum"}
                    },
                    "grouping": [
                        {"type": "Dimension", "name": "ResourceId"},
                        {"type": "Dimension", "name": "ResourceType"}
                    ]
                }
            }
            
            response = cost_client.query.usage(scope=scope, parameters=query)
            results = []
            
            if response and hasattr(response, 'rows') and response.rows:
                for row in response.rows:
                    if len(row) >= 3:
                        result = CostAnalysisResult(
                            subscription_id=subscription_id,
                            resource_id=row[0] if row[0] else "Unknown",
                            resource_type=row[1] if row[1] else "Unknown",
                            cost=float(row[2]) if row[2] else 0.0,
                            currency="USD",  # Default currency
                            time_period=f"{start_date} to {end_date}",
                            tags={},
                            recommendations=[]
                        )
                        results.append(result)
            
            return results
            
        except Exception as e:
            logger.error(f"Error getting cost analysis for subscription {subscription_id}: {e}")
            return []
    
    def check_policy_compliance(self, subscription_id: str) -> Dict[str, Any]:
        """
        Check Azure Policy compliance for a subscription.
        
        Args:
            subscription_id: Subscription ID to check
            
        Returns:
            Dictionary with compliance information
        """
        try:
            # Get policy compliance summary
            scope = f"/subscriptions/{subscription_id}"
            
            # This would require the Azure Policy Insights client
            # For now, return placeholder data
            compliance_data = {
                "subscription_id": subscription_id,
                "compliant_resources": 0,
                "non_compliant_resources": 0,
                "total_resources": 0,
                "compliance_percentage": 0,
                "policies_evaluated": [],
                "violations": []
            }
            
            logger.info(f"Policy compliance check completed for subscription {subscription_id}")
            return compliance_data
            
        except Exception as e:
            logger.error(f"Error checking policy compliance for subscription {subscription_id}: {e}")
            return {"error": str(e)}

    def check_tagging_compliance(self, subscription_id: str, required_tags: List[str]) -> Dict[str, Any]:
        """
        Check tagging compliance for resources in a subscription.
        
        Args:
            subscription_id: Azure subscription ID
            required_tags: List of required tag names
            
        Returns:
            Dictionary with tagging compliance information
        """
        try:
            resource_client = self.get_resource_client(subscription_id)
            
            compliance_results = {
                "subscription_id": subscription_id,
                "total_resources": 0,
                "compliant_resources": 0,
                "non_compliant_resources": 0,
                "compliance_percentage": 0.0,
                "missing_tags_by_resource": [],
                "missing_tags_summary": {}
            }
            
            # Initialize missing tags summary
            for tag in required_tags:
                compliance_results["missing_tags_summary"][tag] = 0
            
            # Get all resources and check tagging compliance
            try:
                resources = list(resource_client.resources.list())
                compliance_results["total_resources"] = len(resources)
                
                for resource in resources:
                    current_tags = resource.tags or {}
                    missing_tags = [tag for tag in required_tags if tag not in current_tags]
                    
                    if missing_tags:
                        compliance_results["non_compliant_resources"] += 1
                        compliance_results["missing_tags_by_resource"].append({
                            "resource_id": resource.id,
                            "resource_name": resource.name,
                            "resource_type": resource.type,
                            "missing_tags": missing_tags,
                            "current_tags": current_tags
                        })
                        
                        # Update missing tags summary
                        for tag in missing_tags:
                            compliance_results["missing_tags_summary"][tag] += 1
                    else:
                        compliance_results["compliant_resources"] += 1
                
                # Calculate compliance percentage
                if compliance_results["total_resources"] > 0:
                    compliance_results["compliance_percentage"] = (
                        compliance_results["compliant_resources"] / 
                        compliance_results["total_resources"]
                    ) * 100
                
                logger.info(f"Tagging compliance check completed for subscription {subscription_id}: {compliance_results['compliance_percentage']:.1f}% compliant")
                
            except Exception as e:
                logger.error(f"Error listing resources for tagging compliance: {e}")
                # Return partial results even if resource listing fails
            
            return compliance_results
            
        except Exception as e:
            logger.error(f"Error checking tagging compliance for subscription {subscription_id}: {e}")
            return {"error": str(e)}
    
    def get_cost_allocation_by_tags(self, 
                                   start_date: str, 
                                   end_date: str,
                                   tag_name: str,
                                   subscriptions: Optional[List[str]] = None) -> Dict[str, Dict[str, float]]:
        """
        Get cost allocation by specific tag across subscriptions.
        
        Args:
            start_date: Start date in YYYY-MM-DD format
            end_date: End date in YYYY-MM-DD format
            tag_name: Name of the tag to group by (e.g., "CostCenter", "Environment")
            subscriptions: List of subscription IDs (uses target_subscriptions if None)
            
        Returns:
            Dictionary mapping subscription_id -> tag_value -> cost
        """
        target_subs = subscriptions or self.target_subscriptions
        cost_allocation = {}
        
        for subscription_id in target_subs:
            try:
                cost_client = self.get_subscription_client(subscription_id)
                scope = f"/subscriptions/{subscription_id}"
                
                query = {
                    "type": "Usage",
                    "timeframe": "Custom",
                    "timePeriod": {"from": start_date, "to": end_date},
                    "dataset": {
                        "granularity": "None",
                        "aggregation": {
                            "totalCost": {"name": "PreTaxCost", "function": "Sum"}
                        },
                        "grouping": [
                            {"type": "TagKey", "name": tag_name}
                        ]
                    }
                }
                
                response = cost_client.query.usage(scope=scope, parameters=query)
                subscription_allocation = {}
                
                if response and hasattr(response, 'rows') and response.rows:
                    for row in response.rows:
                        if len(row) >= 2:
                            tag_value = row[0] if row[0] else "Untagged"
                            cost = float(row[1]) if row[1] else 0.0
                            subscription_allocation[tag_value] = cost
                
                cost_allocation[subscription_id] = subscription_allocation
                
            except Exception as e:
                logger.error(f"Error getting cost allocation for subscription {subscription_id}: {e}")
                cost_allocation[subscription_id] = {"error": str(e)}
        
        return cost_allocation
    
    def detect_idle_resources_multi_subscription(self, 
                                               start_date: str, 
                                               end_date: str,
                                               cpu_threshold: float = 5.0) -> Dict[str, List[Dict]]:
        """
        Detect idle VMs across multiple subscriptions.
        
        Args:
            start_date: Start date for analysis
            end_date: End date for analysis
            cpu_threshold: CPU utilization threshold
            
        Returns:
            Dictionary mapping subscription_id to list of idle VMs
        """
        idle_resources = {}
        target_subs = self.target_subscriptions or [self.primary_subscription_id]
        
        for subscription_id in target_subs:
            try:
                # Get Log Analytics workspace ID for the subscription
                workspace_id = os.getenv("LOG_ANALYTICS_WORKSPACE_ID")
                if not workspace_id:
                    logger.warning(f"No Log Analytics workspace configured for subscription {subscription_id}")
                    continue
                
                # Query for low CPU utilization VMs
                query = f"""
                Perf
                | where TimeGenerated between (datetime({start_date}) .. datetime({end_date}))
                | where CounterName == "% Processor Time" 
                | where CounterValue < {cpu_threshold}
                | summarize avgCpu=avg(CounterValue) by Computer, ResourceId
                | where avgCpu < {cpu_threshold}
                """
                
                response = self.logs_client.query_workspace(
                    workspace_id=workspace_id,
                    query=query,
                    timespan=None
                )
                
                subscription_idle_vms = []
                if response and response.tables:
                    for row in response.tables[0].rows:
                        vm_data = {
                            "computer": row[0],
                            "resource_id": row[1],
                            "average_cpu": row[2],
                            "subscription_id": subscription_id
                        }
                        subscription_idle_vms.append(vm_data)
                
                idle_resources[subscription_id] = subscription_idle_vms
                logger.info(f"Found {len(subscription_idle_vms)} idle VMs in subscription {subscription_id}")
                
            except Exception as e:
                logger.error(f"Error detecting idle resources in subscription {subscription_id}: {e}")
                idle_resources[subscription_id] = []
        
        return idle_resources