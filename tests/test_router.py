"""Unit tests for router service"""
import pytest
from app.schemas import ClassificationResult, TicketType, Urgency, ProductArea, ExtractedEntities
from app.services.router import Router
from app.config import get_settings


@pytest.fixture
def router():
    return Router()


@pytest.fixture
def sample_classification():
    return ClassificationResult(
        ticket_type=TicketType.BUG,
        urgency=Urgency.HIGH,
        product_area=ProductArea.DASHBOARDS,
        confidence=0.95,
        entities=ExtractedEntities(account_name="Acme Corp", error_code="500"),
        kb_suggestions=[],
        suggested_team="engineering",
        auto_routable=True,
        model_used="test-model",
    )


def test_route_bug_to_engineering(router, sample_classification):
    decision = router.route(sample_classification)
    assert decision["team"] == "engineering"
    assert decision["auto_routable"] is True


def test_route_billing_to_finance(router):
    classification = ClassificationResult(
        ticket_type=TicketType.BILLING,
        urgency=Urgency.MEDIUM,
        product_area=ProductArea.BILLING,
        confidence=0.9,
        entities=ExtractedEntities(),
        kb_suggestions=[],
        suggested_team="finance",
        auto_routable=True,
        model_used="test-model",
    )
    decision = router.route(classification)
    assert decision["team"] == "finance"


def test_critical_urgency_overrides_to_engineering(router):
    classification = ClassificationResult(
        ticket_type=TicketType.FEATURE_REQUEST,
        urgency=Urgency.CRITICAL,
        product_area=ProductArea.MOBILE,
        confidence=0.9,
        entities=ExtractedEntities(),
        kb_suggestions=[],
        suggested_team="product",
        auto_routable=True,
        model_used="test-model",
    )
    decision = router.route(classification)
    assert decision["team"] == "engineering"


def test_low_confidence_not_auto_routable(router):
    classification = ClassificationResult(
        ticket_type=TicketType.BUG,
        urgency=Urgency.HIGH,
        product_area=ProductArea.DASHBOARDS,
        confidence=0.70,  # Below 0.85 threshold
        entities=ExtractedEntities(),
        kb_suggestions=[],
        suggested_team="engineering",
        auto_routable=False,  # Will be overridden by router
        model_used="test-model",
    )
    decision = router.route(classification)
    assert decision["auto_routable"] is False


def test_priority_calculation(router):
    """Test that priority increases with urgency and confidence"""
    high_conf = ClassificationResult(
        ticket_type=TicketType.BUG,
        urgency=Urgency.HIGH,
        product_area=ProductArea.DASHBOARDS,
        confidence=0.95,
        entities=ExtractedEntities(),
        kb_suggestions=[],
        suggested_team="engineering",
        auto_routable=True,
        model_used="test-model",
    )
    low_conf = ClassificationResult(
        ticket_type=TicketType.BUG,
        urgency=Urgency.HIGH,
        product_area=ProductArea.DASHBOARDS,
        confidence=0.60,
        entities=ExtractedEntities(),
        kb_suggestions=[],
        suggested_team="engineering",
        auto_routable=False,
        model_used="test-model",
    )

    high_priority = router.route(high_conf)["priority"]
    low_priority = router.route(low_conf)["priority"]

    assert high_priority > low_priority


def test_sla_hours_by_urgency(router):
    for urgency, expected_sla in [
        (Urgency.LOW, 72),
        (Urgency.MEDIUM, 24),
        (Urgency.HIGH, 4),
        (Urgency.CRITICAL, 1),
    ]:
        classification = ClassificationResult(
            ticket_type=TicketType.BUG,
            urgency=urgency,
            product_area=ProductArea.DASHBOARDS,
            confidence=0.9,
            entities=ExtractedEntities(),
            kb_suggestions=[],
            suggested_team="engineering",
            auto_routable=True,
            model_used="test-model",
        )
        decision = router.route(classification)
        assert decision["sla_hours"] == expected_sla


def test_tags_generation(router, sample_classification):
    decision = router.route(sample_classification)
    tags = decision["tags"]

    assert "type:bug" in tags
    assert "urgency:high" in tags
    assert "area:dashboards" in tags
    assert "account:acme-corp" in tags
    assert "error:500" in tags