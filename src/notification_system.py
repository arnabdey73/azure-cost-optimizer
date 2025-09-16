# Webhook notification system for cost optimization alerts
# src/notification_system.py

import os
import json
import logging
import requests
import asyncio
from typing import Dict, List, Optional, Any, Union
from dataclasses import dataclass, asdict
from abc import ABC, abstractmethod
from datetime import datetime
import hashlib
import hmac

logger = logging.getLogger(__name__)

@dataclass
class CostAlert:
    """Data class for cost alert information"""
    alert_id: str
    alert_type: str  # "cost_anomaly", "budget_exceeded", "idle_resource", "policy_violation"
    subscription_id: str
    resource_id: Optional[str]
    description: str
    severity: str  # "low", "medium", "high", "critical"
    cost_impact: Optional[float]
    currency: str = "USD"
    timestamp: datetime = None
    recommendation: Optional[str] = None
    metadata: Dict[str, Any] = None

    def __post_init__(self):
        if self.timestamp is None:
            self.timestamp = datetime.utcnow()
        if self.metadata is None:
            self.metadata = {}

class WebhookNotifier(ABC):
    """Abstract base class for webhook notifications"""
    
    def __init__(self, webhook_url: str, secret: Optional[str] = None):
        self.webhook_url = webhook_url
        self.secret = secret
    
    @abstractmethod
    def format_message(self, alert: CostAlert) -> Dict[str, Any]:
        """Format alert data for specific webhook type"""
        pass
    
    def _generate_signature(self, payload: str) -> str:
        """Generate HMAC signature for webhook verification"""
        if not self.secret:
            return ""
        
        signature = hmac.new(
            self.secret.encode('utf-8'),
            payload.encode('utf-8'),
            hashlib.sha256
        ).hexdigest()
        return f"sha256={signature}"
    
    async def send_notification(self, alert: CostAlert) -> bool:
        """Send notification to webhook endpoint"""
        try:
            message = self.format_message(alert)
            payload = json.dumps(message)
            
            headers = {
                'Content-Type': 'application/json',
                'User-Agent': 'Azure-Cost-Optimizer/1.0'
            }
            
            # Add signature if secret is configured
            if self.secret:
                headers['X-Hub-Signature-256'] = self._generate_signature(payload)
            
            response = requests.post(
                self.webhook_url,
                data=payload,
                headers=headers,
                timeout=30
            )
            
            if response.status_code in [200, 201, 204]:
                logger.info(f"Successfully sent {alert.alert_type} notification to {self.webhook_url}")
                return True
            else:
                logger.error(f"Failed to send notification: HTTP {response.status_code} - {response.text}")
                return False
                
        except Exception as e:
            logger.error(f"Error sending webhook notification: {e}")
            return False

class SlackNotifier(WebhookNotifier):
    """Slack webhook notifier"""
    
    def __init__(self, webhook_url: str, channel: Optional[str] = None, username: str = "Cost Optimizer"):
        super().__init__(webhook_url)
        self.channel = channel
        self.username = username
    
    def format_message(self, alert: CostAlert) -> Dict[str, Any]:
        """Format alert as Slack message"""
        
        # Color coding based on severity
        color_map = {
            "low": "good",
            "medium": "warning", 
            "high": "danger",
            "critical": "#ff0000"
        }
        
        # Emoji based on alert type
        emoji_map = {
            "cost_anomaly": "📈",
            "budget_exceeded": "💰",
            "idle_resource": "😴",
            "policy_violation": "🚫"
        }
        
        emoji = emoji_map.get(alert.alert_type, "⚠️")
        color = color_map.get(alert.severity, "warning")
        
        fields = [
            {
                "title": "Subscription",
                "value": alert.subscription_id,
                "short": True
            },
            {
                "title": "Alert Type",
                "value": alert.alert_type.replace("_", " ").title(),
                "short": True
            },
            {
                "title": "Severity",
                "value": alert.severity.upper(),
                "short": True
            }
        ]
        
        if alert.cost_impact:
            fields.append({
                "title": "Cost Impact",
                "value": f"${alert.cost_impact:,.2f} {alert.currency}",
                "short": True
            })
        
        if alert.resource_id:
            fields.append({
                "title": "Resource",
                "value": alert.resource_id.split('/')[-1],  # Extract resource name
                "short": False
            })
        
        if alert.recommendation:
            fields.append({
                "title": "Recommendation",
                "value": alert.recommendation,
                "short": False
            })
        
        message = {
            "username": self.username,
            "attachments": [{
                "color": color,
                "title": f"{emoji} {alert.description}",
                "fields": fields,
                "footer": "Azure Cost Optimizer",
                "ts": int(alert.timestamp.timestamp())
            }]
        }
        
        if self.channel:
            message["channel"] = self.channel
        
        return message

class TeamsNotifier(WebhookNotifier):
    """Microsoft Teams webhook notifier"""
    
    def format_message(self, alert: CostAlert) -> Dict[str, Any]:
        """Format alert as Teams adaptive card"""
        
        # Color coding based on severity
        color_map = {
            "low": "Good",
            "medium": "Warning",
            "high": "Attention",
            "critical": "Attention"
        }
        
        theme_color = {
            "low": "00ff00",
            "medium": "ffff00", 
            "high": "ff9900",
            "critical": "ff0000"
        }
        
        facts = [
            {"name": "Subscription", "value": alert.subscription_id},
            {"name": "Alert Type", "value": alert.alert_type.replace("_", " ").title()},
            {"name": "Severity", "value": alert.severity.upper()},
            {"name": "Timestamp", "value": alert.timestamp.strftime("%Y-%m-%d %H:%M:%S UTC")}
        ]
        
        if alert.cost_impact:
            facts.append({
                "name": "Cost Impact", 
                "value": f"${alert.cost_impact:,.2f} {alert.currency}"
            })
        
        if alert.resource_id:
            facts.append({
                "name": "Resource", 
                "value": alert.resource_id.split('/')[-1]
            })
        
        sections = [{
            "activityTitle": f"Azure Cost Optimizer Alert",
            "activitySubtitle": alert.description,
            "facts": facts,
            "markdown": True
        }]
        
        if alert.recommendation:
            sections.append({
                "activityTitle": "Recommendation",
                "text": alert.recommendation,
                "markdown": True
            })
        
        message = {
            "@type": "MessageCard",
            "@context": "https://schema.org/extensions",
            "summary": f"Cost Alert: {alert.alert_type}",
            "themeColor": theme_color.get(alert.severity, "ffff00"),
            "sections": sections
        }
        
        return message

class GenericWebhookNotifier(WebhookNotifier):
    """Generic webhook notifier for custom integrations"""
    
    def format_message(self, alert: CostAlert) -> Dict[str, Any]:
        """Format alert as generic JSON payload"""
        message = {
            "event": "cost_optimization_alert",
            "alert": asdict(alert),
            "timestamp": alert.timestamp.isoformat(),
            "source": "azure-cost-optimizer"
        }
        
        return message

class NotificationManager:
    """Manages multiple notification channels and routing"""
    
    def __init__(self):
        self.notifiers: Dict[str, WebhookNotifier] = {}
        self.routing_rules: Dict[str, List[str]] = {}  # alert_type -> list of notifier names
    
    def add_slack_notifier(self, name: str, webhook_url: str, channel: Optional[str] = None):
        """Add Slack notifier"""
        self.notifiers[name] = SlackNotifier(webhook_url, channel)
        logger.info(f"Added Slack notifier: {name}")
    
    def add_teams_notifier(self, name: str, webhook_url: str):
        """Add Teams notifier"""
        self.notifiers[name] = TeamsNotifier(webhook_url)
        logger.info(f"Added Teams notifier: {name}")
    
    def add_generic_notifier(self, name: str, webhook_url: str, secret: Optional[str] = None):
        """Add generic webhook notifier"""
        self.notifiers[name] = GenericWebhookNotifier(webhook_url, secret)
        logger.info(f"Added generic notifier: {name}")
    
    def set_routing_rule(self, alert_type: str, notifier_names: List[str]):
        """Set routing rule for alert type to specific notifiers"""
        self.routing_rules[alert_type] = notifier_names
        logger.info(f"Set routing rule for {alert_type}: {notifier_names}")
    
    def set_default_routing(self, notifier_names: List[str]):
        """Set default routing for all alert types"""
        self.routing_rules["*"] = notifier_names
        logger.info(f"Set default routing: {notifier_names}")
    
    async def send_alert(self, alert: CostAlert) -> Dict[str, bool]:
        """Send alert to appropriate notifiers based on routing rules"""
        
        # Determine which notifiers to use
        target_notifiers = []
        
        # Check for specific routing rule
        if alert.alert_type in self.routing_rules:
            target_notifiers = self.routing_rules[alert.alert_type]
        # Fall back to default routing
        elif "*" in self.routing_rules:
            target_notifiers = self.routing_rules["*"]
        # Use all notifiers if no rules defined
        else:
            target_notifiers = list(self.notifiers.keys())
        
        # Send notifications concurrently
        results = {}
        tasks = []
        
        for notifier_name in target_notifiers:
            if notifier_name in self.notifiers:
                task = self.notifiers[notifier_name].send_notification(alert)
                tasks.append((notifier_name, task))
        
        if tasks:
            for notifier_name, task in tasks:
                try:
                    result = await task
                    results[notifier_name] = result
                except Exception as e:
                    logger.error(f"Error sending to {notifier_name}: {e}")
                    results[notifier_name] = False
        
        successful_notifications = sum(1 for success in results.values() if success)
        logger.info(f"Sent alert {alert.alert_id} to {successful_notifications}/{len(results)} notifiers")
        
        return results
    
    @classmethod
    def from_config(cls, webhook_config: Dict[str, Dict[str, Any]]) -> "NotificationManager":
        """Create NotificationManager from configuration dictionary"""
        manager = cls()
        
        for name, config in webhook_config.items():
            webhook_type = config.get("type", "generic").lower()
            webhook_url = config.get("url")
            
            if not webhook_url:
                logger.warning(f"No webhook URL configured for {name}")
                continue
            
            if webhook_type == "slack":
                channel = config.get("channel")
                manager.add_slack_notifier(name, webhook_url, channel)
            elif webhook_type == "teams":
                manager.add_teams_notifier(name, webhook_url)
            else:
                secret = config.get("secret")
                manager.add_generic_notifier(name, webhook_url, secret)
        
        # Set up routing rules if specified
        routing = webhook_config.get("routing", {})
        for alert_type, notifier_names in routing.items():
            manager.set_routing_rule(alert_type, notifier_names)
        
        return manager

# Factory functions for easy integration
def create_cost_anomaly_alert(subscription_id: str, 
                            resource_id: str,
                            current_cost: float, 
                            expected_cost: float,
                            currency: str = "USD") -> CostAlert:
    """Create a cost anomaly alert"""
    
    cost_increase = current_cost - expected_cost
    severity = "critical" if cost_increase > expected_cost * 1.5 else "high"
    
    return CostAlert(
        alert_id=f"cost_anomaly_{subscription_id}_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}",
        alert_type="cost_anomaly",
        subscription_id=subscription_id,
        resource_id=resource_id,
        description=f"Cost anomaly detected: ${current_cost:,.2f} vs expected ${expected_cost:,.2f}",
        severity=severity,
        cost_impact=cost_increase,
        currency=currency,
        recommendation=f"Review resource usage for unexpected increases. Consider rightsizing or optimization.",
        metadata={
            "current_cost": current_cost,
            "expected_cost": expected_cost,
            "increase_percentage": ((current_cost - expected_cost) / expected_cost * 100) if expected_cost > 0 else 0
        }
    )

def create_idle_resource_alert(subscription_id: str,
                             resource_id: str,
                             resource_type: str,
                             monthly_cost: float,
                             currency: str = "USD") -> CostAlert:
    """Create an idle resource alert"""
    
    return CostAlert(
        alert_id=f"idle_resource_{subscription_id}_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}",
        alert_type="idle_resource",
        subscription_id=subscription_id,
        resource_id=resource_id,
        description=f"Idle {resource_type} detected with monthly cost of ${monthly_cost:,.2f}",
        severity="medium",
        cost_impact=monthly_cost,
        currency=currency,
        recommendation=f"Consider deallocating, downsizing, or deleting this idle {resource_type}.",
        metadata={
            "resource_type": resource_type,
            "monthly_cost": monthly_cost
        }
    )