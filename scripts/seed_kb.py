#!/usr/bin/env python
"""Seed knowledge base with sample articles"""
import asyncio
import json
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import async_session_maker, init_db
from app.models import KBArticle, Base
from app.services.kb_search import get_kb_search
from app.config import get_settings
from app.utils.logging import setup_logging, get_logger

settings = get_settings()
logger = get_logger(__name__)

SAMPLE_ARTICLES = [
    {
        "article_id": "kb_001",
        "title": "Dashboard PDF Export Timeout Fix",
        "content": """If you experience a 500 error or timeout when exporting dashboards to PDF, this is a known issue with large datasets.

**Workaround:**
1. Apply date filters to reduce data volume before exporting
2. Export to CSV instead (faster, no timeout)
3. Use the scheduled report feature for automatic delivery

**Fix Status:** Engineering team is working on a streaming PDF renderer (ETA: Q3 2024).

**Related:** Dashboard performance optimization guide""",
        "tags": ["dashboard", "pdf", "export", "timeout", "500", "workaround"],
        "product_areas": ["dashboards", "reporting"],
        "ticket_types": ["bug", "question"],
    },
    {
        "article_id": "kb_002",
        "title": "Common 500 Errors on Export",
        "content": """500 errors during export can have several causes:

1. **Dataset too large** - Apply filters or use scheduled reports
2. **Memory limit** - Contact support to increase export memory allocation
3. **Corrupted data** - Check for special characters in column names
4. **Concurrent exports** - Limit to 1 export at a time per user

**Troubleshooting Steps:**
1. Try CSV export first
2. Reduce date range
3. Remove calculated fields
4. Contact support with error timestamp and dashboard URL""",
        "tags": ["500", "export", "error", "troubleshooting", "csv"],
        "product_areas": ["dashboards", "reporting", "api"],
        "ticket_types": ["bug", "question"],
    },
    {
        "article_id": "kb_003",
        "title": "Invoice Charge Explanation: Additional Seats",
        "content": """The 'Additional Seats' line item appears when your team exceeds the included seat count in your plan.

**How it works:**
- Each plan includes a base number of seats (Pro: 5, Enterprise: 20)
- Seats are counted as active users in the last 30 days
- Additional seats are prorated daily and billed monthly

**To avoid unexpected charges:**
1. Monitor seat usage in Settings > Team
2. Deactivate users who no longer need access
3. Set up seat limit alerts (Enterprise only)

**Refunds:** We offer prorated refunds if seats were added by mistake. Contact billing@ with invoice number.""",
        "tags": ["billing", "invoice", "seats", "pricing", "refund", "prorated"],
        "product_areas": ["billing"],
        "ticket_types": ["billing", "question"],
    },
    {
        "article_id": "kb_004",
        "title": "SSO/SAML Configuration Guide",
        "content": """Step-by-step guide to configure SAML SSO for your organization.

**Prerequisites:**
- Enterprise plan
- Admin access to your Identity Provider (Okta, Azure AD, Auth0, etc.)

**Configuration Steps:**
1. Go to Settings > Security > SSO
2. Copy the ACS URL and Entity ID
3. In your IdP, create a new SAML application
4. Paste ACS URL and Entity ID
5. Configure attribute mapping:
   - Email: `email` or `user.email`
   - First Name: `firstName` or `user.given_name`
   - Last Name: `lastName` or `user.family_name`
6. Download IdP metadata XML
5. Upload to our SSO settings page
6. Test with a pilot user before enabling for all

**Common Issues:**
- "Invalid audience" → Check Entity ID matches exactly
- "Attribute missing" → Verify attribute mapping in IdP
- "Certificate expired" → Rotate certificate in IdP and re-upload""",
        "tags": ["sso", "saml", "okta", "azure ad", "auth0", "enterprise", "configuration"],
        "product_areas": ["authentication", "settings"],
        "ticket_types": ["question", "feature_request"],
    },
    {
        "article_id": "kb_005",
        "title": "API Rate Limits and Best Practices",
        "content": """Our API enforces rate limits to ensure fair usage.

**Limits:**
- Free/Pro: 100 requests/minute
- Enterprise: 1,000 requests/minute
- Burst allowance: 2x limit for 10 seconds

**Headers:**
- `X-RateLimit-Limit`: Your limit
- `X-RateLimit-Remaining`: Requests left in window
- `X-RateLimit-Reset`: Unix timestamp when window resets

**Best Practices:**
1. Implement exponential backoff (start at 1s, max 60s)
2. Cache GET responses (ETag support available)
3. Use webhooks instead of polling
4. Batch operations where possible (bulk endpoints)

**Error Response (429):**
```json
{
  "error": "rate_limit_exceeded",
  "retry_after": 45,
  "limit": 100,
  "window": "minute"
}
```""",
        "tags": ["api", "rate limit", "best practices", "webhook", "retry", "429"],
        "product_areas": ["api", "integrations"],
        "ticket_types": ["question", "bug"],
    },
    {
        "article_id": "kb_006",
        "title": "Mobile App Dark Mode - Not Currently Available",
        "content": """Dark mode for the mobile app is a frequently requested feature.

**Current Status:** Not available in v2.x

**Roadmap:** Targeting v3.0 (H2 2024) for:
- System dark mode support (iOS/Android)
- Manual toggle in app settings
- Consistent theming across all screens

**Workarounds:**
- iOS: Settings > Accessibility > Display & Text Size > Smart Invert
- Android: Settings > Accessibility > Color Inversion

**Vote for this feature:** Add your +1 in our public roadmap portal (link in app settings > Feedback).""",
        "tags": ["mobile", "dark mode", "feature request", "roadmap", "ui"],
        "product_areas": ["mobile", "settings"],
        "ticket_types": ["feature_request", "question"],
    },
    {
        "article_id": "kb_007",
        "title": "Dashboard Performance Optimization Guide",
        "content": """Slow dashboard loading? Follow these optimization steps.

**Quick Wins:**
1. **Reduce time range** - Last 7 days vs Last 90 days
2. **Limit visualizations** - Max 8 widgets per dashboard
3. **Use summary tables** - Instead of raw data tables
4. **Enable caching** - 5-minute cache for shared dashboards

**Data Model Optimization:**
- Pre-aggregate in your warehouse (dbt, SQL)
- Use materialized views for complex calculations
- Avoid cross-database joins in dashboard queries

**Advanced:**
- Partition large tables by date
- Add indexes on filter columns
- Use approximate count distinct for large datasets

**Monitoring:** Check the Performance tab in dashboard settings for query times.""",
        "tags": ["dashboard", "performance", "slow", "optimization", "query", "cache"],
        "product_areas": ["dashboards", "performance"],
        "ticket_types": ["bug", "question", "performance"],
    },
    {
        "article_id": "kb_008",
        "title": "Bulk User Management via CSV",
        "content": """Add, update, or deactivate multiple users at once using CSV import.

**Format:**
```csv
email,first_name,last_name,role,status
user1@company.com,John,Doe,admin,active
user2@company.com,Jane,Smith,viewer,active
```

**Steps:**
1. Go to Settings > Team > Import Users
2. Download template CSV
3. Fill in data (keep headers)
4. Upload and preview changes
5. Confirm import

**Roles:** admin, editor, viewer
**Status:** active, invited, deactivated

**Notes:**
- Existing users updated by email match
- Invites sent automatically for new users
- Deactivated users retain data but lose access
- Max 500 rows per import""",
        "tags": ["team", "users", "bulk", "csv", "import", "admin"],
        "product_areas": ["settings", "onboarding"],
        "ticket_types": ["question", "feature_request"],
    },
    {
        "article_id": "kb_009",
        "title": "Webhook Delivery Failures and Retry Logic",
        "content": """Our webhook system includes automatic retries for failed deliveries.

**Retry Schedule:**
1. Immediate
2. 1 minute
3. 5 minutes
4. 15 minutes
5. 1 hour
6. 4 hours
7. 12 hours
8. 24 hours (final)

**Failure Criteria:**
- Non-2xx response
- Timeout (>10 seconds)
- Connection error
- SSL/TLS error

**After 8 failures:** Webhook is disabled. Admin receives email notification.

**To Re-enable:**
1. Fix receiving endpoint
2. Go to Settings > Integrations > Webhooks
3. Click "Test" to verify
4. Click "Enable" to resume

**Best Practices:**
- Respond 2xx within 5 seconds
- Process asynchronously (queue the payload)
- Implement idempotency (use `X-Webhook-ID` header)
- Verify signature (`X-Webhook-Signature`)""",
        "tags": ["webhook", "integration", "retry", "failure", "delivery", "idempotency"],
        "product_areas": ["integrations", "api"],
        "ticket_types": ["bug", "question"],
    },
    {
        "article_id": "kb_010",
        "title": "Data Export and GDPR/CCPA Compliance",
        "content": """Export your data or request deletion per GDPR/CCPA.

**Self-Service Export:**
1. Settings > Account > Data Export
2. Choose format: JSON (complete) or CSV (tabular)
3. Request export - link emailed when ready (usually < 1 hour)
4. Download within 7 days

**Includes:**
- All tickets and conversations
- User profile and settings
- Dashboard configurations
- API keys (hashed)
- Audit logs

**Deletion Request:**
Email privacy@ with subject "Data Deletion Request - [Account Name]"
- Processed within 30 days
- Confirmation email sent
- Irreversible - all data permanently removed

**Data Retention:**
- Active account data: Retained while account active
- Deleted tickets: 90 days in trash, then purged
- Audit logs: 2 years
- Backups: 30 days (encrypted)""",
        "tags": ["gdpr", "ccpa", "privacy", "data export", "deletion", "compliance", "retention"],
        "product_areas": ["settings", "billing"],
        "ticket_types": ["question", "billing"],
    },
]


async def seed():
    setup_logging("INFO")
    await init_db()

    async with async_session_maker() as db:
        kb_search = get_kb_search()

        for article_data in SAMPLE_ARTICLES:
            # Check if exists
            from sqlalchemy import select
            result = await db.execute(
                select(KBArticle).where(KBArticle.article_id == article_data["article_id"])
            )
            existing = result.scalar_one_or_none()

            if existing:
                logger.info("article_exists_skipping", article_id=article_data["article_id"])
                continue

            # Create article with embedding
            article = KBArticle(**article_data)
            article = await kb_search.index_article(db, article)
            db.add(article)
            await db.flush()

            logger.info("article_seeded", article_id=article.article_id, title=article.title)

        await db.commit()
        logger.info("kb_seeding_complete", count=len(SAMPLE_ARTICLES))


if __name__ == "__main__":
    asyncio.run(seed())