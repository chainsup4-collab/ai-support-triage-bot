# Review queue management service
from datetime import datetime
from typing import List, Optional
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import ReviewQueue, ReviewStatus, Classification, Ticket
from app.schemas import ClassificationResult, ReviewActionInput
from app.utils.logging import get_logger

logger = get_logger(__name__)


class ReviewQueueService:
    """Manage human review queue for low-confidence classifications"""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def add_to_queue(self, ticket_id: str, classification: ClassificationResult, priority: int = 0) -> ReviewQueue:
        """Add a ticket to the review queue"""
        # Check if already in queue
        existing = await self.get_by_ticket_id(ticket_id)
        if existing:
            return existing

        # Calculate priority based on urgency and confidence
        urgency_priority = {"low": 1, "medium": 2, "high": 3, "critical": 4}
        base_priority = urgency_priority.get(classification.urgency.value, 1) * 10
        confidence_penalty = int((1 - classification.confidence) * 10)
        final_priority = base_priority + confidence_penalty + priority

        queue_item = ReviewQueue(
            ticket_id=ticket_id,
            status=ReviewStatus.PENDING,
            priority=final_priority,
        )
        self.db.add(queue_item)
        await self.db.flush()
        return queue_item

    async def get_by_ticket_id(self, ticket_id: str) -> Optional[ReviewQueue]:
        result = await self.db.execute(
            select(ReviewQueue).where(ReviewQueue.ticket_id == ticket_id)
        )
        return result.scalar_one_or_none()

    async def get_pending(self, limit: int = 50, assigned_to: str = None) -> List[ReviewQueue]:
        stmt = (
            select(ReviewQueue)
            .where(ReviewQueue.status == ReviewStatus.PENDING)
            .order_by(ReviewQueue.priority.desc(), ReviewQueue.created_at.asc())
            .limit(limit)
        )
        if assigned_to:
            stmt = stmt.where(ReviewQueue.assigned_to == assigned_to)
        result = await self.db.execute(stmt)
        return result.scalars().all()

    async def claim(self, queue_id: int, reviewer_id: str) -> Optional[ReviewQueue]:
        result = await self.db.execute(
            select(ReviewQueue).where(ReviewQueue.id == queue_id)
        )
        item = result.scalar_one_or_none()
        if item and item.status == ReviewStatus.PENDING:
            item.status = ReviewStatus.IN_REVIEW
            item.assigned_to = reviewer_id
            item.updated_at = datetime.utcnow()
            await self.db.flush()
        return item

    async def resolve(
        self,
        queue_id: int,
        action: ReviewActionInput,
    ) -> Optional[ReviewQueue]:
        result = await self.db.execute(
            select(ReviewQueue).where(ReviewQueue.id == queue_id)
        )
        item = result.scalar_one_or_none()
        if not item:
            return None

        # Update review queue
        item.status = ReviewStatus.RESOLVED
        item.resolved_at = datetime.utcnow()
        item.updated_at = datetime.utcnow()

        # Update classification with reviewer decision
        class_result = await self.db.execute(
            select(Classification).where(Classification.ticket_id == item.ticket_id)
        )
        classification = class_result.scalar_one_or_none()
        if classification:
            classification.reviewed = True
            classification.reviewer_id = action.reviewer_id
            classification.reviewer_decision = action.action

            if action.action == "correct" and action.corrected_classification:
                # Store corrected values
                corr = action.corrected_classification
                classification.ticket_type = corr.ticket_type
                classification.urgency = corr.urgency
                classification.product_area = corr.product_area
                classification.confidence = corr.confidence
                classification.entities = corr.entities.model_dump()
                classification.kb_suggestions = [s.model_dump() for s in corr.kb_suggestions]
                classification.suggested_team = corr.suggested_team
                classification.auto_routable = corr.auto_routable

        await self.db.flush()
        logger.info("review_resolved", queue_id=queue_id, action=action.action, reviewer=action.reviewer_id)
        return item

    async def get_queue_stats(self) -> dict:
        from sqlalchemy import func
        result = await self.db.execute(
            select(ReviewQueue.status, func.count(ReviewQueue.id))
            .group_by(ReviewQueue.status)
        )
        counts = {status.value: count for status, count in result.all()}
        return {
            "pending": counts.get("pending", 0),
            "in_review": counts.get("in_review", 0),
            "resolved": counts.get("resolved", 0),
            "escalated": counts.get("escalated", 0),
            "total": sum(counts.values()),
        }