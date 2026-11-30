# LLM-based ticket classifier with structured output
import json
import time
from typing import Dict, List, Optional
from datetime import datetime

import anthropic
import openai
from pydantic import ValidationError
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

from app.config import get_settings
from app.schemas import (
    TicketInput,
    ClassificationResult,
    TicketType,
    Urgency,
    ProductArea,
    ExtractedEntities,
    KBSuggestion,
)
from app.models import KBArticle
from app.utils.logging import get_logger

logger = get_logger(__name__)
settings = get_settings()


class ClassifierError(Exception):
    pass


class Classifier:
    """Classifies support tickets using LLM with structured output"""

    SYSTEM_PROMPT = """You are an expert support ticket triage system for a B2B SaaS company.
Your job is to classify incoming tickets, extract key entities, and suggest relevant knowledge base articles.

## Classification Taxonomy

**Ticket Type** (choose ONE):
- bug: Something is broken, error, not working as expected
- billing: Invoice, payment, subscription, pricing, refund
- feature_request: New capability, enhancement, "would be nice if"
- question: How-to, clarification, documentation request
- other: Anything that doesn't fit above

**Urgency** (choose ONE):
- low: General question, no timeline pressure
- medium: Issue affecting workflow, no hard deadline
- high: Blocking work, deadline mentioned, multiple users affected
- critical: Production down, data loss, security issue, SLA breach

**Product Area** (choose ONE):
authentication, billing, dashboards, integrations, notifications, reporting, api, mobile, settings, onboarding, performance, other

## Entity Extraction
Extract these if present:
- account_name: Customer company name
- error_code: HTTP codes, error messages, stack trace snippets
- feature: Specific feature mentioned
- deadline_mentioned: true/false if user mentions urgency/timeline
- mentioned_users: Any @mentions or specific user names
- mentioned_integrations: Third-party tools (Salesforce, Slack, Jira, etc.)

## Output Requirements
Return VALID JSON matching the exact schema. No extra text.
Confidence should reflect how certain you are (0.0-1.0).
"""

    FEW_SHOT_EXAMPLES = [
        {
            "input": {
                "subject": "500 error when exporting dashboard to PDF",
                "body": "Hi, when I click Export → PDF on the new dashboard, it spins for 30s then shows a 500 error. This is blocking our board meeting tomorrow. Account: Acme Corp (acme@example.com)",
                "metadata": {"plan": "Enterprise"}
            },
            "output": {
                "ticket_type": "bug",
                "urgency": "high",
                "product_area": "dashboards",
                "confidence": 0.95,
                "entities": {
                    "account_name": "Acme Corp",
                    "error_code": "500",
                    "feature": "PDF export",
                    "deadline_mentioned": True,
                    "mentioned_users": [],
                    "mentioned_integrations": []
                },
                "kb_suggestions": [],
                "suggested_team": "engineering",
                "auto_routable": True,
                "reasoning": "Clear bug report with error code, high urgency due to deadline, dashboard product area"
            }
        },
        {
            "input": {
                "subject": "Question about invoice #INV-12345",
                "body": "Hi team, I noticed a charge on our latest invoice for 'Additional Seats' but we didn't add any users last month. Can you explain? Account: Globex Inc",
                "metadata": {"plan": "Pro"}
            },
            "output": {
                "ticket_type": "billing",
                "urgency": "medium",
                "product_area": "billing",
                "confidence": 0.92,
                "entities": {
                    "account_name": "Globex Inc",
                    "error_code": None,
                    "feature": "invoice",
                    "deadline_mentioned": False,
                    "mentioned_users": [],
                    "mentioned_integrations": []
                },
                "kb_suggestions": [],
                "suggested_team": "finance",
                "auto_routable": True,
                "reasoning": "Billing inquiry about specific invoice, medium urgency, billing product area"
            }
        },
        {
            "input": {
                "subject": "Feature request: Dark mode for mobile app",
                "body": "Would love to see a dark mode option in the mobile app. Our team works late and it would be easier on the eyes. Thanks!",
                "metadata": {"plan": "Free"}
            },
            "output": {
                "ticket_type": "feature_request",
                "urgency": "low",
                "product_area": "mobile",
                "confidence": 0.88,
                "entities": {
                    "account_name": None,
                    "error_code": None,
                    "feature": "dark mode",
                    "deadline_mentioned": False,
                    "mentioned_users": [],
                    "mentioned_integrations": []
                },
                "kb_suggestions": [],
                "suggested_team": "product",
                "auto_routable": True,
                "reasoning": "Clear feature request for mobile dark mode, low urgency, mobile product area"
            }
        }
    ]

    def __init__(self):
        self.anthropic_client = None
        self.openai_client = None
        self._init_clients()

    def _init_clients(self):
        if settings.ANTHROPIC_API_KEY:
            self.anthropic_client = anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY)
        if settings.OPENAI_API_KEY:
            self.openai_client = openai.OpenAI(api_key=settings.OPENAI_API_KEY)

    def _build_messages(self, ticket: TicketInput) -> List[Dict]:
        """Build messages with few-shot examples for prompt caching"""
        messages = []

        # Add few-shot examples as alternating user/assistant
        for ex in self.FEW_SHOT_EXAMPLES:
            messages.append({
                "role": "user",
                "content": f"Subject: {ex['input']['subject']}\nBody: {ex['input']['body']}\nMetadata: {json.dumps(ex['input']['metadata'])}"
            })
            messages.append({
                "role": "assistant",
                "content": json.dumps(ex['output'])
            })

        # Add actual ticket
        messages.append({
            "role": "user",
            "content": f"Subject: {ticket.subject}\nBody: {ticket.body}\nMetadata: {json.dumps(ticket.metadata)}"
        })

        return messages

    @retry(
        wait=wait_exponential(multiplier=1, min=2, max=10),
        stop=stop_after_attempt(3),
        retry=retry_if_exception_type((anthropic.RateLimitError, anthropic.APITimeoutError, openai.RateLimitError, openai.APITimeoutError)),
        reraise=True
    )
    def _call_anthropic(self, messages: List[Dict]) -> Dict:
        response = self.anthropic_client.messages.create(
            model=settings.CLASSIFIER_MODEL,
            system=self.SYSTEM_PROMPT,
            messages=messages,
            max_tokens=settings.MAX_TOKENS,
            temperature=settings.TEMPERATURE,
        )
        return json.loads(response.content[0].text)

    @retry(
        wait=wait_exponential(multiplier=1, min=2, max=10),
        stop=stop_after_attempt(3),
        retry=retry_if_exception_type((openai.RateLimitError, openai.APITimeoutError)),
        reraise=True
    )
    def _call_openai(self, messages: List[Dict]) -> Dict:
        response = self.openai_client.chat.completions.create(
            model=settings.CLASSIFIER_FALLBACK_MODEL,
            messages=[
                {"role": "system", "content": self.SYSTEM_PROMPT},
                *messages
            ],
            max_tokens=settings.MAX_TOKENS,
            temperature=settings.TEMPERATURE,
            response_format={"type": "json_object"}
        )
        return json.loads(response.choices[0].message.content)

    def classify(self, ticket: TicketInput, kb_suggestions: List[KBSuggestion] = None) -> ClassificationResult:
        """Classify a single ticket"""
        start_time = time.time()

        messages = self._build_messages(ticket)

        # Try primary provider
        try:
            if settings.CLASSIFIER_PROVIDER == "anthropic" and self.anthropic_client:
                raw_result = self._call_anthropic(messages)
                model_used = settings.CLASSIFIER_MODEL
            elif self.openai_client:
                raw_result = self._call_openai(messages)
                model_used = settings.CLASSIFIER_FALLBACK_MODEL
            else:
                raise ClassifierError("No LLM provider configured")
        except Exception as e:
            logger.error(f"LLM classification failed: {e}")
            raise ClassifierError(f"Classification failed: {e}")

        # Validate and enrich
        try:
            raw_result["kb_suggestions"] = [s.model_dump() for s in (kb_suggestions or [])]
            raw_result["model_used"] = model_used
            raw_result["processed_at"] = datetime.utcnow()

            result = ClassificationResult(**raw_result)
        except ValidationError as e:
            logger.error(f"Invalid classification output: {e}")
            raise ClassifierError(f"Invalid model output: {e}")

        latency_ms = int((time.time() - start_time) * 1000)
        logger.info(
            "ticket_classified",
            ticket_id=ticket.ticket_id,
            type=result.ticket_type,
            urgency=result.urgency,
            confidence=result.confidence,
            auto_routable=result.auto_routable,
            latency_ms=latency_ms,
        )

        return result


# Singleton instance
_classifier: Optional[Classifier] = None


def get_classifier() -> Classifier:
    global _classifier
    if _classifier is None:
        _classifier = Classifier()
    return _classifier