"""Keyword-based invoice categorization.

Categories:
- UTILITY:  power, water, telecom and similar recurring utilities
- SERVICE:  consulting, maintenance, software and other services
- SUPPLIER: physical goods / materials (the default for anything else)
"""

CATEGORY_SERVICE = "SERVICE"
CATEGORY_UTILITY = "UTILITY"
CATEGORY_SUPPLIER = "SUPPLIER"

UTILITY_KEYWORDS = (
    "electric", "electricity", "power", "water", "gas", "energy",
    "internet", "broadband", "telecom", "phone", "utility", "waste",
)

SERVICE_KEYWORDS = (
    "consulting", "service", "maintenance", "repair", "cleaning",
    "legal", "audit", "marketing", "software", "subscription",
    "support", "training", "logistics",
)


def categorize_invoice(vendor_name, description=None):
    """Return the category for an invoice based on keyword matching.

    Matches against the lowercased vendor name and description.
    UTILITY keywords are checked first (they are the most specific),
    then SERVICE; anything unmatched defaults to SUPPLIER.
    """
    haystack = f"{vendor_name or ''} {description or ''}".lower()

    for keyword in UTILITY_KEYWORDS:
        if keyword in haystack:
            return CATEGORY_UTILITY

    for keyword in SERVICE_KEYWORDS:
        if keyword in haystack:
            return CATEGORY_SERVICE

    return CATEGORY_SUPPLIER
