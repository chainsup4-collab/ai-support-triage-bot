# Knowledge Base search with vector + keyword hybrid
import json
from typing import List, Optional
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession
from sentence_transformers import SentenceTransformer

from app.config import get_settings
from app.schemas import KBSuggestion
from app.models import KBArticle
from app.utils.logging import get_logger

logger = get_logger(__name__)
settings = get_settings()


class KBSearch:
    """Hybrid search: vector similarity + keyword matching"""

    def __init__(self):
        self.model = None
        self._load_model()

    def _load_model(self):
        try:
            self.model = SentenceTransformer(settings.EMBEDDING_MODEL, device=settings.EMBEDDING_DEVICE)
            logger.info("embedding_model_loaded", model=settings.EMBEDDING_MODEL)
        except Exception as e:
            logger.error("embedding_model_failed", error=str(e))
            self.model = None

    def _embed(self, text: str) -> List[float]:
        if self.model is None:
            return []
        return self.model.encode(text, normalize_embeddings=True).tolist()

    async def search(
        self,
        db: AsyncSession,
        query: str,
        ticket_type: Optional[str] = None,
        product_area: Optional[str] = None,
        top_k: int = None,
        threshold: float = None,
    ) -> List[KBSuggestion]:
        """Search KB articles using hybrid approach"""
        top_k = top_k or settings.KB_TOP_K
        threshold = threshold or settings.KB_RELEVANCE_THRESHOLD

        if self.model is None:
            return await self._keyword_fallback(db, query, ticket_type, product_area, top_k)

        query_embedding = self._embed(query)

        # Build filter conditions
        filters = []
        if ticket_type:
            filters.append(KBArticle.ticket_types.contains([ticket_type]))
        if product_area:
            filters.append(KBArticle.product_areas.contains([product_area]))

        # Vector similarity search using pgvector (if available) or in-memory
        # For simplicity, we'll do in-memory similarity on a limited set
        stmt = select(KBArticle)
        if filters:
            stmt = stmt.where(*filters)
        stmt = stmt.limit(100)  # Limit for in-memory scoring

        result = await db.execute(stmt)
        articles = result.scalars().all()

        if not articles:
            return []

        # Score articles
        scored = []
        for article in articles:
            score = 0.0

            # Vector similarity (if embedding exists)
            if article.embedding:
                import numpy as np
                sim = np.dot(query_embedding, article.embedding)
                score += sim * 0.7

            # Keyword overlap
            query_terms = set(query.lower().split())
            title_terms = set(article.title.lower().split())
            content_terms = set(article.content.lower().split()[:200])  # First 200 words

            title_overlap = len(query_terms & title_terms) / max(len(query_terms), 1)
            content_overlap = len(query_terms & content_terms) / max(len(query_terms), 1)

            score += title_overlap * 0.2 + content_overlap * 0.1

            # Tag boost
            tag_boost = 0.0
            for tag in article.tags:
                if tag.lower() in query.lower():
                    tag_boost += 0.1
            score += min(tag_boost, 0.2)

            scored.append((score, article))

        # Sort and filter
        scored.sort(key=lambda x: x[0], reverse=True)
        results = []

        for score, article in scored[:top_k]:
            if score >= threshold:
                results.append(KBSuggestion(
                    article_id=article.article_id,
                    title=article.title,
                    relevance=min(score, 1.0),
                    snippet=article.content[:300] + "..." if len(article.content) > 300 else article.content
                ))

        logger.info("kb_search_completed", query=query[:50], results=len(results))
        return results

    async def _keyword_fallback(
        self,
        db: AsyncSession,
        query: str,
        ticket_type: Optional[str],
        product_area: Optional[str],
        top_k: int,
    ) -> List[KBSuggestion]:
        """Fallback keyword search when embeddings unavailable"""
        query_terms = query.lower().split()

        stmt = select(KBArticle)
        conditions = []
        for term in query_terms:
            conditions.append(
                KBArticle.title.ilike(f"%{term}%") |
                KBArticle.content.ilike(f"%{term}%") |
                KBArticle.tags.contains([term])
            )

        if conditions:
            from sqlalchemy import or_
            stmt = stmt.where(or_(*conditions))

        if ticket_type:
            stmt = stmt.where(KBArticle.ticket_types.contains([ticket_type]))
        if product_area:
            stmt = stmt.where(KBArticle.product_areas.contains([product_area]))

        stmt = stmt.limit(top_k)
        result = await db.execute(stmt)
        articles = result.scalars().all()

        return [
            KBSuggestion(
                article_id=a.article_id,
                title=a.title,
                relevance=0.7,  # Default for keyword match
                snippet=a.content[:300] + "..." if len(a.content) > 300 else a.content
            )
            for a in articles
        ]

    async def index_article(self, db: AsyncSession, article: KBArticle) -> KBArticle:
        """Generate and store embedding for an article"""
        if self.model and article.content:
            text_to_embed = f"{article.title}\n\n{article.content}"
            article.embedding = self._embed(text_to_embed)
        return article


# Singleton
_kb_search = None


def get_kb_search() -> KBSearch:
    global _kb_search
    if _kb_search is None:
        _kb_search = KBSearch()
    return _kb_search