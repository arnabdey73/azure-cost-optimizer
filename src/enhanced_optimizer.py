# Enhanced Cost Optimizer with Phase 1 Features
# src/enhanced_optimizer.py

import asyncio
import logging
import json
import sys
from datetime import datetime, timedelta
from typing import Dict, List, Any, Optional
from pathlib import Path

from src.config import EnhancedConfig
from src.enhanced_azure_client import EnhancedAzureCostClient, CostAnalysisResult
from src.notification_system import (
    NotificationManager, CostAlert, 
    create_cost_anomaly_alert, create_idle_resource_alert
)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler('cost_optimizer.log')
    ]
)
logger = logging.getLogger(__name__)

class EnhancedCostOptimizer:
    """
    Enhanced Cost Optimizer with Phase 1 features including:
    - Multi-subscription cost analysis
    - Management Group support
    - Real-time alerting and automation
    - Azure Policy compliance checking
    - Enhanced security with managed identity
    """
    
    def __init__(self, config: Optional[EnhancedConfig] = None):
        """
        Initialize the Enhanced Cost Optimizer.
        
        Args:
            config: Optional EnhancedConfig instance
        """
        self.config = config or EnhancedConfig()
        
        # Validate configuration
        config_issues = self.config.validate_configuration()
        if config_issues:
            logger.warning(f"Configuration issues found: {config_issues}")
        
        # Initialize Azure client with enhanced features
        self.azure_client = EnhancedAzureCostClient(
            primary_subscription_id=self.config.subscription_id,
            target_subscriptions=self.config.target_subscriptions,
            management_group_id=self.config.management_group_id,
            use_managed_identity=self.config.security.use_managed_identity,
            key_vault_url=self.config.key_vault_url
        )
        
        # Initialize notification system
        self.notification_manager = None
        if self.config.webhooks:
            webhook_configs = self.config.get_webhook_configs_dict()
            self.notification_manager = NotificationManager.from_config(webhook_configs)
            logger.info(f"Initialized {len(webhook_configs)} webhook notifiers")
        
        # Initialize results storage
        self.optimization_results = {
            "timestamp": datetime.utcnow().isoformat(),
            "config": self.config.as_dict(),
            "subscriptions_analyzed": [],
            "idle_vms": [],
            "orphaned_disks": [],
            "cost_anomalies": [],
            "policy_violations": [],
            "cost_allocation": {},
            "recommendations": [],
            "total_potential_savings": 0.0
        }
    
    async def run_comprehensive_analysis(self, 
                                       start_date: Optional[str] = None, 
                                       end_date: Optional[str] = None) -> Dict[str, Any]:
        """
        Run comprehensive cost optimization analysis across all configured subscriptions.
        
        Args:
            start_date: Analysis start date (YYYY-MM-DD)
            end_date: Analysis end date (YYYY-MM-DD)
            
        Returns:
            Dictionary with analysis results
        """
        # Set default date range if not provided
        if not start_date:
            start_date = self.config.start_date or (datetime.utcnow() - timedelta(days=7)).strftime("%Y-%m-%d")
        if not end_date:
            end_date = self.config.end_date or datetime.utcnow().strftime("%Y-%m-%d")
        
        logger.info(f"Starting comprehensive cost optimization analysis from {start_date} to {end_date}")
        
        # Get target subscriptions
        target_subscriptions = await self._get_target_subscriptions()
        self.optimization_results["subscriptions_analyzed"] = target_subscriptions
        
        if not target_subscriptions:
            logger.warning("No target subscriptions found for analysis")
            return self.optimization_results
        
        # Run parallel analysis across subscriptions
        analysis_tasks = [
            self._analyze_subscription_costs(start_date, end_date),
            self._detect_idle_resources(start_date, end_date),
            self._find_orphaned_resources(),
            self._check_policy_compliance(),
            self._analyze_cost_allocation(start_date, end_date)
        ]
        
        logger.info("Running parallel analysis tasks...")
        analysis_results = await asyncio.gather(*analysis_tasks, return_exceptions=True)
        
        # Process results from each task
        for i, result in enumerate(analysis_results):
            if isinstance(result, Exception):
                logger.error(f"Analysis task {i} failed: {result}")
            else:
                logger.info(f"Analysis task {i} completed successfully")
        
        # Generate recommendations
        self._generate_recommendations()
        
        # Generate governance report
        governance_report = self._generate_governance_report()
        self.optimization_results["governance_report"] = governance_report
        
        # Send alerts for significant findings (including governance alerts)
        if self.notification_manager:
            await self._send_alerts()
        
        # Execute automated actions if enabled
        if self.config.enable_automation:
            await self._execute_automated_actions()
        
        # Save results
        self._save_results()
        
        # Log governance summary
        if "governance_compliance_score" in self.optimization_results:
            compliance_score = self.optimization_results["governance_compliance_score"]
            logger.info(f"Cost governance compliance score: {compliance_score:.1f}%")
        
        logger.info(f"Comprehensive analysis completed. Found ${self.optimization_results['total_potential_savings']:,.2f} in potential savings")
        return self.optimization_results
    
    async def _get_target_subscriptions(self) -> List[str]:
        """Get list of target subscriptions for analysis."""
        target_subscriptions = []
        
        # Use configured target subscriptions
        if self.config.target_subscriptions:
            target_subscriptions.extend(self.config.target_subscriptions)
        
        # Add subscriptions from Management Group if configured
        if self.config.management_group_id:
            mg_subscriptions = self.azure_client.get_management_group_subscriptions()
            for sub_id in mg_subscriptions:
                if sub_id not in target_subscriptions:
                    target_subscriptions.append(sub_id)
        
        # Fallback to primary subscription
        if not target_subscriptions and self.config.subscription_id:
            target_subscriptions.append(self.config.subscription_id)
        
        # Validate subscriptions are accessible
        accessible_subscriptions = self.azure_client.list_accessible_subscriptions()
        accessible_sub_ids = [sub.subscription_id for sub in accessible_subscriptions]
        
        valid_subscriptions = [sub for sub in target_subscriptions if sub in accessible_sub_ids]
        
        if len(valid_subscriptions) != len(target_subscriptions):
            invalid_subs = set(target_subscriptions) - set(valid_subscriptions)
            logger.warning(f"Some subscriptions are not accessible: {invalid_subs}")
        
        logger.info(f"Targeting {len(valid_subscriptions)} subscriptions for analysis")
        return valid_subscriptions
    
    async def _analyze_subscription_costs(self, start_date: str, end_date: str):
        """Analyze costs across subscriptions and detect anomalies."""
        logger.info("Analyzing subscription costs and detecting anomalies...")
        
        try:
            # Get cost analysis results for all subscriptions
            cost_results = await self.azure_client.get_multi_subscription_cost_analysis(
                start_date=start_date,
                end_date=end_date,
                max_workers=self.config.max_concurrent_subscriptions
            )
            
            # Process cost anomalies
            anomalies = self._detect_cost_anomalies(cost_results)
            self.optimization_results["cost_anomalies"] = anomalies
            
            logger.info(f"Analyzed costs for {len(cost_results)} resources, found {len(anomalies)} anomalies")
            
        except Exception as e:
            logger.error(f"Error analyzing subscription costs: {e}")
            raise
    
    def _detect_cost_anomalies(self, cost_results: List[CostAnalysisResult]) -> List[Dict[str, Any]]:
        """Detect cost anomalies from cost analysis results."""
        anomalies = []
        threshold_multiplier = self.config.anomaly_percentage / 100
        
        # Group results by resource type and subscription for baseline comparison
        resource_costs = {}
        for result in cost_results:
            key = f"{result.subscription_id}:{result.resource_type}"
            if key not in resource_costs:
                resource_costs[key] = []
            resource_costs[key].append(result.cost)
        
        # Detect anomalies by comparing against baseline
        for result in cost_results:
            key = f"{result.subscription_id}:{result.resource_type}"
            costs = resource_costs[key]
            
            if len(costs) > 1:
                baseline = sum(costs) / len(costs)
                if result.cost > baseline * threshold_multiplier:
                    anomaly = {
                        "resource_id": result.resource_id,
                        "subscription_id": result.subscription_id,
                        "resource_type": result.resource_type,
                        "current_cost": result.cost,
                        "baseline_cost": baseline,
                        "anomaly_factor": result.cost / baseline if baseline > 0 else 0,
                        "potential_savings": result.cost - baseline
                    }
                    anomalies.append(anomaly)
        
        return anomalies
    
    async def _detect_idle_resources(self, start_date: str, end_date: str):
        """Detect idle VMs and other underutilized resources."""
        logger.info("Detecting idle and underutilized resources...")
        
        try:
            idle_resources = self.azure_client.detect_idle_resources_multi_subscription(
                start_date=start_date,
                end_date=end_date,
                cpu_threshold=self.config.cpu_threshold
            )
            
            # Flatten results and calculate potential savings
            idle_vms = []
            for subscription_id, vms in idle_resources.items():
                for vm in vms:
                    # Estimate monthly savings (this would need more sophisticated cost calculation)
                    estimated_monthly_cost = 100  # Placeholder - should calculate based on VM size
                    vm["estimated_monthly_savings"] = estimated_monthly_cost
                    idle_vms.append(vm)
            
            self.optimization_results["idle_vms"] = idle_vms
            logger.info(f"Found {len(idle_vms)} idle VMs across all subscriptions")
            
        except Exception as e:
            logger.error(f"Error detecting idle resources: {e}")
            raise
    
    async def _find_orphaned_resources(self):
        """Find orphaned disks and other unattached resources."""
        logger.info("Finding orphaned resources...")
        
        try:
            orphaned_disks = []
            target_subscriptions = self.config.target_subscriptions or [self.config.subscription_id]
            
            for subscription_id in target_subscriptions:
                try:
                    compute_client = self.azure_client.get_compute_client(subscription_id)
                    
                    # This would need to be implemented in the enhanced client
                    # For now, using placeholder logic
                    disks = []  # compute_client.disks.list()
                    
                    for disk in disks:
                        if not hasattr(disk, 'managed_by') or disk.managed_by is None:
                            orphaned_disk = {
                                "subscription_id": subscription_id,
                                "disk_id": disk.id,
                                "disk_name": disk.name,
                                "size_gb": getattr(disk, 'disk_size_gb', 0),
                                "sku": getattr(disk.sku, 'name', 'Unknown') if hasattr(disk, 'sku') else 'Unknown',
                                "estimated_monthly_cost": self._estimate_disk_cost(getattr(disk, 'disk_size_gb', 0), getattr(disk.sku, 'name', 'Standard_LRS') if hasattr(disk, 'sku') else 'Standard_LRS')
                            }
                            orphaned_disks.append(orphaned_disk)
                            
                except Exception as e:
                    logger.error(f"Error checking orphaned disks in subscription {subscription_id}: {e}")
            
            self.optimization_results["orphaned_disks"] = orphaned_disks
            logger.info(f"Found {len(orphaned_disks)} orphaned disks")
            
        except Exception as e:
            logger.error(f"Error finding orphaned resources: {e}")
            raise
    
    def _estimate_disk_cost(self, size_gb: int, sku: str) -> float:
        """Estimate monthly cost for a disk based on size and SKU."""
        # Simplified cost estimation - replace with actual Azure pricing
        cost_per_gb = {
            'Standard_LRS': 0.045,
            'Standard_ZRS': 0.054,
            'Premium_LRS': 0.15,
            'StandardSSD_LRS': 0.075
        }
        
        rate = cost_per_gb.get(sku, 0.045)  # Default to Standard_LRS
        return size_gb * rate
    
    async def _check_policy_compliance(self):
        """Check Azure Policy compliance, tagging compliance, and cost governance."""
        if not self.config.policy.enable_azure_policy:
            return
        
        logger.info("Checking Azure Policy compliance, tagging compliance, and cost governance...")
        
        try:
            from src.tagging_compliance import TaggingComplianceChecker
            
            violations = []
            tagging_violations = []
            governance_violations = []
            target_subscriptions = self.config.target_subscriptions or [self.config.subscription_id]
            
            # Initialize tagging compliance checker for enhanced governance
            compliance_checker = TaggingComplianceChecker(
                primary_subscription_id=self.config.subscription_id,
                target_subscriptions=target_subscriptions
            )
            
            # Define required tags from policy configuration
            required_tags = self.config.policy.required_tags or [
                "CostCenter", "Environment", "Owner", "Project", "BusinessUnit"
            ]
            
            # Check cost center compliance if configured
            cost_centers = getattr(self.config, 'cost_centers', {})
            if cost_centers:
                logger.info("Checking cost center compliance...")
                cost_center_compliance = await compliance_checker.check_cost_center_compliance(cost_centers)
                
                self.optimization_results["cost_center_compliance"] = cost_center_compliance
                
                # Add cost center violations to main violations list
                governance_violations.extend(cost_center_compliance.get("violations", []))
            
            # Check resource governance rules
            governance_rules = getattr(self.config, 'resource_governance_rules', {})
            if governance_rules:
                logger.info("Validating resource governance rules...")
                resource_violations = await compliance_checker.validate_resource_governance_rules(governance_rules)
                governance_violations.extend(resource_violations)
            
            # Enhanced tagging compliance check
            logger.info("Performing enhanced tagging compliance analysis...")
            compliance_results = await compliance_checker.get_multi_subscription_compliance()
            
            # Get cost allocation analysis
            end_date = datetime.utcnow()
            start_date = end_date - timedelta(days=30)
            cost_allocation = await compliance_checker.get_cost_allocation_by_tags(
                start_date=start_date.strftime("%Y-%m-%d"),
                end_date=end_date.strftime("%Y-%m-%d"),
                tag_name="CostCenter"
            )
            
            # Identify cost optimization opportunities from governance data
            optimization_opportunities = await compliance_checker.get_cost_optimization_opportunities(
                compliance_results, governance_violations
            )
            
            for subscription_id in target_subscriptions:
                try:
                    # Check Azure Policy compliance (existing logic)
                    compliance_data = self.azure_client.check_policy_compliance(subscription_id)
                    
                    if compliance_data.get("non_compliant_resources", 0) > 0:
                        violation = {
                            "subscription_id": subscription_id,
                            "non_compliant_resources": compliance_data["non_compliant_resources"],
                            "compliance_percentage": compliance_data["compliance_percentage"],
                            "violations": compliance_data.get("violations", [])
                        }
                        violations.append(violation)
                    
                    # Check tagging compliance (existing logic)
                    tagging_compliance = self.azure_client.check_tagging_compliance(
                        subscription_id, required_tags
                    )
                    
                    if tagging_compliance.get("non_compliant_resources", 0) > 0:
                        tagging_violation = {
                            "subscription_id": subscription_id,
                            "total_resources": tagging_compliance["total_resources"],
                            "non_compliant_resources": tagging_compliance["non_compliant_resources"],
                            "compliance_percentage": tagging_compliance["compliance_percentage"],
                            "missing_tags_summary": tagging_compliance["missing_tags_summary"]
                        }
                        tagging_violations.append(tagging_violation)
                        
                except Exception as e:
                    logger.error(f"Error checking compliance for subscription {subscription_id}: {e}")
            
            # Store all compliance and governance results
            self.optimization_results["policy_violations"] = violations
            self.optimization_results["tagging_violations"] = tagging_violations
            self.optimization_results["governance_violations"] = governance_violations
            self.optimization_results["enhanced_compliance_results"] = compliance_results
            self.optimization_results["cost_allocation_analysis"] = cost_allocation
            self.optimization_results["cost_optimization_opportunities"] = optimization_opportunities
            
            # Calculate governance compliance score
            total_violations = len(violations) + len(tagging_violations) + len(governance_violations)
            total_resources = sum([v.get("total_resources", 0) for v in tagging_violations])
            
            if total_resources > 0:
                governance_score = max(0, 100 - (total_violations / total_resources * 100))
                self.optimization_results["governance_compliance_score"] = governance_score
            
            # Add potential savings from governance opportunities
            governance_savings = optimization_opportunities.get("total_potential_savings", 0)
            self.optimization_results["total_potential_savings"] += governance_savings
            
            logger.info(f"Found policy violations in {len(violations)} subscriptions")
            logger.info(f"Found tagging violations in {len(tagging_violations)} subscriptions")
            logger.info(f"Found {len(governance_violations)} governance violations")
            logger.info(f"Identified ${governance_savings:,.2f} in governance-related potential savings")
            
        except Exception as e:
            logger.error(f"Error checking policy compliance: {e}")
            raise
    
    def _generate_governance_alerts(self) -> List[Dict[str, Any]]:
        """Generate cost governance alerts based on compliance results."""
        alerts = []
        
        # Check governance violations for critical alerts
        governance_violations = self.optimization_results.get("governance_violations", [])
        for violation in governance_violations[:10]:  # Top 10 critical violations
            if violation.severity == "critical":
                alerts.append({
                    "type": "governance_critical",
                    "title": f"Critical Cost Governance Violation",
                    "description": violation.description,
                    "resource": violation.resource_id,
                    "recommended_action": violation.recommended_action,
                    "potential_impact": violation.estimated_cost_impact,
                    "severity": "high"
                })
        
        # Check budget compliance
        compliance_score = self.optimization_results.get("governance_compliance_score", 100)
        if compliance_score < 80:
            alerts.append({
                "type": "governance_score",
                "title": "Low Cost Governance Compliance Score",
                "description": f"Governance compliance is at {compliance_score:.1f}%, below the recommended 80%",
                "recommended_action": "Review and address cost governance violations",
                "severity": "medium"
            })
        
        # Check for high-impact cost optimization opportunities
        opportunities = self.optimization_results.get("cost_optimization_opportunities", {})
        high_impact_savings = opportunities.get("high_impact_resources", [])
        if high_impact_savings:
            total_high_impact = sum([r.get("potential_savings", 0) for r in high_impact_savings])
            alerts.append({
                "type": "cost_opportunity",
                "title": "High-Impact Cost Optimization Opportunities",
                "description": f"${total_high_impact:,.2f} in potential monthly savings from {len(high_impact_savings)} resources",
                "recommended_action": "Prioritize optimization of high-impact resources",
                "severity": "medium"
            })
        
        return alerts
    
    def _generate_governance_report(self) -> Dict[str, Any]:
        """Generate comprehensive cost governance report."""
        return {
            "governance_summary": {
                "compliance_score": self.optimization_results.get("governance_compliance_score", 0),
                "total_violations": len(self.optimization_results.get("governance_violations", [])),
                "critical_violations": len([v for v in self.optimization_results.get("governance_violations", []) if v.severity == "critical"]),
                "total_potential_savings": self.optimization_results.get("cost_optimization_opportunities", {}).get("total_potential_savings", 0)
            },
            "cost_allocation": {
                "compliant_resources": self.optimization_results.get("cost_allocation_analysis", {}).get("compliant_resources", 0),
                "total_resources": self.optimization_results.get("cost_allocation_analysis", {}).get("total_resources", 0),
                "missing_tags": self.optimization_results.get("cost_allocation_analysis", {}).get("missing_tags", [])
            },
            "governance_violations": self.optimization_results.get("governance_violations", [])[:20],  # Top 20 violations
            "optimization_opportunities": self.optimization_results.get("cost_optimization_opportunities", {}),
            "alerts": self._generate_governance_alerts()
        }
    
    async def _analyze_cost_allocation(self, start_date: str, end_date: str):
        """Analyze cost allocation by tags for chargeback reporting."""
        logger.info("Analyzing cost allocation by tags...")
        
        try:
            # Analyze by cost center tag
            cost_center_allocation = self.azure_client.get_cost_allocation_by_tags(
                start_date=start_date,
                end_date=end_date,
                tag_name="CostCenter"
            )
            
            # Analyze by environment tag
            environment_allocation = self.azure_client.get_cost_allocation_by_tags(
                start_date=start_date,
                end_date=end_date,
                tag_name="Environment"
            )
            
            self.optimization_results["cost_allocation"] = {
                "by_cost_center": cost_center_allocation,
                "by_environment": environment_allocation
            }
            
            logger.info("Cost allocation analysis completed")
            
        except Exception as e:
            logger.error(f"Error analyzing cost allocation: {e}")
            raise
    
    def _generate_recommendations(self):
        """Generate optimization recommendations based on analysis results."""
        recommendations = []
        total_savings = 0.0
        
        # Recommendations for idle VMs
        for vm in self.optimization_results["idle_vms"]:
            recommendation = {
                "type": "idle_vm",
                "resource_id": vm["resource_id"],
                "subscription_id": vm["subscription_id"],
                "description": f"VM '{vm.get('computer', 'Unknown')}' has low CPU utilization ({vm.get('average_cpu', 0):.1f}%)",
                "recommendation": "Consider rightsizing, deallocating during off-hours, or migrating workload",
                "potential_monthly_savings": vm.get("estimated_monthly_savings", 0),
                "priority": "medium"
            }
            recommendations.append(recommendation)
            total_savings += vm.get("estimated_monthly_savings", 0)
        
        # Recommendations for orphaned disks
        for disk in self.optimization_results["orphaned_disks"]:
            recommendation = {
                "type": "orphaned_disk",
                "resource_id": disk["disk_id"],
                "subscription_id": disk["subscription_id"],
                "description": f"Unattached disk '{disk['disk_name']}' ({disk['size_gb']}GB)",
                "recommendation": "Delete if no longer needed or attach to appropriate VM",
                "potential_monthly_savings": disk.get("estimated_monthly_cost", 0),
                "priority": "high"
            }
            recommendations.append(recommendation)
            total_savings += disk.get("estimated_monthly_cost", 0)
        
        # Recommendations for cost anomalies
        for anomaly in self.optimization_results["cost_anomalies"]:
            if anomaly["potential_savings"] > 50:  # Only flag significant anomalies
                recommendation = {
                    "type": "cost_anomaly",
                    "resource_id": anomaly["resource_id"],
                    "subscription_id": anomaly["subscription_id"],
                    "description": f"Cost anomaly detected: {anomaly['anomaly_factor']:.1f}x normal cost",
                    "recommendation": "Investigate unexpected cost increase and optimize resource usage",
                    "potential_monthly_savings": anomaly["potential_savings"],
                    "priority": "critical" if anomaly["anomaly_factor"] > 3 else "high"
                }
                recommendations.append(recommendation)
                total_savings += anomaly["potential_savings"]
        
        # Recommendations for tagging violations
        for violation in self.optimization_results.get("tagging_violations", []):
            if violation["compliance_percentage"] < 80:  # Less than 80% compliance
                recommendation = {
                    "type": "tagging_compliance",
                    "subscription_id": violation["subscription_id"],
                    "description": f"Poor tagging compliance: {violation['compliance_percentage']:.1f}% of resources properly tagged",
                    "recommendation": "Implement Azure Policy for required tags and bulk-tag existing resources",
                    "potential_cost_visibility": "High - improves cost allocation and chargeback accuracy",
                    "priority": "high" if violation["compliance_percentage"] < 50 else "medium",
                    "affected_resources": violation["non_compliant_resources"]
                }
                recommendations.append(recommendation)
            
            # Specific recommendations for most common missing tags
            missing_tags = violation.get("missing_tags_summary", {})
            for tag_name, missing_count in missing_tags.items():
                if missing_count > 10:  # More than 10 resources missing this tag
                    recommendation = {
                        "type": "missing_required_tag",
                        "subscription_id": violation["subscription_id"],
                        "description": f"{missing_count} resources missing required '{tag_name}' tag",
                        "recommendation": f"Create Azure Policy to enforce '{tag_name}' tag and implement bulk tagging process",
                        "potential_cost_visibility": f"Medium - improves cost allocation for {tag_name}",
                        "priority": "medium",
                        "affected_resources": missing_count
                    }
                    recommendations.append(recommendation)
        
        self.optimization_results["recommendations"] = recommendations
        self.optimization_results["total_potential_savings"] = total_savings
        
        logger.info(f"Generated {len(recommendations)} recommendations with ${total_savings:,.2f} potential monthly savings")
    
    async def _send_alerts(self):
        """Send notifications for significant findings."""
        if not self.notification_manager:
            return
        
        logger.info("Sending alert notifications...")
        
        alerts_sent = 0
        
        # Send alerts for critical cost anomalies
        for anomaly in self.optimization_results["cost_anomalies"]:
            if anomaly["anomaly_factor"] > 2.0:  # More than 2x normal cost
                alert = create_cost_anomaly_alert(
                    subscription_id=anomaly["subscription_id"],
                    resource_id=anomaly["resource_id"],
                    current_cost=anomaly["current_cost"],
                    expected_cost=anomaly["baseline_cost"]
                )
                
                await self.notification_manager.send_alert(alert)
                alerts_sent += 1
        
        # Send alerts for expensive idle resources
        for vm in self.optimization_results["idle_vms"]:
            monthly_cost = vm.get("estimated_monthly_savings", 0)
            if monthly_cost > 200:  # Alert for expensive idle VMs
                alert = create_idle_resource_alert(
                    subscription_id=vm["subscription_id"],
                    resource_id=vm["resource_id"],
                    resource_type="Virtual Machine",
                    monthly_cost=monthly_cost
                )
                
                await self.notification_manager.send_alert(alert)
                alerts_sent += 1
        
        # Send governance alerts
        governance_alerts = self._generate_governance_alerts()
        for alert in governance_alerts:
            if alert["severity"] in ["high", "critical"]:
                governance_alert = {
                    "type": "governance_violation",
                    "title": alert["title"],
                    "description": alert["description"],
                    "severity": alert["severity"],
                    "recommended_action": alert.get("recommended_action", ""),
                    "resource_id": alert.get("resource", ""),
                    "potential_impact": alert.get("potential_impact", 0),
                    "timestamp": datetime.now().isoformat()
                }
                
                await self.notification_manager.send_alert(governance_alert)
                alerts_sent += 1
        
        logger.info(f"Sent {alerts_sent} alert notifications (including governance alerts)")
    
    async def _execute_automated_actions(self):
        """Execute automated optimization actions if enabled."""
        logger.info("Checking for automated actions to execute...")
        
        actions_executed = 0
        
        # Note: Actual implementation would need careful approval workflows
        # and safety checks before executing any automated actions
        
        if self.config.auto_shutdown_idle_vms:
            # Placeholder for VM shutdown automation
            logger.info("Auto-shutdown of idle VMs is enabled but requires approval workflow implementation")
        
        if self.config.auto_delete_orphaned_disks:
            # Placeholder for disk deletion automation
            logger.info("Auto-delete of orphaned disks is enabled but requires approval workflow implementation")
        
        logger.info(f"Executed {actions_executed} automated actions")
    
    def _save_results(self):
        """Save optimization results to file."""
        try:
            output_path = Path(self.config.output_path)
            output_path.parent.mkdir(parents=True, exist_ok=True)
            
            with open(output_path, 'w') as f:
                json.dump(self.optimization_results, f, indent=2, default=str)
            
            logger.info(f"Optimization results saved to {output_path}")
            
        except Exception as e:
            logger.error(f"Error saving results: {e}")

# Main execution function for backward compatibility
async def main():
    """Main function for running the enhanced cost optimizer."""
    try:
        config = EnhancedConfig()
        optimizer = EnhancedCostOptimizer(config)
        
        results = await optimizer.run_comprehensive_analysis()
        
        print(f"\\n=== Cost Optimization Analysis Complete ===")
        print(f"Subscriptions analyzed: {len(results['subscriptions_analyzed'])}")
        print(f"Idle VMs found: {len(results['idle_vms'])}")
        print(f"Orphaned disks found: {len(results['orphaned_disks'])}")
        print(f"Cost anomalies detected: {len(results['cost_anomalies'])}")
        print(f"Policy violations: {len(results.get('policy_violations', []))}")
        print(f"Tagging violations: {len(results.get('tagging_violations', []))}")
        print(f"Total recommendations: {len(results['recommendations'])}")
        print(f"Potential monthly savings: ${results['total_potential_savings']:,.2f}")
        print(f"Results saved to: {config.output_path}")
        
    except Exception as e:
        logger.error(f"Error running cost optimizer: {e}")
        raise

if __name__ == "__main__":
    asyncio.run(main())