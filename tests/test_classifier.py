"""Unit tests for classifier service"""
import pytest
from app.schemas import TicketInput, TicketType, Urgency, ProductArea
from app.services.classifier import Classifier


class MockClassifier(Classifier):
    """Mock classifier for testing without API calls"""

    def _call_anthropic(self, messages):
        # Return a fixed valid response
        return {
            "ticket_type": "bug",
            "urgency": "high",
            "product_area": "dashboards",
            "confidence": 0.95,
            "entities": {
                "account_name": "Test Corp",
                "error_code": "500",
                "feature": "PDF export",
                "deadline_mentioned": True,
                "mentioned_users": [],
                "mentioned_integrations": []
            },
            "kb_suggestions": [],
            "suggested_team": "engineering",
            "auto_routable": True,
            "reasoning": "Test classification",
            "model_used": "test-model"
        }

    def _call_openai(self, messages):
        return self._call_anthropic(messages)


@pytest.fixture
def sample_ticket():
    return TicketInput(
        ticket_id="test_001",
        source="intercom",
        subject="500 error on PDF export",
        body="Getting 500 error when exporting dashboard to PDF. Blocking our meeting.",
        user_email="test@example.com",
        metadata={"plan": "Enterprise"}
    )


def test_classifier_returns_valid_result(sample_ticket):
    """Test that classifier returns valid ClassificationResult"""
    classifier = MockClassifier()
    result = classifier.classify(sample_ticket)

    assert result.ticket_type == TicketType.BUG
    assert result.urgency == Urgency.HIGH
    assert result.product_area == ProductArea.DASHBOARDS
    assert 0.0 <= result.confidence <= 1.0
    assert result.auto_routable is True
    assert result.suggested_team == "engineering"


def test_classifier_handles_entities(sample_ticket):
    """Test entity extraction in result"""
    classifier = MockClassifier()
    result = classifier.classify(sample_ticket)

    assert result.entities.account_name == "Test Corp"
    assert result.entities.error_code == "500"
    assert result.entities.feature == "PDF export"
    assert result.entities.deadline_mentioned is True


def test_classifier_confidence_threshold(sample_ticket):
    """Test auto_routable depends on confidence"""
    classifier = MockClassifier()

    # High confidence -> auto routable
    result = classifier.classify(sample_ticket)
    assert result.auto_routable is True
    assert result.confidence >= 0.85


def test_few_shot_examples_loaded():
    """Test that few-shot examples are properly formatted"""
    classifier = MockClassifier()

    assert len(classifier.FEW_SHOT_EXAMPLES) == 3
    for ex in classifier.FEW_SHOT_EXAMPLES:
        assert "input" in ex
        assert "output" in ex
        assert "subject" in ex["input"]
        assert "body" in ex["input"]
        assert "ticket_type" in ex["output"]
        assert "urgency" in ex["output"]