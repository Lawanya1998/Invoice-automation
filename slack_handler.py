"""Slack webhook posting logic for invoice processing alerts."""

import requests


def format_alert(reason, invoice_data):
    """Build a short, readable Slack alert message.

    `reason` is a one-line explanation (e.g. joined validation errors);
    `invoice_data` is whatever was extracted, possibly incomplete.
    """
    invoice_number = invoice_data.get("invoice_number") or "UNKNOWN"
    vendor_name = invoice_data.get("vendor_name") or "UNKNOWN"
    return (
        ":rotating_light: *Invoice processing alert*\n"
        f"*Invoice:* {invoice_number}\n"
        f"*Vendor:* {vendor_name}\n"
        f"*Reason:* {reason}"
    )


class SlackNotifier:
    """Posts alert messages to a Slack incoming-webhook URL."""

    def __init__(self, webhook_url):
        self.webhook_url = webhook_url

    def send_alert(self, message):
        """POST `message` to the webhook. Returns True on HTTP 200.

        Returns False (without raising) when no webhook is configured or
        the request fails, so alerting never crashes the pipeline.
        """
        if not self.webhook_url:
            return False
        try:
            response = requests.post(
                self.webhook_url, json={"text": message}, timeout=10
            )
        except requests.RequestException:
            return False
        return response.status_code == 200
