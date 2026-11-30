# SQLAlchemy ORM models
from datetime import datetime
from typing import Dict, List, Optional, Any
from sqlalchemy import (
    Integer,
    String,
    Text,
    DateTime,
    Float,
    Boolean,
    ForeignKey,
    Index,
    JSON,
    Enum as SQLEnum,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base
import enum


class TicketType(str, enum.Enum):
    BUG = "bug"
    BILLING = "billing"
    FEATURE_REQUEST = "feature_request"
    QUESTION = "question"
    OTHER = "other"


class Urgency(str, enum.Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class ProductArea(str, enum.Enum):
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


class TicketSource(str, enum.Enum):
    EMAIL = "email"
    INTERCOM = "intercom"
    WEB_FORM = "web_form"
    SLACK = "slack"
    API = "api"


class ReviewStatus(str, enum.Enum):
    PENDING = "pending"
    IN_REVIEW = "in_review"
    RESOLVED = "resolved"
    ESCALATED = "escalated"


class Ticket(Base):
    __tablename__ = "tickets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ticket_id: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)
    source: Mapped[TicketSource] = mapped_column(SQLEnum(TicketSource), nullable=False)
    subject: Mapped[str] = mapped_column(String(500), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    user_email: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    submitted_at: Mapped[datetime] = mapped_column(DateTime, nullable=True)
    metadata: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    classification: Mapped[Optional["Classification"]] = relationship(back_populates="ticket", uselist=False)
    review_queue: Mapped[Optional["ReviewQueue"]] = relationship(back_populates="ticket", uselist=False)

    __table_args__ = (
        Index("ix_tickets_source_created", "source", "created_at"),
        Index("ix_tickets_user_created", "user_email", "created_at"),
    )


class Classification(Base):
    __tablename__ = "classifications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ticket_id: Mapped[str] = mapped_column(String(100), ForeignKey("tickets.ticket_id"), unique=True, nullable=False)
    ticket_type: Mapped[TicketType] = mapped_column(SQLEnum(TicketType), nullable=False)
    urgency: Mapped[Urgency] = mapped_column(SQLEnum(Urgency), nullable=False)
    product_area: Mapped[ProductArea] = mapped_column(SQLEnum(ProductArea), nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    entities: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    kb_suggestions: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, default=list)
    suggested_team: Mapped[str] = mapped_column(String(100), nullable=False)
    auto_routable: Mapped[bool] = mapped_column(Boolean, default=False)
    model_used: Mapped[str] = mapped_column(String(100), nullable=False)
    reasoning: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    reviewed: Mapped[bool] = mapped_column(Boolean, default=False)
    reviewer_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    reviewer_decision: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)  # agreed, corrected
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    # Relationships
    ticket: Mapped["Ticket"] = relationship(back_populates="classification")

    __table_args__ = (
        Index("ix_classifications_type_urgency", "ticket_type", "urgency"),
        Index("ix_classifications_auto_routable", "auto_routable"),
    )


class ReviewQueue(Base):
    __tablename__ = "review_queue"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ticket_id: Mapped[str] = mapped_column(String(100), ForeignKey("tickets.ticket_id"), unique=True, nullable=False)
    status: Mapped[ReviewStatus] = mapped_column(SQLEnum(ReviewStatus), default=ReviewStatus.PENDING)
    assigned_to: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    priority: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    resolved_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    # Relationships
    ticket: Mapped["Ticket"] = relationship(back_populates="review_queue")

    __table_args__ = (
        Index("ix_review_queue_status_priority", "status", "priority"),
    )


class KBArticle(Base):
    __tablename__ = "kb_articles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    article_id: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    tags: Mapped[List[str]] = mapped_column(JSON, default=list)
    product_areas: Mapped[List[str]] = mapped_column(JSON, default=list)
    ticket_types: Mapped[List[str]] = mapped_column(JSON, default=list)
    embedding: Mapped[Optional[List[float]]] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class ProcessingLog(Base):
    __tablename__ = "processing_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ticket_id: Mapped[str] = mapped_column(String(100), index=True, nullable=False)
    stage: Mapped[str] = mapped_column(String(50), nullable=False)  # classification, extraction, kb_search, routing, delivery
    status: Mapped[str] = mapped_column(String(20), nullable=False)  # success, failed, skipped
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    details: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    __table_args__ = (
        Index("ix_processing_logs_ticket_stage", "ticket_id", "stage"),
    )