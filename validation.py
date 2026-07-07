"""Pure validation functions for extracted invoice data.

No I/O side effects: every function takes plain values and returns
results, so tests never need mocks here.
"""

from datetime import datetime

# Fields that must be present and non-empty on every invoice.
REQUIRED_FIELDS = (
    "invoice_number",
    "vendor_name",
    "amount_total",
    "currency",
    "invoice_date",
)


def is_valid_amount(value):
    """True if `value` is a positive number (int, float, or numeric string)."""
    if isinstance(value, bool):  # bool is an int subclass; reject explicitly
        return False
    try:
        return float(value) > 0
    except (TypeError, ValueError):
        return False


def is_valid_date(value):
    """True if `value` is a string in strict YYYY-MM-DD format."""
    if not isinstance(value, str):
        return False
    try:
        datetime.strptime(value, "%Y-%m-%d")
        return True
    except ValueError:
        return False


def validate_invoice(data):
    """Validate an extracted invoice dict.

    Returns (is_valid, errors) where errors is a list of short,
    exact strings describing each failure.
    """
    errors = []

    for field in REQUIRED_FIELDS:
        value = data.get(field)
        if value is None or (isinstance(value, str) and not value.strip()):
            errors.append(f"missing field: {field}")

    amount = data.get("amount_total")
    if amount is not None and not is_valid_amount(amount):
        errors.append("amount must be a positive number")

    date = data.get("invoice_date")
    if date is not None and not is_valid_date(date):
        errors.append("invalid date: expected YYYY-MM-DD")

    return (len(errors) == 0, errors)
