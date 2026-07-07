"""Pytest suite for the Invoice Automation System.

All external boundaries (Groq API, Slack webhook) are mocked; the ledger
tests use a SQLite :memory: database. No test makes a network call.
"""

import json
from unittest.mock import MagicMock, patch

import pytest

from accounting import AccountingLedger
from categorization import categorize_invoice
from extraction import ExtractionError, InvoiceExtractor
from invoice_processor import (
    STATUS_DUPLICATE,
    STATUS_REJECTED,
    STATUS_STORED,
    InvoiceProcessor,
)
from slack_handler import SlackNotifier, format_alert
from validation import validate_invoice

# A fully valid invoice used across tests.
VALID_INVOICE = {
    "invoice_number": "INV-1001",
    "vendor_name": "Acme Metals Inc",
    "amount_total": 2500.75,
    "currency": "USD",
    "invoice_date": "2026-06-15",
    "description": "Aluminum sheet stock, 200 units",
}


def make_mock_groq_client(content):
    """Build a mocked Groq client whose completion returns `content`.

    MagicMock (not plain Mock) is required for the response object so
    that `response.choices[0]` supports subscripting.
    """
    mock_response = MagicMock()
    mock_response.choices = [MagicMock()]
    mock_response.choices[0].message.content = content

    mock_client = MagicMock()
    mock_client.chat.completions.create.return_value = mock_response
    return mock_client


# ---------------------------------------------------------------------------
# Extraction
# ---------------------------------------------------------------------------

def test_extraction_parses_llm_json():
    client = make_mock_groq_client(json.dumps(VALID_INVOICE))
    extractor = InvoiceExtractor(client=client)

    result = extractor.extract("some raw invoice text")

    assert result == VALID_INVOICE
    client.chat.completions.create.assert_called_once()


def test_extraction_strips_markdown_fences():
    fenced = "```json\n" + json.dumps(VALID_INVOICE) + "\n```"
    client = make_mock_groq_client(fenced)
    extractor = InvoiceExtractor(client=client)

    assert extractor.extract("text") == VALID_INVOICE


def test_extraction_invalid_json_raises():
    client = make_mock_groq_client("this is not json")
    extractor = InvoiceExtractor(client=client)

    with pytest.raises(ExtractionError):
        extractor.extract("text")


def test_extractor_constructs_groq_client_when_none_injected():
    # Patch the Groq name that extraction.py actually imports, so no
    # real SDK client (and no network call) is ever created.
    with patch("extraction.Groq") as mock_groq_cls:
        extractor = InvoiceExtractor(api_key="test-key")

    mock_groq_cls.assert_called_once_with(api_key="test-key")
    assert extractor.client is mock_groq_cls.return_value


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

def test_validation_accepts_valid_invoice():
    is_valid, errors = validate_invoice(VALID_INVOICE)
    assert is_valid is True
    assert errors == []


def test_validation_missing_required_field():
    data = dict(VALID_INVOICE)
    del data["invoice_number"]

    is_valid, errors = validate_invoice(data)

    assert is_valid is False
    assert "missing field: invoice_number" in errors


def test_validation_rejects_non_positive_amount():
    for bad_amount in (0, -10, "not-a-number"):
        data = dict(VALID_INVOICE, amount_total=bad_amount)
        is_valid, errors = validate_invoice(data)
        assert is_valid is False
        assert "amount must be a positive number" in errors


def test_validation_rejects_bad_date_format():
    for bad_date in ("15/06/2026", "2026-13-45", "June 15 2026"):
        data = dict(VALID_INVOICE, invoice_date=bad_date)
        is_valid, errors = validate_invoice(data)
        assert is_valid is False
        assert "invalid date: expected YYYY-MM-DD" in errors


# ---------------------------------------------------------------------------
# Categorization
# ---------------------------------------------------------------------------

def test_categorization_utility():
    assert categorize_invoice("City Power & Light", "monthly bill") == "UTILITY"


def test_categorization_service():
    assert categorize_invoice("Deloitte", "consulting engagement") == "SERVICE"


def test_categorization_defaults_to_supplier():
    assert categorize_invoice("Acme Metals Inc", "aluminum sheets") == "SUPPLIER"


# ---------------------------------------------------------------------------
# Accounting ledger (SQLite :memory:)
# ---------------------------------------------------------------------------

def test_ledger_insert_and_fetch():
    ledger = AccountingLedger(":memory:")

    record_id = ledger.insert_invoice(VALID_INVOICE, category="SUPPLIER")
    stored = ledger.get_invoice(record_id)

    assert record_id.startswith("LED-")
    assert stored["invoice_number"] == "INV-1001"
    assert stored["vendor_name"] == "Acme Metals Inc"
    assert stored["amount_total"] == 2500.75
    assert stored["category"] == "SUPPLIER"
    assert stored["status"] == "RECORDED"
    assert ledger.count() == 1
    ledger.close()


def test_ledger_duplicate_detection():
    ledger = AccountingLedger(":memory:")
    ledger.insert_invoice(VALID_INVOICE, category="SUPPLIER")

    assert ledger.is_duplicate("INV-1001", "Acme Metals Inc") is True
    # Same number but a different vendor is NOT a duplicate.
    assert ledger.is_duplicate("INV-1001", "Other Vendor") is False
    assert ledger.is_duplicate("INV-9999", "Acme Metals Inc") is False
    ledger.close()


# ---------------------------------------------------------------------------
# Slack alerts
# ---------------------------------------------------------------------------

def test_slack_alert_posts_to_webhook():
    notifier = SlackNotifier("https://hooks.slack.com/services/T/B/X")
    message = format_alert("duplicate invoice", VALID_INVOICE)

    # Patch requests.post in slack_handler's namespace, where it is used.
    with patch("slack_handler.requests.post") as mock_post:
        mock_post.return_value = MagicMock(status_code=200)
        result = notifier.send_alert(message)

    assert result is True
    mock_post.assert_called_once_with(
        "https://hooks.slack.com/services/T/B/X",
        json={"text": message},
        timeout=10,
    )
    assert "INV-1001" in message
    assert "duplicate invoice" in message


def test_slack_alert_without_webhook_is_noop():
    notifier = SlackNotifier(None)
    with patch("slack_handler.requests.post") as mock_post:
        assert notifier.send_alert("msg") is False
    mock_post.assert_not_called()


# ---------------------------------------------------------------------------
# End-to-end pipeline (mocked extractor + Slack, real :memory: ledger)
# ---------------------------------------------------------------------------

def make_processor(llm_content):
    """Processor with a mocked Groq client, real ledger, mocked notifier."""
    extractor = InvoiceExtractor(client=make_mock_groq_client(llm_content))
    ledger = AccountingLedger(":memory:")
    notifier = MagicMock(spec=SlackNotifier)
    return InvoiceProcessor(extractor, ledger, notifier), ledger, notifier


def test_pipeline_stores_valid_invoice():
    processor, ledger, notifier = make_processor(json.dumps(VALID_INVOICE))

    result = processor.process("raw invoice text")

    assert result["status"] == STATUS_STORED
    assert result["category"] == "SUPPLIER"
    assert ledger.get_invoice(result["record_id"]) is not None
    notifier.send_alert.assert_not_called()


def test_pipeline_rejects_invalid_invoice_and_alerts():
    bad = dict(VALID_INVOICE, amount_total=-5)
    processor, ledger, notifier = make_processor(json.dumps(bad))

    result = processor.process("raw invoice text")

    assert result["status"] == STATUS_REJECTED
    assert "amount must be a positive number" in result["errors"]
    assert ledger.count() == 0
    notifier.send_alert.assert_called_once()


def test_pipeline_detects_duplicate_and_alerts():
    processor, ledger, notifier = make_processor(json.dumps(VALID_INVOICE))

    first = processor.process("raw invoice text")
    second = processor.process("raw invoice text")

    assert first["status"] == STATUS_STORED
    assert second["status"] == STATUS_DUPLICATE
    assert ledger.count() == 1
    notifier.send_alert.assert_called_once()
