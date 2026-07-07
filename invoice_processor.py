"""Invoice processing pipeline orchestrator.

Pipeline: extract -> validate -> categorize -> dedupe -> store or escalate.
On any validation failure or duplicate, a formatted alert is sent to Slack
and the invoice is NOT stored.
"""

import os

from accounting import AccountingLedger
from categorization import categorize_invoice
from extraction import ExtractionError, InvoiceExtractor
from slack_handler import SlackNotifier, format_alert
from validation import validate_invoice

# Result status values returned by InvoiceProcessor.process()
STATUS_STORED = "STORED"
STATUS_REJECTED = "REJECTED"
STATUS_DUPLICATE = "DUPLICATE"
STATUS_FAILED = "FAILED"


class InvoiceProcessor:
    """Runs the full invoice pipeline using injected collaborators.

    All dependencies (extractor, ledger, notifier) are passed in, which
    keeps this class trivial to unit-test with mocks.
    """

    def __init__(self, extractor, ledger, notifier):
        self.extractor = extractor
        self.ledger = ledger
        self.notifier = notifier

    def process(self, invoice_text):
        """Process one raw invoice text. Returns a result dict.

        Result always contains "status"; on success it also has
        "record_id" and "category", on failure "errors".
        """
        # 1. Extract structured data via the LLM.
        try:
            data = self.extractor.extract(invoice_text)
        except ExtractionError as exc:
            reason = str(exc)
            self.notifier.send_alert(format_alert(reason, {}))
            return {"status": STATUS_FAILED, "errors": [reason]}

        # 2. Validate required fields, amount, and date format.
        is_valid, errors = validate_invoice(data)
        if not is_valid:
            self.notifier.send_alert(format_alert("; ".join(errors), data))
            return {"status": STATUS_REJECTED, "errors": errors}

        # 3. Reject duplicates (same invoice_number + vendor_name).
        if self.ledger.is_duplicate(data["invoice_number"], data["vendor_name"]):
            reason = "duplicate invoice"
            self.notifier.send_alert(format_alert(reason, data))
            return {"status": STATUS_DUPLICATE, "errors": [reason]}

        # 4. Categorize and store in the accounting ledger.
        category = categorize_invoice(
            data.get("vendor_name"), data.get("description")
        )
        record_id = self.ledger.insert_invoice(data, category, status="RECORDED")
        return {
            "status": STATUS_STORED,
            "record_id": record_id,
            "category": category,
        }


def build_processor(db_path="ledger.db"):
    """Wire up a processor with real collaborators from environment config.

    Requires GROQ_API_KEY; SLACK_WEBHOOK_URL is optional (alerts become
    no-ops when unset).
    """
    extractor = InvoiceExtractor()
    ledger = AccountingLedger(db_path)
    notifier = SlackNotifier(os.environ.get("SLACK_WEBHOOK_URL"))
    return InvoiceProcessor(extractor, ledger, notifier)


if __name__ == "__main__":
    import sys

    from dotenv import load_dotenv

    load_dotenv()
    text = sys.stdin.read()
    if not text.strip():
        print("Usage: cat invoice.txt | python invoice_processor.py")
        sys.exit(1)
    print(build_processor().process(text))
