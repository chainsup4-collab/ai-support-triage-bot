# Entity extraction service (can be LLM-based or rule-based)
import re
from typing import Dict, List, Optional
from app.schemas import ExtractedEntities
from app.utils.logging import get_logger

logger = get_logger(__name__)


class EntityExtractor:
    """Extract structured entities from ticket text"""

    # Patterns for common entities
    ERROR_CODE_PATTERN = re.compile(r'\b(?:error|err|exception|fail)[:\s]*(\d{3,4}|[A-Z]+_\d+|[A-Z]{2,}\d*)\b', re.IGNORECASE)
    HTTP_CODE_PATTERN = re.compile(r'\b([45]\d{2})\b')
    EMAIL_PATTERN = re.compile(r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b')
    ACCOUNT_HINT_PATTERN = re.compile(r'(?:account|customer|client|org|organization)[::\s]+([A-Za-z0-9\s&\-\.]+)', re.IGNORECASE)
    DEADLINE_PATTERN = re.compile(r'(?:deadline|urgent|asap|today|tomorrow|this week|by \w+|blocking|critical)', re.IGNORECASE)
    INTEGRATION_PATTERN = re.compile(r'\b(Salesforce|Slack|Jira|GitHub|GitLab|HubSpot|Zendesk|Intercom|AWS|GCP|Azure|Datadog|PagerDuty|Okta|Auth0)\b', re.IGNORECASE)

    def extract(self, subject: str, body: str, metadata: Dict = None) -> ExtractedEntities:
        """Extract entities from ticket text"""
        full_text = f"{subject}\n{body}"
        metadata = metadata or {}

        entities = ExtractedEntities()

        # Account name - try metadata first, then pattern
        if metadata.get("account_name"):
            entities.account_name = metadata["account_name"]
        elif metadata.get("organization"):
            entities.account_name = metadata["organization"]
        else:
            match = self.ACCOUNT_HINT_PATTERN.search(full_text)
            if match:
                entities.account_name = match.group(1).strip()[:100]

        # Error codes
        error_codes = set()
        error_codes.update(self.ERROR_CODE_PATTERN.findall(full_text))
        error_codes.update(self.HTTP_CODE_PATTERN.findall(full_text))
        if error_codes:
            entities.error_code = ", ".join(sorted(error_codes)[:5])

        # Feature mentions (heuristic: capitalized phrases near "feature", "function", "module")
        feature_matches = re.findall(r'(?:feature|function|module|component|dashboard|report|export|import|api|integration)[::\s]+([A-Za-z][A-Za-z0-9\s\-]{2,40})', full_text, re.IGNORECASE)
        if feature_matches:
            entities.feature = feature_matches[0].strip()

        # Deadline/urgency mentions
        entities.deadline_mentioned = bool(self.DEADLINE_PATTERN.search(full_text))

        # Mentioned users (from metadata or @mentions)
        if metadata.get("mentioned_users"):
            entities.mentioned_users = metadata["mentioned_users"]
        else:
            at_mentions = re.findall(r'@(\w+)', full_text)
            if at_mentions:
                entities.mentioned_users = at_mentions[:10]

        # Integrations
        integrations = self.INTEGRATION_PATTERN.findall(full_text)
        if integrations:
            entities.mentioned_integrations = list(set(integrations))

        # Custom fields from metadata
        for key, value in metadata.items():
            if key not in ["account_name", "organization", "plan", "user_id", "mentioned_users"]:
                entities.custom_fields[key] = value

        logger.debug("entities_extracted", entities=entities.model_dump())
        return entities


# Singleton
_entity_extractor = None


def get_entity_extractor() -> EntityExtractor:
    global _entity_extractor
    if _entity_extractor is None:
        _entity_extractor = EntityExtractor()
    return _entity_extractor