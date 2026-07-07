# Invoice Automation System

[![Tests](https://github.com/Lawanya1998/Invoice-automation/actions/workflows/tests.yml/badge.svg)](https://github.com/Lawanya1998/Invoice-automation/actions/workflows/tests.yml)

Automated invoice processing pipeline for supply chain and procurement
operations. Raw invoice text goes in; validated, categorized, deduplicated
ledger entries come out — with Slack alerts for anything that needs a human.

**Pipeline:** extract → validate → categorize → dedupe → store or escalate

```
                 ┌──────────────┐
 invoice text ──▶│  extraction   │  Groq LLM (llama-3.3-70b-versatile)
                 └──────┬───────┘  pulls out structured fields as JSON
                        ▼
                 ┌──────────────┐
                 │  validation   │  required fields, positive amount,
                 └──────┬───────┘  strict YYYY-MM-DD date
                        ▼
                 ┌──────────────┐
                 │ categorization│  keyword match → SERVICE / UTILITY / SUPPLIER
                 └──────┬───────┘
                        ▼
                 ┌──────────────┐
                 │    dedupe     │  same invoice_number + vendor_name
                 └──────┬───────┘  already in the ledger?
                        ▼
            ┌───────────┴────────────┐
            ▼                        ▼
     ┌────────────┐          ┌──────────────┐
     │   SQLite    │          │ Slack alert   │  validation failure
     │   ledger    │          │  (webhook)    │  or duplicate
     └────────────┘          └──────────────┘
```

## Features

- **LLM extraction** — `invoice_number`, `vendor_name`, `amount_total`,
  `currency`, `invoice_date`, `description` extracted from free-form text
  via the Groq API; tolerant of markdown-fenced responses
- **Strict validation** — pure functions, exact error messages, no I/O
- **Keyword categorization** — SERVICE, UTILITY, or SUPPLIER (default)
- **Duplicate detection** — same invoice number + vendor is rejected
- **Accounting ledger** — SQLite table with generated `LED-…` IDs
- **Slack escalation** — formatted webhook alert on any rejection;
  alerting never crashes the pipeline
- **Fully testable** — every external dependency (Groq client, ledger,
  notifier) is injected, so the 18-test suite runs offline in under a second

## Project structure

| File | Responsibility |
|---|---|
| `invoice_processor.py` | Orchestrates the full pipeline |
| `extraction.py` | Groq LLM extraction (injectable client) |
| `validation.py` | Pure validation functions |
| `categorization.py` | Keyword-based categorization |
| `accounting.py` | SQLite ledger read/write + dedupe |
| `slack_handler.py` | Slack webhook alerts |
| `test_invoice_system.py` | Pytest suite (18 tests, no network) |
| `requirements.txt` | Exact pinned dependencies |

## Setup

Requires Python 3.11+.

```bash
git clone https://github.com/Lawanya1998/Invoice-automation.git
cd Invoice-automation
pip install -r requirements.txt
```

Configuration is via environment variables (a `.env` file is also loaded):

| Variable | Required | Purpose |
|---|---|---|
| `GROQ_API_KEY` | yes (for live runs) | Groq API key — free at https://console.groq.com |
| `SLACK_WEBHOOK_URL` | no | Incoming-webhook URL for alerts; unset = alerts skipped |

## Usage

Process an invoice from stdin.

Linux / macOS:

```bash
export GROQ_API_KEY="your_key_here"
echo "Invoice #INV-500 from Acme Metals Inc, dated 2026-07-01,
total \$15,400 USD for aluminum sheet stock" | python invoice_processor.py
```

Windows (PowerShell):

```powershell
$env:GROQ_API_KEY = "your_key_here"
'Invoice #INV-500 from Acme Metals Inc, dated 2026-07-01, total $15,400 USD for aluminum sheet stock' | python invoice_processor.py
```

Alternatively, skip the shell setup entirely: create a `.env` file in the
project folder containing `GROQ_API_KEY=your_key_here` — it is loaded
automatically and already listed in `.gitignore`.

Example results:

```python
{'status': 'STORED', 'record_id': 'LED-4CF729F2ABEA', 'category': 'SUPPLIER'}
{'status': 'DUPLICATE', 'errors': ['duplicate invoice']}
{'status': 'REJECTED', 'errors': ['amount must be a positive number']}
```

Or use it as a library with your own wiring:

```python
from accounting import AccountingLedger
from extraction import InvoiceExtractor
from invoice_processor import InvoiceProcessor
from slack_handler import SlackNotifier

processor = InvoiceProcessor(
    extractor=InvoiceExtractor(),            # uses GROQ_API_KEY
    ledger=AccountingLedger("ledger.db"),
    notifier=SlackNotifier(webhook_url=None),
)
result = processor.process("raw invoice text...")
```

## Testing

The suite needs **no API key and no network** — the Groq client and Slack
webhook are mocked, and the ledger uses SQLite `:memory:`.

```bash
pytest test_invoice_system.py -v
# ============================== 18 passed ==============================
```

## Design notes

- **Dependency injection everywhere.** `InvoiceProcessor` receives its
  extractor, ledger, and notifier; `InvoiceExtractor` accepts a pre-built
  client. Tests never construct a real SDK client or touch the network.
- **Validation is pure.** `validation.py` takes plain values and returns
  `(is_valid, errors)` — no side effects, no clock coupling, exact strings.
- **Failure is a first-class outcome.** Rejected and duplicate invoices
  return structured results and trigger Slack alerts; they never raise
  out of the pipeline.
