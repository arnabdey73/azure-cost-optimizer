# Tagging Compliance and Governance Module
# src/tagging_compliance.py

import asyncio
import logging
from typing import Dict, List, Any, Optional, Set, Tuple
from dataclasses import dataclass
from datetime import datetime
from collections import defaultdict

from azure.identity import DefaultAzureCredential, ManagedIdentityCredential
from azure.mgmt.resource import ResourceManagementClient
from azure.mgmt.costmanagement import CostManagementClient

logger = logging.getLogger(__name__)

@dataclass
class TagCompliance:
    """Data class for tag compliance information."""
    resource_id: str
    resource_name: str
    resource_type: str
    subscription_id: str
    resource_group: str
    location: str
    current_tags: Dict[str, str]
    missing_required_tags: List[str]
    invalid_tag_values: Dict[str, str]
    compliance_score: float
    estimated_monthly_cost: float = 0.0

@dataclass
class TaggingPolicy:
    """Data class for tagging policy definition."""
    required_tags: List[str]
    optional_tags: List[str]
    tag_value_patterns: Dict[str, str]  # Tag name -> regex pattern
    cost_center_values: List[str]
    environment_values: List[str]
    exclude_resource_types: List[str]

@dataclass
class CostAllocation:
    """Data class for cost allocation information."""
    cost_center: str
    project: str
    environment: str
    monthly_cost: float
    daily_average: float
    resource_count: int
    compliance_percentage: float
    unallocated_cost: float

@dataclass 
class GovernanceViolation:
    """Data class for governance policy violations."""
    resource_id: str
    resource_name: str
    violation_type: str
    policy_name: str
    severity: str  # low, medium, high, critical
    description: str
    remediation_action: str
    estimated_cost_impact: float

class TaggingComplianceChecker:
    """
    Comprehensive tagging compliance checker for Azure resources.
    
    Features:
    - Multi-subscription tag compliance checking
    - Cost allocation by tags for chargeback
    - Governance policy enforcement
    - Automated tag recommendations
    - Cost center budget monitoring
    - Resource governance rule validation
    - Compliance scoring and reporting
    """
    
    def __init__(self, 
                 primary_subscription_id: str,
                 target_subscriptions: Optional[List[str]] = None,
                 use_managed_identity: bool = False):
        """
        Initialize the tagging compliance checker.
        
        Args:
            primary_subscription_id: Primary Azure subscription ID
            target_subscriptions: List of subscription IDs to analyze
            use_managed_identity: Whether to use managed identity for authentication
        """
        self.primary_subscription_id = primary_subscription_id
        self.target_subscriptions = target_subscriptions or [primary_subscription_id]
        
        # Initialize credentials
        if use_managed_identity:
            self.credential = ManagedIdentityCredential()
        else:
            self.credential = DefaultAzureCredential()
        
        # Initialize clients for each subscription
        self.resource_clients = {}
        self.cost_clients = {}
        
        for subscription_id in self.target_subscriptions:
            self.resource_clients[subscription_id] = ResourceManagementClient(
                self.credential, subscription_id
            )
            self.cost_clients[subscription_id] = CostManagementClient(
                self.credential, subscription_id
            )
        
        logger.info(f"Initialized tagging compliance checker for {len(self.target_subscriptions)} subscriptions")
    
    def get_default_tagging_policy(self) -> TaggingPolicy:
        """
        Get default enterprise tagging policy.
        
        Returns:
            TaggingPolicy with enterprise-standard requirements
        """
        return TaggingPolicy(
            required_tags=[
                "CostCenter",
                "Environment", 
                "Owner",
                "Project",
                "BusinessUnit"
            ],
            optional_tags=[
                "Application",
                "BackupRequired",
                "MaintenanceWindow",
                "Criticality",
                "DataClassification"
            ],
            tag_value_patterns={
                "CostCenter": r"^CC-\d{4}$",  # CC-1234 format
                "Environment": r"^(dev|test|stage|prod)$",
                "Owner": r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$",  # Email format
                "Criticality": r"^(low|medium|high|critical)$"
            },
            cost_center_values=[
                "CC-1001", "CC-1002", "CC-1003", "CC-2001", "CC-2002", 
                "CC-3001", "CC-3002", "CC-9999"  # 9999 for shared services
            ],
            environment_values=["dev", "test", "stage", "prod"],
            exclude_resource_types=[
                "microsoft.insights/components",
                "microsoft.storage/storageaccounts/blobservices",
                "microsoft.storage/storageaccounts/fileservices",
                "microsoft.compute/disks"  # Often inherit from VM tags
            ]
        )
    
    async def check_subscription_compliance(self, 
                                          subscription_id: str,
                                          policy: TaggingPolicy) -> List[TagCompliance]:
        """
        Check tagging compliance for all resources in a subscription.
        
        Args:
            subscription_id: Azure subscription ID
            policy: Tagging policy to enforce
            
        Returns:
            List of TagCompliance objects for non-compliant resources
        """
        logger.info(f"Checking tagging compliance for subscription {subscription_id}")
        
        try:
            resource_client = self.resource_clients[subscription_id]
            compliance_results = []
            
            # Get all resources in the subscription
            resources = list(resource_client.resources.list())
            logger.info(f"Found {len(resources)} resources to analyze in subscription {subscription_id}")
            
            for resource in resources:
                # Skip excluded resource types
                if resource.type.lower() in [rt.lower() for rt in policy.exclude_resource_types]:
                    continue
                
                # Check compliance for this resource
                compliance = await self._check_resource_compliance(
                    resource, subscription_id, policy
                )
                
                # Only include non-compliant resources
                if compliance.compliance_score < 1.0:
                    compliance_results.append(compliance)
            
            logger.info(f"Found {len(compliance_results)} non-compliant resources in subscription {subscription_id}")
            return compliance_results
            
        except Exception as e:
            logger.error(f"Error checking compliance for subscription {subscription_id}: {e}")
            raise
    
    async def _check_resource_compliance(self, 
                                       resource: Any, 
                                       subscription_id: str,
                                       policy: TaggingPolicy) -> TagCompliance:
        """
        Check tagging compliance for a single resource.
        
        Args:
            resource: Azure resource object
            subscription_id: Subscription ID
            policy: Tagging policy to enforce
            
        Returns:
            TagCompliance object
        """
        current_tags = resource.tags or {}
        missing_required_tags = []
        invalid_tag_values = {}
        
        # Check for missing required tags
        for required_tag in policy.required_tags:
            if required_tag not in current_tags:
                missing_required_tags.append(required_tag)
        
        # Check tag value patterns
        for tag_name, pattern in policy.tag_value_patterns.items():
            if tag_name in current_tags:
                import re
                if not re.match(pattern, current_tags[tag_name]):
                    invalid_tag_values[tag_name] = f"Value '{current_tags[tag_name]}' doesn't match pattern '{pattern}'"
        
        # Calculate compliance score
        total_checks = len(policy.required_tags) + len([t for t in current_tags.keys() if t in policy.tag_value_patterns])
        failed_checks = len(missing_required_tags) + len(invalid_tag_values)
        compliance_score = (total_checks - failed_checks) / total_checks if total_checks > 0 else 1.0
        
        # Extract resource group from resource ID
        resource_group = self._extract_resource_group_from_id(resource.id)
        
        return TagCompliance(
            resource_id=resource.id,
            resource_name=resource.name,
            resource_type=resource.type,
            subscription_id=subscription_id,
            resource_group=resource_group,
            location=resource.location,
            current_tags=current_tags,
            missing_required_tags=missing_required_tags,
            invalid_tag_values=invalid_tag_values,
            compliance_score=compliance_score
        )
    
    def _extract_resource_group_from_id(self, resource_id: str) -> str:
        """Extract resource group name from Azure resource ID."""
        try:
            parts = resource_id.split('/')
            rg_index = parts.index('resourceGroups') + 1
            return parts[rg_index] if rg_index < len(parts) else "Unknown"
        except (ValueError, IndexError):
            return "Unknown"
    
    async def get_multi_subscription_compliance(self, 
                                              policy: Optional[TaggingPolicy] = None) -> Dict[str, List[TagCompliance]]:
        """
        Check tagging compliance across multiple subscriptions.
        
        Args:
            policy: Optional custom tagging policy (uses default if not provided)
            
        Returns:
            Dictionary mapping subscription ID to compliance results
        """
        if not policy:
            policy = self.get_default_tagging_policy()
        
        logger.info(f"Checking tagging compliance across {len(self.target_subscriptions)} subscriptions")
        
        # Run compliance checks in parallel for better performance
        tasks = [
            self.check_subscription_compliance(sub_id, policy)
            for sub_id in self.target_subscriptions
        ]
        
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        compliance_by_subscription = {}
        for i, result in enumerate(results):
            subscription_id = self.target_subscriptions[i]
            if isinstance(result, Exception):
                logger.error(f"Failed to check compliance for subscription {subscription_id}: {result}")
                compliance_by_subscription[subscription_id] = []
            else:
                compliance_by_subscription[subscription_id] = result
        
        return compliance_by_subscription
    
    async def get_cost_allocation_by_tags(self, 
                                        start_date: str, 
                                        end_date: str,
                                        tag_name: str = "CostCenter") -> Dict[str, Any]:
        """
        Get cost allocation breakdown by specified tag for chargeback reporting.
        
        Args:
            start_date: Start date (YYYY-MM-DD)
            end_date: End date (YYYY-MM-DD)
            tag_name: Tag name to group costs by
            
        Returns:
            Dictionary with cost allocation data
        """
        logger.info(f"Analyzing cost allocation by '{tag_name}' tag from {start_date} to {end_date}")
        
        cost_allocation = {
            "tag_name": tag_name,
            "total_cost": 0.0,
            "tagged_cost": 0.0,
            "untagged_cost": 0.0,
            "allocation_by_value": {},
            "untagged_resources": [],
            "subscription_breakdown": {}
        }
        
        for subscription_id in self.target_subscriptions:
            try:
                subscription_allocation = await self._get_subscription_cost_allocation(
                    subscription_id, start_date, end_date, tag_name
                )
                
                cost_allocation["subscription_breakdown"][subscription_id] = subscription_allocation
                cost_allocation["total_cost"] += subscription_allocation["total_cost"]
                cost_allocation["tagged_cost"] += subscription_allocation["tagged_cost"]
                cost_allocation["untagged_cost"] += subscription_allocation["untagged_cost"]
                
                # Merge allocation by value
                for tag_value, cost in subscription_allocation["allocation_by_value"].items():
                    if tag_value in cost_allocation["allocation_by_value"]:
                        cost_allocation["allocation_by_value"][tag_value] += cost
                    else:
                        cost_allocation["allocation_by_value"][tag_value] = cost
                
                # Merge untagged resources
                cost_allocation["untagged_resources"].extend(
                    subscription_allocation["untagged_resources"]
                )
                
            except Exception as e:
                logger.error(f"Error getting cost allocation for subscription {subscription_id}: {e}")
        
        # Calculate tagging coverage percentage
        if cost_allocation["total_cost"] > 0:
            coverage_percentage = (cost_allocation["tagged_cost"] / cost_allocation["total_cost"]) * 100
        else:
            coverage_percentage = 0.0
        
        cost_allocation["tagging_coverage_percentage"] = coverage_percentage
        
        logger.info(f"Cost allocation analysis complete. Tagging coverage: {coverage_percentage:.1f}%")
        return cost_allocation
    
    async def _get_subscription_cost_allocation(self, 
                                              subscription_id: str,
                                              start_date: str, 
                                              end_date: str,
                                              tag_name: str) -> Dict[str, Any]:
        """Get cost allocation for a single subscription."""
        # Note: This is a simplified implementation
        # In a real scenario, you'd use the Azure Cost Management API
        # to get detailed cost breakdowns with tag information
        
        try:
            resource_client = self.resource_clients[subscription_id]
            
            allocation = {
                "total_cost": 0.0,
                "tagged_cost": 0.0,
                "untagged_cost": 0.0,
                "allocation_by_value": {},
                "untagged_resources": []
            }
            
            # Get all resources and simulate cost allocation
            resources = list(resource_client.resources.list())
            
            for resource in resources:
                # Simulate resource cost (in real implementation, get from Cost Management API)
                estimated_cost = self._estimate_resource_cost(resource)
                allocation["total_cost"] += estimated_cost
                
                current_tags = resource.tags or {}
                
                if tag_name in current_tags:
                    tag_value = current_tags[tag_name]
                    allocation["tagged_cost"] += estimated_cost
                    
                    if tag_value in allocation["allocation_by_value"]:
                        allocation["allocation_by_value"][tag_value] += estimated_cost
                    else:
                        allocation["allocation_by_value"][tag_value] = estimated_cost
                else:
                    allocation["untagged_cost"] += estimated_cost
                    allocation["untagged_resources"].append({
                        "resource_id": resource.id,
                        "resource_name": resource.name,
                        "resource_type": resource.type,
                        "estimated_cost": estimated_cost
                    })
            
            return allocation
            
        except Exception as e:
            logger.error(f"Error getting cost allocation for subscription {subscription_id}: {e}")
            raise
    
    def _estimate_resource_cost(self, resource: Any) -> float:
        """
        Estimate monthly cost for a resource based on type and properties.
        This is a simplified estimation - real implementation should use Cost Management API.
        """
        resource_type = resource.type.lower()
        
        # Simplified cost estimation based on resource type
        cost_estimates = {
            "microsoft.compute/virtualmachines": 150.0,
            "microsoft.storage/storageaccounts": 25.0,
            "microsoft.sql/servers/databases": 100.0,
            "microsoft.web/sites": 75.0,
            "microsoft.network/loadbalancers": 50.0,
            "microsoft.compute/disks": 15.0,
            "microsoft.network/publicipaddresses": 5.0
        }
        
        return cost_estimates.get(resource_type, 10.0)  # Default estimate

    async def check_cost_center_compliance(self, cost_centers: Dict[str, Dict]) -> Dict[str, Any]:
        """
        Check compliance with cost center governance rules.
        
        Args:
            cost_centers: Cost center definitions from configuration
            
        Returns:
            Dictionary with cost center compliance results
        """
        compliance_results = {
            "compliant_cost_centers": [],
            "non_compliant_cost_centers": [],
            "violations": [],
            "cost_allocation_summary": {}
        }
        
        try:
            for cost_center_id, config in cost_centers.items():
                logger.info(f"Checking compliance for cost center: {cost_center_id}")
                
                # Get resources tagged with this cost center
                resources = await self._get_resources_by_cost_center(cost_center_id)
                
                # Check budget compliance
                monthly_spend = await self._get_cost_center_monthly_spend(cost_center_id)
                budget_limit = config.get("monthly_budget", 0)
                
                violations = []
                
                # Budget compliance check
                if monthly_spend > budget_limit:
                    violations.append(GovernanceViolation(
                        resource_id=f"cost-center-{cost_center_id}",
                        resource_name=f"Cost Center {cost_center_id}",
                        violation_type="budget_exceeded",
                        policy_name="Monthly Budget Limit",
                        severity="high" if monthly_spend > budget_limit * 1.2 else "medium",
                        description=f"Monthly spend ${monthly_spend:.2f} exceeds budget ${budget_limit:.2f}",
                        remediation_action="Review resource usage and optimize costs",
                        estimated_cost_impact=monthly_spend - budget_limit
                    ))
                
                # Service restrictions check
                if "allowed_services" in config and config["allowed_services"]:
                    for resource in resources:
                        resource_provider = resource["type"].split("/")[0]
                        if resource_provider not in config["allowed_services"]:
                            violations.append(GovernanceViolation(
                                resource_id=resource["id"],
                                resource_name=resource["name"],
                                violation_type="unauthorized_service",
                                policy_name="Allowed Services Policy",
                                severity="medium",
                                description=f"Resource type {resource['type']} not allowed for cost center",
                                remediation_action="Move resource to appropriate cost center or get approval",
                                estimated_cost_impact=resource.get("estimated_monthly_cost", 50.0)
                            ))
                
                # Location restrictions check  
                if "restricted_locations" in config and config["restricted_locations"]:
                    for resource in resources:
                        if resource["location"] in config["restricted_locations"]:
                            violations.append(GovernanceViolation(
                                resource_id=resource["id"],
                                resource_name=resource["name"],
                                violation_type="restricted_location",
                                policy_name="Location Restriction Policy",
                                severity="low",
                                description=f"Resource in restricted location {resource['location']}",
                                remediation_action="Consider moving to allowed regions for cost optimization",
                                estimated_cost_impact=resource.get("estimated_monthly_cost", 25.0) * 0.3
                            ))
                
                # Store results
                if violations:
                    compliance_results["non_compliant_cost_centers"].append({
                        "cost_center_id": cost_center_id,
                        "violations": violations,
                        "monthly_spend": monthly_spend,
                        "budget_limit": budget_limit
                    })
                    compliance_results["violations"].extend(violations)
                else:
                    compliance_results["compliant_cost_centers"].append({
                        "cost_center_id": cost_center_id,
                        "monthly_spend": monthly_spend,
                        "budget_limit": budget_limit,
                        "compliance_score": 100.0
                    })
                
                compliance_results["cost_allocation_summary"][cost_center_id] = {
                    "monthly_spend": monthly_spend,
                    "budget_limit": budget_limit,
                    "budget_utilization": (monthly_spend / budget_limit * 100) if budget_limit > 0 else 0,
                    "resource_count": len(resources)
                }
        
        except Exception as e:
            logger.error(f"Error checking cost center compliance: {e}")
        
        return compliance_results

    async def validate_resource_governance_rules(self, governance_rules: Dict[str, Any]) -> List[GovernanceViolation]:
        """
        Validate resources against governance rules.
        
        Args:
            governance_rules: Resource governance configuration
            
        Returns:
            List of governance violations
        """
        violations = []
        
        try:
            for subscription_id in self.target_subscriptions:
                logger.info(f"Validating governance rules for subscription: {subscription_id}")
                
                # Get all resources in subscription
                resource_client = self._get_resource_client(subscription_id)
                resources = resource_client.resources.list()
                
                for resource in resources:
                    # Check VM size restrictions
                    if (resource.type == "Microsoft.Compute/virtualMachines" and 
                        governance_rules.get("max_vm_size")):
                        
                        # This would need actual VM details, simplified for demo
                        if self._is_vm_oversized(resource, governance_rules["max_vm_size"]):
                            violations.append(GovernanceViolation(
                                resource_id=resource.id,
                                resource_name=resource.name,
                                violation_type="oversized_vm",
                                policy_name="VM Size Restrictions",
                                severity="medium",
                                description=f"VM exceeds maximum allowed size {governance_rules['max_vm_size']}",
                                remediation_action="Resize VM to comply with policy",
                                estimated_cost_impact=200.0  # Estimated monthly savings
                            ))
                    
                    # Check allowed locations
                    if (governance_rules.get("allowed_resource_locations") and 
                        resource.location not in governance_rules["allowed_resource_locations"]):
                        
                        violations.append(GovernanceViolation(
                            resource_id=resource.id,
                            resource_name=resource.name,
                            violation_type="disallowed_location",
                            policy_name="Resource Location Policy",
                            severity="low",
                            description=f"Resource in disallowed location {resource.location}",
                            remediation_action="Move resource to allowed location or request exception",
                            estimated_cost_impact=50.0
                        ))
                    
                    # Check required backup tags
                    if governance_rules.get("require_backup_tags"):
                        if not resource.tags or "BackupPolicy" not in resource.tags:
                            violations.append(GovernanceViolation(
                                resource_id=resource.id,
                                resource_name=resource.name,
                                violation_type="missing_backup_tag",
                                policy_name="Backup Tagging Policy",
                                severity="low",
                                description="Resource missing required BackupPolicy tag",
                                remediation_action="Add BackupPolicy tag with appropriate value",
                                estimated_cost_impact=0.0
                            ))
                    
                    # Check resource naming conventions
                    if governance_rules.get("enforce_resource_naming"):
                        if not self._validate_resource_naming(resource.name, resource.type):
                            violations.append(GovernanceViolation(
                                resource_id=resource.id,
                                resource_name=resource.name,
                                violation_type="naming_convention",
                                policy_name="Resource Naming Convention",
                                severity="low",
                                description="Resource name doesn't follow naming convention",
                                remediation_action="Rename resource to follow naming standards",
                                estimated_cost_impact=0.0
                            ))
        
        except Exception as e:
            logger.error(f"Error validating governance rules: {e}")
        
        return violations

    async def get_cost_optimization_opportunities(self, 
                                                compliance_results: Dict[str, List[TagCompliance]],
                                                governance_violations: List[GovernanceViolation]) -> Dict[str, Any]:
        """
        Identify cost optimization opportunities from compliance and governance data.
        
        Args:
            compliance_results: Tagging compliance results
            governance_violations: Governance violation results
            
        Returns:
            Dictionary with cost optimization opportunities
        """
        opportunities = {
            "immediate_savings": [],
            "medium_term_savings": [],
            "long_term_savings": [],
            "total_potential_savings": 0.0
        }
        
        try:
            # Analyze governance violations for cost impact
            for violation in governance_violations:
                opportunity = {
                    "type": violation.violation_type,
                    "resource_id": violation.resource_id,
                    "resource_name": violation.resource_name,
                    "estimated_monthly_savings": violation.estimated_cost_impact,
                    "effort": self._get_remediation_effort(violation.violation_type),
                    "description": violation.description,
                    "action": violation.remediation_action
                }
                
                # Categorize by effort/timeline
                if opportunity["effort"] == "low":
                    opportunities["immediate_savings"].append(opportunity)
                elif opportunity["effort"] == "medium":
                    opportunities["medium_term_savings"].append(opportunity)
                else:
                    opportunities["long_term_savings"].append(opportunity)
                
                opportunities["total_potential_savings"] += violation.estimated_cost_impact
            
            # Analyze tagging compliance for allocation opportunities
            untagged_cost = 0.0
            for subscription_results in compliance_results.values():
                for compliance in subscription_results:
                    if compliance.missing_required_tags:
                        untagged_cost += compliance.estimated_monthly_cost
            
            if untagged_cost > 0:
                opportunities["immediate_savings"].append({
                    "type": "improve_cost_allocation",
                    "resource_id": "untagged-resources",
                    "resource_name": "Untagged Resources",
                    "estimated_monthly_savings": 0.0,  # No direct savings, but improves visibility
                    "effort": "low",
                    "description": f"${untagged_cost:.2f} in monthly costs from untagged resources",
                    "action": "Add required tags for proper cost allocation and chargeback"
                })
        
        except Exception as e:
            logger.error(f"Error identifying cost optimization opportunities: {e}")
        
        return opportunities

    def _get_remediation_effort(self, violation_type: str) -> str:
        """Get effort level required for remediation."""
        effort_mapping = {
            "missing_backup_tag": "low",
            "naming_convention": "low", 
            "disallowed_location": "high",
            "oversized_vm": "medium",
            "unauthorized_service": "high",
            "restricted_location": "medium",
            "budget_exceeded": "medium"
        }
        return effort_mapping.get(violation_type, "medium")

    def _is_vm_oversized(self, resource: Any, max_size: str) -> bool:
        """Check if VM exceeds maximum allowed size."""
        # This is a simplified check - in practice, you'd need to get VM details
        # and compare against size hierarchy
        return False  # Placeholder

    def _validate_resource_naming(self, resource_name: str, resource_type: str) -> bool:
        """Validate resource naming convention."""
        # Implement your naming convention logic here
        return True  # Placeholder

    async def _get_resources_by_cost_center(self, cost_center_id: str) -> List[Dict]:
        """Get all resources tagged with specific cost center."""
        resources = []
        
        for subscription_id in self.target_subscriptions:
            try:
                resource_client = self._get_resource_client(subscription_id)
                subscription_resources = resource_client.resources.list(
                    filter=f"tagName eq 'CostCenter' and tagValue eq '{cost_center_id}'"
                )
                
                for resource in subscription_resources:
                    resources.append({
                        "id": resource.id,
                        "name": resource.name,
                        "type": resource.type,
                        "location": resource.location,
                        "tags": resource.tags or {},
                        "estimated_monthly_cost": self._estimate_resource_cost(resource.type)
                    })
            
            except Exception as e:
                logger.error(f"Error getting resources for cost center {cost_center_id}: {e}")
        
        return resources

    async def _get_cost_center_monthly_spend(self, cost_center_id: str) -> float:
        """Get monthly spend for a specific cost center."""
        total_spend = 0.0
        
        try:
            # This would use Cost Management API to get actual spend
            # Simplified implementation for demo
            for subscription_id in self.target_subscriptions:
                cost_client = self._get_cost_management_client(subscription_id)
                
                # Query would filter by CostCenter tag
                # For now, return placeholder value
                total_spend += 1000.0  # Placeholder
        
        except Exception as e:
            logger.error(f"Error getting monthly spend for cost center {cost_center_id}: {e}")
        
        return total_spend
    
    def generate_compliance_report(self, 
                                 compliance_results: Dict[str, List[TagCompliance]],
                                 cost_allocation: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """
        Generate comprehensive compliance and governance report.
        
        Args:
            compliance_results: Compliance results from get_multi_subscription_compliance
            cost_allocation: Optional cost allocation data
            
        Returns:
            Comprehensive compliance report
        """
        total_resources_checked = sum(len(results) for results in compliance_results.values())
        
        # Calculate overall compliance metrics
        compliance_scores = []
        missing_tags_summary = defaultdict(int)
        invalid_values_summary = defaultdict(int)
        
        for subscription_results in compliance_results.values():
            for compliance in subscription_results:
                compliance_scores.append(compliance.compliance_score)
                
                for missing_tag in compliance.missing_required_tags:
                    missing_tags_summary[missing_tag] += 1
                
                for invalid_tag in compliance.invalid_tag_values.keys():
                    invalid_values_summary[invalid_tag] += 1
        
        overall_compliance_score = sum(compliance_scores) / len(compliance_scores) if compliance_scores else 1.0
        
        # Generate recommendations
        recommendations = self._generate_compliance_recommendations(
            compliance_results, missing_tags_summary, invalid_values_summary
        )
        
        report = {
            "report_timestamp": datetime.utcnow().isoformat(),
            "summary": {
                "subscriptions_analyzed": len(compliance_results),
                "total_non_compliant_resources": total_resources_checked,
                "overall_compliance_score": overall_compliance_score,
                "compliance_percentage": overall_compliance_score * 100
            },
            "compliance_by_subscription": {
                sub_id: {
                    "non_compliant_resources": len(results),
                    "average_compliance_score": sum(r.compliance_score for r in results) / len(results) if results else 1.0
                }
                for sub_id, results in compliance_results.items()
            },
            "missing_tags_summary": dict(missing_tags_summary),
            "invalid_values_summary": dict(invalid_values_summary),
            "recommendations": recommendations,
            "detailed_compliance_results": compliance_results
        }
        
        # Include cost allocation data if provided
        if cost_allocation:
            report["cost_allocation"] = cost_allocation
            
            # Add cost-based insights
            if cost_allocation["total_cost"] > 0:
                untagged_percentage = (cost_allocation["untagged_cost"] / cost_allocation["total_cost"]) * 100
                report["cost_insights"] = {
                    "total_monthly_cost": cost_allocation["total_cost"],
                    "untagged_cost_percentage": untagged_percentage,
                    "potential_chargeback_issues": untagged_percentage > 10  # Flag if >10% untagged
                }
        
        logger.info(f"Generated compliance report: {overall_compliance_score:.1%} compliance across {total_resources_checked} resources")
        return report
    
    def _generate_compliance_recommendations(self, 
                                           compliance_results: Dict[str, List[TagCompliance]],
                                           missing_tags_summary: Dict[str, int],
                                           invalid_values_summary: Dict[str, int]) -> List[Dict[str, Any]]:
        """Generate actionable compliance recommendations."""
        recommendations = []
        
        # Recommendations for most common missing tags
        for tag_name, count in sorted(missing_tags_summary.items(), key=lambda x: x[1], reverse=True)[:5]:
            recommendation = {
                "type": "missing_tag",
                "priority": "high" if count > 10 else "medium",
                "title": f"Address Missing '{tag_name}' Tags",
                "description": f"{count} resources are missing the required '{tag_name}' tag",
                "action": f"Implement Azure Policy to enforce '{tag_name}' tag on new resources and bulk-tag existing resources",
                "affected_resources": count
            }
            recommendations.append(recommendation)
        
        # Recommendations for invalid tag values
        for tag_name, count in invalid_values_summary.items():
            recommendation = {
                "type": "invalid_tag_value",
                "priority": "medium",
                "title": f"Fix Invalid '{tag_name}' Tag Values",
                "description": f"{count} resources have invalid values for the '{tag_name}' tag",
                "action": f"Review and standardize '{tag_name}' tag values according to policy",
                "affected_resources": count
            }
            recommendations.append(recommendation)
        
        # Overall governance recommendations
        total_non_compliant = sum(len(results) for results in compliance_results.values())
        if total_non_compliant > 50:
            recommendation = {
                "type": "governance_improvement",
                "priority": "critical",
                "title": "Implement Comprehensive Tagging Governance",
                "description": f"{total_non_compliant} non-compliant resources indicate need for stronger governance",
                "action": "Deploy Azure Policy initiatives, create tagging automation, and establish governance processes",
                "affected_resources": total_non_compliant
            }
            recommendations.append(recommendation)
        
        return recommendations

# Example usage and testing function
async def main():
    """Example usage of the tagging compliance checker."""
    # This would typically be called from the enhanced optimizer
    import os
    
    subscription_id = os.getenv("AZURE_SUBSCRIPTION_ID")
    if not subscription_id:
        logger.error("AZURE_SUBSCRIPTION_ID environment variable not set")
        return
    
    # Initialize compliance checker
    checker = TaggingComplianceChecker(
        primary_subscription_id=subscription_id,
        target_subscriptions=[subscription_id]
    )
    
    # Check compliance
    compliance_results = await checker.get_multi_subscription_compliance()
    
    # Get cost allocation
    from datetime import datetime, timedelta
    end_date = datetime.utcnow()
    start_date = end_date - timedelta(days=30)
    
    cost_allocation = await checker.get_cost_allocation_by_tags(
        start_date=start_date.strftime("%Y-%m-%d"),
        end_date=end_date.strftime("%Y-%m-%d"),
        tag_name="CostCenter"
    )
    
    # Generate report
    report = checker.generate_compliance_report(compliance_results, cost_allocation)
    
    # Print summary
    print(f"\\n=== Tagging Compliance Report ===")
    print(f"Overall compliance: {report['summary']['compliance_percentage']:.1f}%")
    print(f"Non-compliant resources: {report['summary']['total_non_compliant_resources']}")
    print(f"Recommendations: {len(report['recommendations'])}")
    
    if 'cost_insights' in report:
        print(f"Untagged cost percentage: {report['cost_insights']['untagged_cost_percentage']:.1f}%")

if __name__ == "__main__":
    asyncio.run(main())