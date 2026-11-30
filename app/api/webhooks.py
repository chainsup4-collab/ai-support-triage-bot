# Webhook ingestion endpoints
from datetime import datetime
from typing import Dict, Any
from fastapi import APIRouter, Request, HTTPException, Header, BackgroundTasks, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.schemas import TicketInput, TicketSource, WebhookResponse
from app.workers.triage_worker import triage_queue
from app.config import get_settings
from app.utils.logging import get_logger

router = APIRouter(prefix="/webhooks", tags=["webhooks"])
logger = get_logger(__name__)
settings = get_settings()


# Simple in-memory rate limiter (use Redis in production)
_rate_limit_store: Dict[str, list] = {}


def check_rate_limit(source: str, client_ip: str) -> bool:
    key = f"{source}:{client_ip}"
    now = datetime.utcnow().timestamp()
    window = 60  # 1 minute
    limit = settings.WEBHOOK_RATE_LIMIT

    if key not in _rate_limit_store:
        _rate_limit_store[key] = []

    # Clean old entries
    _rate_limit_store[key] = [ts for ts in _rate_limit_store[key] if now - ts < window]

    if len(_rate_limit_store[key]) >= limit:
        return False

    _rate_limit_store[key].append(now)
    return True


@router.post("/intercom", response_model=WebhookResponse)
async def intercom_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    x_intercom_signature: str = Header(None),
    db: AsyncSession = Depends(get_db),
):
    """Receive Intercom conversation webhook"""
    client_ip = request.client.host if request.client else "unknown"

    if not check_rate_limit("intercom", client_ip):
        raise HTTPException(status_code=429, detail="Rate limit exceeded")

    try:
        payload = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON")

    # Verify signature (implement per Intercom docs)
    # if not verify_intercom_signature(payload, x_intercom_signature):
    #     raise HTTPException(status_code=401, detail="Invalid signature")

    # Extract ticket data from Intercom payload
    # This is a simplified extraction - adjust for actual Intercom webhook format
    data = payload.get("data", {}).get("item", {})
    conversation = data.get("conversation_parts", {}).get("conversation_parts", [{}])[0]

    ticket_input = TicketInput(
        ticket_id=f"intercom_{data.get('id', 'unknown')}",
        source=TicketSource.INTERCOM,
        subject=data.get("title", "Intercom Conversation"),
        body=conversation.get("body", ""),
        user_email=data.get("user", {}).get("email", "unknown@example.com"),
        submitted_at=datetime.utcnow(),
        metadata={
            "intercom_id": data.get("id"),
            "user_id": data.get("user", {}).get("id"),
            "plan": data.get("user", {}).get("custom_attributes", {}).get("plan"),
        },
    )

    # Queue for processing
    job = triage_queue.enqueue("app.workers.triage_worker.triage_job", ticket_input.model_dump())

    return WebhookResponse(
        accepted=True,
        ticket_id=ticket_input.ticket_id,
        review_required=False,  # Will be determined async
        message=f"Ticket queued for processing (job: {job.id})",
    )


@router.post("/email", response_model=WebhookResponse)
async def email_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    """Receive email webhook (e.g., from SendGrid, Mailgun, Postmark)"""
    client_ip = request.client.host if request.client else "unknown"

    if not check_rate_limit("email", client_ip):
        raise HTTPException(status_code=429, detail="Rate limit exceeded")

    try:
        payload = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON")

    # Parse email webhook (format varies by provider)
    # This is a generic example
    ticket_input = TicketInput(
        ticket_id=f"email_{payload.get('message_id', 'unknown')}",
        source=TicketSource.EMAIL,
        subject=payload.get("subject", "Email Ticket"),
        body=payload.get("text", payload.get("html", "")),
        user_email=payload.get("from", "unknown@example.com"),
        submitted_at=datetime.utcnow(),
        metadata={
            "message_id": payload.get("message_id"),
            "to": payload.get("to"),
            "provider": "email",
        },
    )

    job = triage_queue.enqueue("app.workers.triage_worker.triage_job", ticket_input.model_dump())

    return WebhookResponse(
        accepted=True,
        ticket_id=ticket_input.ticket_id,
        review_required=False,
        message=f"Ticket queued for processing (job: {job.id})",
    )


@router.post("/form", response_model=WebhookResponse)
async def form_webhook(
    ticket: TicketInput,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    """Direct API submission (e.g., from web form)"""
    client_ip = "api"  # Would come from auth in production

    if not check_rate_limit("api", client_ip):
        raise HTTPException(status_code=429, detail="Rate limit exceeded")

    job = triage_queue.enqueue("app.workers.triage_worker.triage_job", ticket.model_dump())

    return WebhookResponse(
        accepted=True,
        ticket_id=ticket.ticket_id,
        review_required=False,
        message=f"Ticket queued for processing (job: {job.id})",
    )


@router.get("/health")
async def health_check():
    """Health check endpoint"""
    return {"status": "healthy", "service": "webhooks"}