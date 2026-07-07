"""SQLite read/write logic for the accounting ledger."""

import sqlite3
import uuid
from datetime import datetime, timezone


class AccountingLedger:
    """Stores validated invoices in a SQLite ledger table.

    Table creation runs unconditionally in __init__ (CREATE TABLE IF NOT
    EXISTS), so a fresh :memory: database is immediately usable in tests.
    """

    def __init__(self, db_path=":memory:"):
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS ledger (
                id TEXT PRIMARY KEY,
                invoice_number TEXT NOT NULL,
                vendor_name TEXT NOT NULL,
                amount_total REAL NOT NULL,
                currency TEXT NOT NULL,
                invoice_date TEXT NOT NULL,
                description TEXT,
                category TEXT NOT NULL,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        self.conn.commit()

    def is_duplicate(self, invoice_number, vendor_name):
        """True if an invoice with this number + vendor is already stored."""
        row = self.conn.execute(
            "SELECT 1 FROM ledger WHERE invoice_number = ? AND vendor_name = ?",
            (invoice_number, vendor_name),
        ).fetchone()
        return row is not None

    def insert_invoice(self, invoice, category, status="RECORDED"):
        """Insert a validated invoice and return its generated ledger ID."""
        record_id = f"LED-{uuid.uuid4().hex[:12].upper()}"
        self.conn.execute(
            """
            INSERT INTO ledger (
                id, invoice_number, vendor_name, amount_total, currency,
                invoice_date, description, category, status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                record_id,
                invoice["invoice_number"],
                invoice["vendor_name"],
                float(invoice["amount_total"]),
                invoice["currency"],
                invoice["invoice_date"],
                invoice.get("description"),
                category,
                status,
                datetime.now(timezone.utc).isoformat(),
            ),
        )
        self.conn.commit()
        return record_id

    def get_invoice(self, record_id):
        """Return the stored invoice as a dict, or None if not found."""
        row = self.conn.execute(
            "SELECT * FROM ledger WHERE id = ?", (record_id,)
        ).fetchone()
        return dict(row) if row is not None else None

    def count(self):
        """Number of invoices in the ledger."""
        return self.conn.execute("SELECT COUNT(*) FROM ledger").fetchone()[0]

    def close(self):
        self.conn.close()
