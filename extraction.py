"""Groq LLM extraction logic for invoice text.

Isolated from the rest of the pipeline so the Groq client can be
injected or patched in tests without any real network calls.
"""

import json
import os

from groq import Groq

MODEL_NAME = "llama-3.3-70b-versatile"

EXTRACTION_PROMPT = """You are an invoice data extraction assistant.
Extract the following fields from the invoice text and return ONLY a JSON
object with exactly these keys (use null for anything you cannot find):

- invoice_number (string)
- vendor_name (string)
- amount_total (number)
- currency (3-letter code, e.g. "USD")
- invoice_date (string, YYYY-MM-DD)
- description (string, short summary of what was billed)

Return raw JSON only. No markdown, no explanations.

Invoice text:
"""


class ExtractionError(Exception):
    """Raised when the LLM response cannot be parsed into invoice data."""


class InvoiceExtractor:
    """Extracts structured invoice data from raw text via the Groq API.

    A pre-built client can be injected (used by tests); otherwise a real
    Groq client is created from the GROQ_API_KEY environment variable.
    """

    def __init__(self, client=None, api_key=None, model=MODEL_NAME):
        if client is None:
            client = Groq(api_key=api_key or os.environ.get("GROQ_API_KEY"))
        self.client = client
        self.model = model

    def extract(self, invoice_text):
        """Return a dict of invoice fields extracted from `invoice_text`.

        Raises ExtractionError if the model response is not valid JSON.
        """
        response = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "user", "content": EXTRACTION_PROMPT + invoice_text}
            ],
            temperature=0.0,
        )
        content = response.choices[0].message.content
        return self._parse_response(content)

    @staticmethod
    def _parse_response(content):
        """Parse the model's reply into a dict, tolerating markdown fences."""
        if content is None:
            raise ExtractionError("empty response from model")
        text = content.strip()
        # Models sometimes wrap JSON in ```json ... ``` despite instructions.
        if text.startswith("```"):
            text = text.strip("`")
            if text.startswith("json"):
                text = text[len("json"):]
            text = text.strip()
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ExtractionError(f"invalid JSON from model: {exc}") from exc
        if not isinstance(data, dict):
            raise ExtractionError("model response is not a JSON object")
        return data
