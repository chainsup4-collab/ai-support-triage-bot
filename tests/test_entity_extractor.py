"""Unit tests for entity extractor"""
import pytest
from app.services.entity_extractor import EntityExtractor


@pytest.fixture
def extractor():
    return EntityExtractor()


def test_extract_account_name_from_metadata(extractor):
    entities = extractor.extract(
        subject="Test",
        body="Test body",
        metadata={"account_name": "Acme Corp"}
    )
    assert entities.account_name == "Acme Corp"


def test_extract_account_name_from_text(extractor):
    entities = extractor.extract(
        subject="Issue with account",
        body="We're having issues with Account: Globex Inc please help",
        metadata={}
    )
    assert entities.account_name == "Globex Inc"


def test_extract_http_error_code(extractor):
    entities = extractor.extract(
        subject="Error",
        body="Getting a 500 error when calling the API",
        metadata={}
    )
    assert "500" in entities.error_code


def test_extract_custom_error_code(extractor):
    entities = extractor.extract(
        subject="Error",
        body="Received ERROR_1234 when processing",
        metadata={}
    )
    assert "ERROR_1234" in entities.error_code


def test_detect_deadline_mentions(extractor):
    entities = extractor.extract(
        subject="Urgent",
        body="This is blocking our deadline tomorrow, need ASAP fix",
        metadata={}
    )
    assert entities.deadline_mentioned is True


def test_no_false_deadline(extractor):
    entities = extractor.extract(
        subject="Question",
        body="Just wondering how this works, no rush",
        metadata={}
    )
    assert entities.deadline_mentioned is False


def test_extract_integrations(extractor):
    entities = extractor.extract(
        subject="Integration issue",
        body="Our Salesforce and Slack integrations are failing",
        metadata={}
    )
    assert "Salesforce" in entities.mentioned_integrations
    assert "Slack" in entities.mentioned_integrations


def test_extract_at_mentions(extractor):
    entities = extractor.extract(
        subject="Help needed",
        body="Hey @john @jane can you look at this?",
        metadata={}
    )
    assert "john" in entities.mentioned_users
    assert "jane" in entities.mentioned_users


def test_custom_fields_from_metadata(extractor):
    entities = extractor.extract(
        subject="Test",
        body="Test",
        metadata={"plan": "Enterprise", "user_id": "123", "custom_field": "value"}
    )
    # plan and user_id are known fields, custom_field should be in custom_fields
    assert entities.custom_fields.get("custom_field") == "value"
    assert "plan" not in entities.custom_fields
    assert "user_id" not in entities.custom_fields