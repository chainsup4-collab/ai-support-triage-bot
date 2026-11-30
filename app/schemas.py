# Pydantic schemas for request/response validation and internal data models
from datetime import datetime
from typing import Dict, List, Optional, Any, Literal
from pydantic import BaseModel, Field, ConfigDict
from enum import Enum


# --- Enums ---

class TicketType(str, Enum):
    BUG = "bug"
    BILLING = "billing"
    FEATURE_REQUEST = "feature_request"
    QUESTION = "question"
    OTHER = "other"


class Urgency(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class ProductArea(str, Enum):
    AUTHENTICATION = "authentication"
    BILLING = "billing"
    DASHBOARDS = "dashboards"
    INTEGRATIONS = "integrations"
    NOTIFICATIONS = "notifications"
    REPORTING = "reporting"
    API = "api"
    MOBILE = "mobile"
    SETTINGS = "settings"
    ONBOARDING = "onboarding"
    PERFORMANCE = "performance"
    OTHER = "other"


class TicketSource(str, Enum):
    EMAIL = "email"
    INTERCOM = "intercom"
    WEB_FORM = "web_form"
    SLACK = "slack"
    API = "api"


class ReviewStatus(str, Enum):
    PENDING = "pending"
    IN_REVIEW = "in_review"
    RESOLVED = "resolved"
    ESCALATED = "escalated"


# --- Input Schemas ---

class TicketInput(BaseModel):
    """Incoming ticket from any source"""
    model_config = ConfigDict(extra="forbid")

    ticket_id: str = Field(..., min_length=1, max_length=100)
    source: TicketSource
    subject: str = Field(..., min_length=1, max_length=500)
    body: str = Field(..., min_length=1, max_length=10000)
    user_email: str = Field(..., pattern=r"^[^@]+@[^@]+\.[^@]+$")
    submitted_at: Optional[datetime] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


class BatchTicketInput(BaseModel):
    tickets: List[TicketInput]


# --- Classification & Extraction Schemas ---

class ExtractedEntities(BaseModel):
    model_config = ConfigDict(extra="forbid")

    account_name: Optional[str] = None
    error_code: Optional[str] = None
    feature: Optional[str] = None
    deadline_mentioned: bool = False
    mentioned_users: List[str] = Field(default_factory=list)
    mentioned_integrations: List[str] = Field(default_factory=list)
    custom_fields: Dict[str, Any] = Field(default_factory=dict)


class KBSuggestion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    article_id: str
    title: str
    relevance: float = Field(..., ge=0.0, le=1.0)
    snippet: Optional[str] = None


class ClassificationResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticket_type: TicketType
    urgency: Urgency
    product_area: ProductArea
    confidence: float = Field(..., ge=0.0, le=1.0)
    entities: ExtractedEntities
    kb_suggestions: List[KBSuggestion] = Field(default_factory=list)
    suggested_team: str
    auto_routable: bool
    reasoning: Optional[str] = None
    model_used: str
    processed_at: datetime = Field(default_factory=datetime.utcnow)


# --- Internal/DB Schemas ---

class TicketRecord(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)

    id: int
    ticket_id: str
    source: TicketSource
    subject: str
    body: str
    user_email: str
    submitted_at: datetime
    metadata: Dict[str, Any]
    created_at: datetime
    updated_at: datetime


class ClassificationRecord(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)

    id: int
    ticket_id: str
    ticket_type: TicketType
    urgency: Urgency
    product_area: ProductArea
    confidence: float
    entities: Dict[str, Any]
    kb_suggestions: List[Dict[str, Any]]
    suggested_team: str
    auto_routable: bool
    model_used: str
    reasoning: Optional[str]
    reviewed: bool = False
    reviewer_id: Optional[str] = None
    reviewer_decision: Optional[str] = None  # agreed, corrected
    created_at: datetime


class ReviewQueueItem(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)

    id: int
    ticket_id: str
    classification: ClassificationRecord
    status: ReviewStatus = ReviewStatus.PENDING
    assigned_to: Optional[str] = None
    priority: int = 0  # Higher = more urgent
    created_at: datetime
    updated_at: datetime
    resolved_at: Optional[datetime] = None


class KBArticle(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)

    id: int
    article_id: str
    title: str
    content: str
    tags: List[str] = Field(default_factory=list)
    product_areas: List[ProductArea] = Field(default_factory=list)
    ticket_types: List[TicketType] = Field(default_factory=list)
    embedding: Optional[List[float]] = None
    created_at: datetime
    updated_at: datetime


# --- API Response Schemas ---

class HealthResponse(BaseModel):
    status: str
    version: str
    database: str
    redis: str


class WebhookResponse(BaseModel):
    accepted: bool
    ticket_id: str
    classification: Optional[ClassificationResult] = None
    review_required: bool = False
    message: str


class ReviewActionInput(BaseModel):
    action: Literal["agree", "correct"]
    corrected_classification: Optional[ClassificationResult] = None
    reviewer_id: str
    notes: Optional[str] = None


class MetricsSummary(BaseModel):
    period: str
    total_tickets: int
    auto_routed: int
    reviewed: int
    avg_confidence: float
    routing_accuracy: Optional[float] = None
    type_distribution: Dict[str, int]
    urgency_distribution: Dict[str, int]
    product_area_distribution: Dict[str, int]
    avg_processing_time_ms: float