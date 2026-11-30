# Routing logic for classified tickets
from typing import Dict, Optional
from app.config import get_settings
from app.schemas import ClassificationResult, TicketType
from app.utils.logging import get_logger

logger = get_logger(__name__)
settings = get_settings()


class Router:
    """Determine routing for classified tickets"""

    def __init__(self):
        self.routing_map = settings.routing_map

    def route(self, classification: ClassificationResult) -> Dict:
        """
        Determine routing destination and actions for a classification.
        Returns routing decision with destination and metadata.
        """
        team = self.routing_map.get(classification.ticket_type.value, "support")

        # Override for critical urgency
        if classification.urgency.value == "critical":
            team = "engineering"  # Critical always goes to engineering first

        # Determine if auto-routable
        auto_routable = (
            classification.confidence >= settings.CONFIDENCE_THRESHOLD
            and classification.ticket_type != TicketType.OTHER
        )

        # Build routing decision
        decision = {
            "team": team,
            "auto_routable": auto_routable,
            "priority": self._calculate_priority(classification),
            "sla_hours": self._get_sla_hours(classification.urgency),
            "escalation_path": self._get_escalation_path(team),
            "tags": self._generate_tags(classification),
        }

        logger.info(
            "routing_decision",
            ticket_type=classification.ticket_type,
            urgency=classification.urgency,
            team=team,
            auto_routable=auto_routable,
        )

        return decision

    def _calculate_priority(self, classification: ClassificationResult) -> int:
        """Calculate numeric priority (higher = more urgent)"""
        urgency_scores = {
            "low": 1,
            "medium": 2,
            "high": 3,
            "critical": 4,
        }
        type_scores = {
            "bug": 2,
            "billing": 1,
            "feature_request": 0,
            "question": 0,
            "other": 0,
        }
        base = urgency_scores.get(classification.urgency.value, 1)
        type_bonus = type_scores.get(classification.ticket_type.value, 0)
        confidence_bonus = int(classification.confidence * 2)
        return base * 10 + type_bonus + confidence_bonus

    def _get_sla_hours(self, urgency) -> int:
        sla_map = {
            "low": 72,
            "medium": 24,
            "high": 4,
            "critical": 1,
        }
        return sla_map.get(urgency.value, 24)

    def _get_escalation_path(self, team: str) -> list:
        escalation = {
            "engineering": ["engineering_lead", "cto"],
            "finance": ["finance_lead", "cfo"],
            "product": ["product_lead", "cpo"],
            "support": ["support_lead", "support_manager"],
        }
        return escalation.get(team, ["support_lead"])

    def _generate_tags(self, classification: ClassificationResult) -> list:
        tags = [
            f"type:{classification.ticket_type.value}",
            f"urgency:{classification.urgency.value}",
            f"area:{classification.product_area.value}",
        ]
        if classification.entities.account_name:
            tags.append(f"account:{classification.entities.account_name.lower().replace(' ', '-')}")
        if classification.entities.error_code:
            tags.append(f"error:{classification.entities.error_code}")
        return tags


# Singleton
_router = None


def get_router() -> Router:
    global _router
    if _router is None:
        _router = Router()
    return _router