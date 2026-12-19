"""Gemini AI integration for structured invoice data extraction.

Uses the official ``google-genai`` Python SDK to parse raw invoice text
(produced by ``extractor.py``) into a strictly validated JSON schema.

Security & Accuracy Guarantees:
- Reads ``GEMINI_API_KEY`` strictly from environment variables via ``config.py``.
- Never logs or exposes the API key in return payloads, warnings, or errors.
- Instructs Gemini to use ``null`` for missing/unreadable fields and never invent values.
- Validates every AI response against Pydantic schemas before returning it.
"""

from __future__ import annotations

import json
import re
from typing import Any

from pydantic import BaseModel, Field, ValidationError

import config

try:
    from google import genai
    from google.genai import errors as genai_errors
    from google.genai import types
except ImportError:
    genai = None  # type: ignore[assignment]
    genai_errors = None  # type: ignore[assignment]
    types = None  # type: ignore[assignment]


# ---------------------------------------------------------------------------
# Strict JSON Output Schema (validated with Pydantic)
# ---------------------------------------------------------------------------

class LineItemSchema(BaseModel):
    """Single invoice line item."""

    description: str | None = Field(
        default=None,
        description="Item or service description exactly as written on the invoice.",
    )
    quantity: float | None = Field(
        default=None,
        description="Numeric quantity, or null if missing/unreadable.",
    )
    unit_price: float | None = Field(
        default=None,
        description="Numeric unit price without currency symbols, or null if missing/unreadable.",
    )
    amount: float | None = Field(
        default=None,
        description="Numeric line total as shown on the invoice, or null if missing/unreadable.",
    )


class InvoiceDataSchema(BaseModel):
    """Structured invoice data schema returned by Gemini extraction."""

    vendor_name: str | None = Field(
        default=None,
        description="Legal/business name of the vendor issuing the invoice.",
    )
    vendor_address: str | None = Field(
        default=None,
        description="Vendor street/city/postal address if present.",
    )
    invoice_number: str | None = Field(
        default=None,
        description="Invoice identifier/number exactly as printed.",
    )
    invoice_date: str | None = Field(
        default=None,
        description="Invoice issue date in YYYY-MM-DD format if unambiguous, else null.",
    )
    due_date: str | None = Field(
        default=None,
        description="Payment due date in YYYY-MM-DD format if unambiguous, else null.",
    )
    purchase_order_number: str | None = Field(
        default=None,
        description="Purchase order (PO) number if present, else null.",
    )
    line_items: list[LineItemSchema] = Field(
        default_factory=list,
        description="List of line items explicitly printed on the invoice.",
    )
    subtotal: float | None = Field(
        default=None,
        description="Subtotal before tax as printed on the invoice, or null if absent.",
    )
    tax: float | None = Field(
        default=None,
        description="Total tax/GST amount as printed on the invoice, or null if absent.",
    )
    grand_total: float | None = Field(
        default=None,
        description="Final grand total / amount due as printed on the invoice, or null if absent.",
    )
    currency: str | None = Field(
        default=None,
        description="ISO currency code (e.g., INR for ₹/Rs./Rupees), or null if not stated.",
    )
    extraction_warnings: list[str] = Field(
        default_factory=list,
        description="Warnings about ambiguous, OCR-noisy, conflicting, or missing fields.",
    )


SYSTEM_INSTRUCTION = """You are a careful accounts-payable invoice extraction assistant for a City Council finance department.

Extract ONLY information explicitly present in the provided raw invoice text.

STRICT RULES:
1. Return valid JSON matching the exact schema provided.
2. Use null for any missing, blank, or unreadable field.
3. NEVER invent, guess, extrapolate, or fabricate invoice values.
4. Do NOT silently calculate missing subtotal, tax, grand total, or line amounts. Extract only what is printed. If a value is missing or unreadable, return null and explain in extraction_warnings.
5. For numeric fields (quantity, unit_price, amount, subtotal, tax, grand_total), strip currency symbols (₹, Rs., INR, etc.) and thousands commas. Output plain numbers or null.
6. Normalize Indian rupee markers ('₹', 'Rs.', 'Rs', 'Rupees', 'INR') to currency code "INR". If no currency is stated anywhere in the text, return null for currency and add a warning noting that currency was not explicitly stated.
7. Format invoice_date and due_date as YYYY-MM-DD when the date is unambiguous. If a date format is ambiguous (e.g. 04/05/2026) or unreadable, return null and add a warning noting the raw text.
8. Add clear, concise entries to extraction_warnings for any OCR artifacts, ambiguous characters, incomplete addresses, mismatched or unclear line items, or unreadable amounts.
"""


# ---------------------------------------------------------------------------
# Security & Error Helpers
# ---------------------------------------------------------------------------

def _sanitize_error(message: str, api_key: str | None = None) -> str:
    """Remove any API key or credential-like token from error messages."""
    cleaned = message or "Unknown error occurred."
    if api_key:
        cleaned = cleaned.replace(api_key, "[REDACTED]")
    # Redact common Google API key patterns just in case an upstream message echoes one
    cleaned = re.sub(r"AIza[0-9A-Za-z_\-]{20,}", "[REDACTED]", cleaned)
    cleaned = re.sub(r"AQ\.[0-9A-Za-z_\-\.]{20,}", "[REDACTED]", cleaned)
    cleaned = re.sub(r"(?i)(key|api_key)=([^&\s]+)", r"\1=[REDACTED]", cleaned)
    return cleaned


def _strip_code_fences(raw: str) -> str:
    """Strip accidental Markdown ```json code fences if returned."""
    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```$", "", text)
    return text.strip()


def _base_ai_result(model_name: str) -> dict[str, Any]:
    """Create a consistent structured response envelope."""
    return {
        "success": False,
        "model": model_name,
        "data": None,
        "warnings": [],
        "error": None,
    }


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def get_invoice_json_schema() -> dict[str, Any]:
    """Return the JSON Schema dictionary for structured invoice extraction."""
    return InvoiceDataSchema.model_json_schema()


def extract_invoice_data(
    raw_text: str,
    model: str | None = None,
) -> dict[str, Any]:
    """Send raw invoice text to Gemini and return validated structured JSON data.

    Parameters
    ----------
    raw_text:
        Raw text extracted from a PDF or image invoice by ``extractor.py``.
    model:
        Optional Gemini model name override. Defaults to ``config.GEMINI_MODEL``.

    Returns
    -------
    dict
        ``{"success": bool, "model": str, "data": dict | None, "warnings": list[str], "error": str | None}``
    """
    model_name = (model or config.GEMINI_MODEL).strip()
    result = _base_ai_result(model_name)

    if not raw_text or not raw_text.strip():
        result["error"] = "No invoice text was provided to send to Gemini."
        return result

    if genai is None or types is None:
        result["error"] = (
            "The official 'google-genai' SDK is not installed. "
            "Run 'pip install google-genai' to enable AI extraction."
        )
        return result

    api_key = config.get_gemini_api_key()
    if not api_key:
        result["error"] = (
            "GEMINI_API_KEY is not configured in your environment or .env file."
        )
        return result

    prompt = (
        "Extract all structured invoice fields from the raw invoice text below. "
        "Remember: use null for anything missing or unreadable, never invent values, "
        "and flag ambiguities in extraction_warnings.\n\n"
        "--- RAW INVOICE TEXT START ---\n"
        f"{raw_text.strip()}\n"
        "--- RAW INVOICE TEXT END ---"
    )

    try:
        client = genai.Client(api_key=api_key)
        response = client.models.generate_content(
            model=model_name,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_INSTRUCTION,
                response_mime_type="application/json",
                response_schema=InvoiceDataSchema,
                temperature=0.0,
            ),
        )
    except Exception as exc:
        if genai_errors is not None and isinstance(exc, genai_errors.APIError):
            code = getattr(exc, "code", None)
            msg = getattr(exc, "message", None) or str(exc)
            prefix = f"Gemini API error (HTTP {code}): " if code else "Gemini API error: "
            result["error"] = _sanitize_error(f"{prefix}{msg}", api_key)
        else:
            result["error"] = _sanitize_error(f"Failed to contact Gemini API: {exc}", api_key)
        return result

    response_text = getattr(response, "text", None)
    if not response_text or not str(response_text).strip():
        result["error"] = "Gemini returned an empty response. Please try again."
        return result

    # Parse JSON strictly
    cleaned_json = _strip_code_fences(str(response_text))
    try:
        parsed_payload = json.loads(cleaned_json)
    except json.JSONDecodeError as exc:
        result["error"] = f"Gemini returned invalid JSON that could not be parsed: {exc.msg}."
        return result

    if not isinstance(parsed_payload, dict):
        result["error"] = "Gemini returned JSON that was not an object matching the invoice schema."
        return result

    # Validate against Pydantic schema
    try:
        validated = InvoiceDataSchema.model_validate(parsed_payload)
    except ValidationError as exc:
        first_issues = [
            f"{'.'.join(str(p) for p in err['loc'])}: {err['msg']}"
            for err in exc.errors()[:5]
        ]
        result["error"] = (
            "Gemini response failed schema validation: " + "; ".join(first_issues)
        )
        return result

    data = validated.model_dump(mode="json")
    warnings = list(data.get("extraction_warnings", []))

    # Extra safety check: normalize "INR" warning if currency was not explicitly stated
    if data.get("currency") is None and not any("currency" in w.lower() for w in warnings):
        warnings.append(
            f"Currency was not explicitly detected in the invoice text; "
            f"display defaults to {config.DEFAULT_CURRENCY} ({config.CURRENCY_SYMBOL})."
        )
        data["extraction_warnings"] = warnings

    result["success"] = True
    result["data"] = data
    result["warnings"] = warnings
    return result


def parse_invoice_with_gemini(raw_text: str) -> dict[str, Any]:
    """Backward-compatible wrapper around ``extract_invoice_data``."""
    return extract_invoice_data(raw_text)
