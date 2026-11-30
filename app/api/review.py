# Review queue API endpoints
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import ReviewQueue, ReviewStatus, Classification, Ticket
from app.schemas import ReviewQueueItem, ReviewActionInput, ClassificationResult, MetricsSummary
from app.services.review_queue import ReviewQueueService
from app.utils.logging import get_logger

router = APIRouter(prefix="/review", tags=["review"])
logger = get_logger(__name__)


@router.get("/queue", response_model=List[ReviewQueueItem])
async def get_review_queue(
    status: Optional[ReviewStatus] = Query(None),
    limit: int = Query(50, le=200),
    assigned_to: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
):
    """Get review queue items"""
    service = ReviewQueueService(db)
    items = await service.get_pending(limit=limit, assigned_to=assigned_to)

    # Enrich with ticket and classification data
    enriched = []
    for item in items:
        if status and item.status != status:
            continue

        ticket_result = await db.execute(select(Ticket).where(Ticket.ticket_id == item.ticket_id))
        ticket = ticket_result.scalar_one_or_none()

        class_result = await db.execute(select(Classification).where(Classification.ticket_id == item.ticket_id))
        classification = class_result.scalar_one_or_none()

        enriched.append(ReviewQueueItem(
            id=item.id,
            ticket_id=item.ticket_id,
            classification=classification,
            status=item.status,
            assigned_to=item.assigned_to,
            priority=item.priority,
            created_at=item.created_at,
            updated_at=item.updated_at,
            resolved_at=item.resolved_at,
        ))

    return enriched


@router.get("/queue/stats")
async def get_queue_stats(db: AsyncSession = Depends(get_db)):
    """Get review queue statistics"""
    service = ReviewQueueService(db)
    return await service.get_queue_stats()


@router.post("/queue/{queue_id}/claim")
async def claim_review_item(
    queue_id: int,
    reviewer_id: str,
    db: AsyncSession = Depends(get_db),
):
    """Claim a review item for processing"""
    service = ReviewQueueService(db)
    item = await service.claim(queue_id, reviewer_id)

    if not item:
        raise HTTPException(status_code=404, detail="Review item not found or already claimed")

    return {"claimed": True, "queue_id": queue_id, "reviewer": reviewer_id}


@router.post("/queue/{queue_id}/resolve")
async def resolve_review_item(
    queue_id: int,
    action: ReviewActionInput,
    db: AsyncSession = Depends(get_db),
):
    """Resolve a review item (agree or correct)"""
    service = ReviewQueueService(db)
    item = await service.resolve(queue_id, action)

    if not item:
        raise HTTPException(status_code=404, detail="Review item not found")

    return {"resolved": True, "queue_id": queue_id, "action": action.action}


@router.get("/ticket/{ticket_id}")
async def get_ticket_details(
    ticket_id: str,
    db: AsyncSession = Depends(get_db),
):
    """Get full ticket details with classification for review"""
    ticket_result = await db.execute(select(Ticket).where(Ticket.ticket_id == ticket_id))
    ticket = ticket_result.scalar_one_or_none()

    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")

    class_result = await db.execute(select(Classification).where(Classification.ticket_id == ticket_id))
    classification = class_result.scalar_one_or_none()

    queue_result = await db.execute(select(ReviewQueue).where(ReviewQueue.ticket_id == ticket_id))
    queue_item = queue_result.scalar_one_or_none()

    return {
        "ticket": ticket,
        "classification": classification,
        "review_queue": queue_item,
    }


@router.get("/metrics", response_model=MetricsSummary)
async def get_metrics(
    period: str = Query("7d", pattern="^(1d|7d|30d|90d)$"),
    db: AsyncSession = Depends(get_db),
):
    """Get triage metrics for dashboard"""
    from datetime import timedelta

    period_map = {"1d": 1, "7d": 7, "30d": 30, "90d": 90}
    days = period_map[period]
    cutoff = datetime.utcnow() - timedelta(days=days)

    # Total tickets
    total_result = await db.execute(select(func.count(Ticket.id)).where(Ticket.created_at >= cutoff))
    total = total_result.scalar() or 0

    # Classifications in period
    class_result = await db.execute(
        select(Classification).where(Classification.created_at >= cutoff)
    )
    classifications = class_result.scalars().all()

    auto_routed = sum(1 for c in classifications if c.auto_routable)
    reviewed = sum(1 for c in classifications if c.reviewed)

    avg_confidence = sum(c.confidence for c in classifications) / len(classifications) if classifications else 0

    # Routing accuracy (from reviewed tickets with reviewer_decision)
    accuracy_data = [c for c in classifications if c.reviewed and c.reviewer_decision]
    routing_accuracy = None
    if accuracy_data:
        correct = sum(1 for c in accuracy_data if c.reviewer_decision == "agreed")
        routing_accuracy = correct / len(accuracy_data)

    # Distributions
    type_dist = {}
    urgency_dist = {}
    area_dist = {}
    for c in classifications:
        type_dist[c.ticket_type.value] = type_dist.get(c.ticket_type.value, 0) + 1
        urgency_dist[c.urgency.value] = urgency_dist.get(c.urgency.value, 0) + 1
        area_dist[c.product_area.value] = area_dist.get(c.product_area.value, 0) + 1

    return MetricsSummary(
        period=period,
        total_tickets=total,
        auto_routed=auto_routed,
        reviewed=reviewed,
        avg_confidence=round(avg_confidence, 3),
        routing_accuracy=round(routing_accuracy, 3) if routing_accuracy else None,
        type_distribution=type_dist,
        urgency_distribution=urgency_dist,
        product_area_distribution=area_dist,
        avg_processing_time_ms=0,  # Would need processing_logs aggregation
    )