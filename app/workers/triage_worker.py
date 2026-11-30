# Background worker for processing tickets
import asyncio
import time
from typing import Optional
from contextlib import asynccontextmanager

import redis
from rq import Worker, Queue, Connection
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import async_session_maker, init_db
from app.models import Ticket, Classification, ProcessingLog
from app.schemas import TicketInput, TicketSource
from app.services.classifier import get_classifier
from app.services.entity_extractor import get_entity_extractor
from app.services.kb_search import get_kb_search
from app.services.router import get_router
from app.services.review_queue import ReviewQueueService
from app.config import get_settings
from app.utils.logging import get_logger

logger = get_logger(__name__)
settings = get_settings()

redis_conn = redis.from_url(settings.REDIS_URL)
triage_queue = Queue("triage", connection=redis_conn)


@asynccontextmanager
async def get_db_session() -> AsyncSession:
    async with async_session_maker() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


async def log_processing(
    db: AsyncSession,
    ticket_id: str,
    stage: str,
    status: str,
    latency_ms: int,
    details: dict = None,
    error: str = None,
):
    log = ProcessingLog(
        ticket_id=ticket_id,
        stage=stage,
        status=status,
        latency_ms=latency_ms,
        details=details or {},
        error=error,
    )
    db.add(log)
    await db.flush()


async def process_ticket(ticket_data: dict) -> dict:
    """Main ticket processing pipeline"""
    ticket_input = TicketInput(**ticket_data)
    start_time = time.time()

    async with get_db_session() as db:
        try:
            # 1. Store ticket
            ticket = Ticket(
                ticket_id=ticket_input.ticket_id,
                source=ticket_input.source,
                subject=ticket_input.subject,
                body=ticket_input.body,
                user_email=ticket_input.user_email,
                submitted_at=ticket_input.submitted_at,
                metadata=ticket_input.metadata,
            )
            db.add(ticket)
            await db.flush()

            # 2. Extract entities
            entity_start = time.time()
            extractor = get_entity_extractor()
            entities = extractor.extract(
                ticket_input.subject,
                ticket_input.body,
                ticket_input.metadata,
            )
            await log_processing(db, ticket_input.ticket_id, "extraction", "success", int((time.time() - entity_start) * 1000))

            # 3. Search KB (initial search with just text)
            kb_start = time.time()
            kb_search = get_kb_search()
            kb_results = await kb_search.search(
                db,
                query=f"{ticket_input.subject} {ticket_input.body}",
                top_k=settings.KB_TOP_K,
            )
            await log_processing(db, ticket_input.ticket_id, "kb_search", "success", int((time.time() - kb_start) * 1000), {"results": len(kb_results)})

            # 4. Classify
            classify_start = time.time()
            classifier = get_classifier()
            classification = classifier.classify(ticket_input, kb_results)
            await log_processing(db, ticket_input.ticket_id, "classification", "success", int((time.time() - classify_start) * 1000), {
                "type": classification.ticket_type.value,
                "urgency": classification.urgency.value,
                "confidence": classification.confidence,
            })

            # 5. Route
            router = get_router()
            routing = router.route(classification)

            # 6. Save classification
            class_record = Classification(
                ticket_id=ticket_input.ticket_id,
                ticket_type=classification.ticket_type,
                urgency=classification.urgency,
                product_area=classification.product_area,
                confidence=classification.confidence,
                entities=classification.entities.model_dump(),
                kb_suggestions=[s.model_dump() for s in classification.kb_suggestions],
                suggested_team=routing["team"],
                auto_routable=routing["auto_routable"],
                model_used=classification.model_used,
                reasoning=classification.reasoning,
            )
            db.add(class_record)

            # 7. Handle review queue or auto-route
            review_required = not routing["auto_routable"]
            if review_required:
                review_service = ReviewQueueService(db)
                await review_service.add_to_queue(ticket_input.ticket_id, classification, routing["priority"])
                logger.info("ticket_queued_for_review", ticket_id=ticket_input.ticket_id, priority=routing["priority"])
            else:
                # Auto-route (in production, call delivery service here)
                logger.info("ticket_auto_routed", ticket_id=ticket_input.ticket_id, team=routing["team"])

            await db.commit()

            total_latency = int((time.time() - start_time) * 1000)
            return {
                "ticket_id": ticket_input.ticket_id,
                "classification": classification.model_dump(),
                "routing": routing,
                "review_required": review_required,
                "latency_ms": total_latency,
            }

        except Exception as e:
            await db.rollback()
            logger.error("ticket_processing_failed", ticket_id=ticket_input.ticket_id, error=str(e))
            await log_processing(db, ticket_input.ticket_id, "pipeline", "failed", int((time.time() - start_time) * 1000), error=str(e))
            raise


# RQ job function (sync wrapper for async)
def triage_job(ticket_data: dict) -> dict:
    """RQ-compatible job function"""
    return asyncio.run(process_ticket(ticket_data))


def start_worker():
    """Start the RQ worker"""
    logger.info("starting_triage_worker")
    with Connection(redis_conn):
        worker = Worker([triage_queue])
        worker.work(with_scheduler=True)


if __name__ == "__main__":
    asyncio.run(init_db())
    start_worker()