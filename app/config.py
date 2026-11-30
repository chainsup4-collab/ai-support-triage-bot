# Configuration management with Pydantic Settings
from functools import lru_cache
from typing import Dict, List, Optional
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # App
    APP_NAME: str = "AI Support Triage Bot"
    APP_VERSION: str = "0.1.0"
    LOG_LEVEL: str = "INFO"
    ENVIRONMENT: str = "development"  # development, staging, production

    # Database
    DATABASE_URL: str = "postgresql://triage:triage@localhost:5432/triage"

    # Redis
    REDIS_URL: str = "redis://localhost:6379/0"

    # LLM Providers
    ANTHROPIC_API_KEY: Optional[str] = None
    OPENAI_API_KEY: Optional[str] = None

    # Classifier Settings
    CLASSIFIER_PROVIDER: str = "anthropic"  # anthropic, openai
    CLASSIFIER_MODEL: str = "claude-3-5-haiku-20241022"
    CLASSIFIER_FALLBACK_MODEL: str = "gpt-4o-mini"
    CONFIDENCE_THRESHOLD: float = 0.85
    MAX_TOKENS: int = 1000
    TEMPERATURE: float = 0.1

    # Embedding Settings
    EMBEDDING_MODEL: str = "sentence-transformers/all-MiniLM-L6-v2"
    EMBEDDING_DEVICE: str = "cpu"

    # Knowledge Base
    KB_COLLECTION_NAME: str = "support_kb"
    KB_TOP_K: int = 5
    KB_RELEVANCE_THRESHOLD: float = 0.65

    # Routing Rules (JSON string for flexibility)
    ROUTING_RULES: str = '{"bug": "engineering", "billing": "finance", "feature_request": "product", "question": "support", "other": "support"}'

    # Review Queue
    REVIEW_QUEUE_MAX_SIZE: int = 1000
    SLACK_WEBHOOK_URL: Optional[str] = None

    # Metrics
    METRICS_PORT: int = 9090

    # Rate Limiting
    WEBHOOK_RATE_LIMIT: int = 100  # requests per minute per source

    @property
    def routing_map(self) -> Dict[str, str]:
        import json
        try:
            return json.loads(self.ROUTING_RULES)
        except json.JSONDecodeError:
            return {
                "bug": "engineering",
                "billing": "finance",
                "feature_request": "product",
                "question": "support",
                "other": "support",
            }

    @property
    def label_taxonomy(self) -> Dict[str, List[str]]:
        return {
            "ticket_type": ["bug", "billing", "feature_request", "question", "other"],
            "urgency": ["low", "medium", "high", "critical"],
            "product_area": [
                "authentication",
                "billing",
                "dashboards",
                "integrations",
                "notifications",
                "reporting",
                "api",
                "mobile",
                "settings",
                "onboarding",
                "performance",
                "other",
            ],
        }


@lru_cache
def get_settings() -> Settings:
    return Settings()