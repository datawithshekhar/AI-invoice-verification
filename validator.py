"""Invoice validation and mathematical verification module.

Performs 10 structured checks on extracted invoice data (from Gemini AI,
sample data, or clerk edits in the Streamlit dashboard):

1. Vendor information (name required; address checked for completeness)
2. Invoice number presence
3. Invoice date presence (and due date presence)
4. Date format validity (YYYY-MM-DD) and date ordering (due date >= invoice date)
5. Line-item completeness (rows present, description, quantity, unit price, amount)
6. Line-item arithmetic (quantity * unit price == amount within tolerance)
7. Subtotal reconciliation (sum of line items + adjustments/rounding == subtotal)
8. Grand total reconciliation (subtotal + tax + other charges + rounding - discount == grand total)
9. Currency presence (defaults display to INR / ₹ without fabricating data)
10. Unreadable, uncertain, or flagged extracted fields

Statuses (never auto-approved for payment):
- "Checks passed: ready for clerk review"
- "Needs human review"
- "Potential discrepancy"
"""

from __future__ import annotations

import math
from datetime import date, datetime
from typing import Any

import config

STATUS_CHECKS_PASSED = "Checks passed: ready for clerk review"
STATUS_NEEDS_REVIEW = "Needs human review"
STATUS_DISCREPANCY = "Potential discrepancy"

_UNCERTAIN_MARKERS = {"n/a", "na", "unknown", "unreadable", "unclear", "illegible", "???", "?", "null", "none"}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _fmt_inr(value: float, symbol: str | None = None) -> str:
    """Format a monetary amount in Indian Rupees (INR) with Indian digit grouping."""
    sym = config.CURRENCY_SYMBOL if symbol is None else symbol
    sign = "-" if value < 0 else ""
    whole, frac = f"{abs(value):.2f}".split(".")
    if len(whole) > 3:
        last_three = whole[-3:]
        rest = whole[:-3]
        groups = []
        while len(rest) > 2:
            groups.append(rest[-2:])
            rest = rest[:-2]
        if rest:
            groups.append(rest)
        whole = ",".join(reversed(groups)) + "," + last_three
    return f"{sign}{sym}{whole}.{frac}"


def _to_float(value: Any) -> float | None:
    """Safely convert numeric values to float, returning None if missing or invalid."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        num = float(value)
        return None if (math.isnan(num) or math.isinf(num)) else num
    text = str(value).strip()
    if not text:
        return None
    cleaned = text.replace(",", "").replace("₹", "").replace("Rs.", "").replace("Rs", "").replace("INR", "").strip()
    try:
        num = float(cleaned)
        return None if (math.isnan(num) or math.isinf(num)) else num
    except ValueError:
        return None


def _clean_text(value: Any) -> str:
    """Normalize text field safely to a stripped string."""
    return "" if value is None else str(value).strip()


def _is_uncertain_text(text: str) -> bool:
    """Detect placeholder or OCR-uncertainty tokens."""
    if not text:
        return False
    lower = text.lower().strip()
    if lower in _UNCERTAIN_MARKERS:
        return True
    return "[unreadable]" in lower or "[unclear]" in lower or "??" in lower


def _parse_strict_date(value: Any) -> tuple[date | None, str | None]:
    """Validate a date value as a date object or strict YYYY-MM-DD string.

    Returns ``(parsed_date, error_reason)``.
    - Missing/empty -> ``(None, None)``
    - Valid date -> ``(date_obj, None)``
    - Invalid format -> ``(None, reason_str)``
    """
    if value is None:
        return None, None
    if isinstance(value, datetime):
        return value.date(), None
    if isinstance(value, date):
        return value, None
    text = str(value).strip()
    if not text:
        return None, None
    try:
        return datetime.strptime(text, "%Y-%m-%d").date(), None
    except ValueError:
        return None, f"Invalid date format '{text}' (expected YYYY-MM-DD)."


def _get_line_field(item: dict[str, Any], *keys: str) -> Any:
    """Fetch a field from a line-item dict supporting both snake_case and Title Case."""
    for key in keys:
        if key in item:
            return item[key]
    return None


def _make_check(
    check_id: str,
    name: str,
    status: str,
    detail: str,
) -> dict[str, str]:
    """Build a uniform check entry (status: PASS | WARN | FAIL)."""
    return {
        "id": check_id,
        "name": name,
        "status": status,
        "detail": detail,
    }


# ---------------------------------------------------------------------------
# Public Validation Engine
# ---------------------------------------------------------------------------

def validate_invoice(
    invoice_data: dict[str, Any],
    tolerance: float | None = None,
) -> dict[str, Any]:
    """Run all 10 verification checks on an invoice dict.

    Supports both Gemini/database snake_case keys (``subtotal``, ``tax``,
    ``grand_total``, ``line_items[].description``) and Streamlit UI keys
    (``reported_subtotal``, ``reported_tax``, ``reported_total``,
    ``line_items[].Description``).

    Never returns an auto-approved payment status (``auto_approved`` is always ``False``).
    """
    tol = config.MATH_TOLERANCE if tolerance is None else float(tolerance)
    checks: list[dict[str, str]] = []
    warnings: list[str] = []
    discrepancies: list[str] = []

    def record(check_id: str, name: str, status: str, detail: str) -> None:
        checks.append(_make_check(check_id, name, status, detail))
        if status == "WARN":
            warnings.append(f"{name}: {detail}")
        elif status == "FAIL":
            discrepancies.append(f"{name}: {detail}")

    # 1. Vendor information
    vendor_name = _clean_text(invoice_data.get("vendor_name"))
    vendor_address = _clean_text(invoice_data.get("vendor_address"))
    if not vendor_name:
        record(
            "vendor_info",
            "Vendor Information",
            "WARN",
            "Vendor name is missing or blank.",
        )
    elif not vendor_address:
        record(
            "vendor_info",
            "Vendor Information",
            "WARN",
            f"Vendor name '{vendor_name}' is present, but vendor address is missing.",
        )
    else:
        record(
            "vendor_info",
            "Vendor Information",
            "PASS",
            f"Vendor name and address are present ({vendor_name}).",
        )

    # 2. Invoice number
    invoice_number = _clean_text(invoice_data.get("invoice_number"))
    if not invoice_number:
        record(
            "invoice_number",
            "Invoice Number",
            "WARN",
            "Invoice number is missing or blank.",
        )
    else:
        record(
            "invoice_number",
            "Invoice Number",
            "PASS",
            f"Invoice number present ({invoice_number}).",
        )

    # 3 & 4. Invoice date presence + date formats + ordering
    raw_inv_date = invoice_data.get("invoice_date")
    raw_due_date = invoice_data.get("due_date")
    inv_date, inv_date_err = _parse_strict_date(raw_inv_date)
    due_date, due_date_err = _parse_strict_date(raw_due_date)

    if raw_inv_date is None or _clean_text(raw_inv_date) == "":
        record(
            "invoice_date_present",
            "Invoice Date Presence",
            "WARN",
            "Invoice date is missing.",
        )
    elif inv_date_err:
        record(
            "invoice_date_present",
            "Invoice Date Presence",
            "FAIL",
            f"Invoice date could not be parsed. {inv_date_err}",
        )
    else:
        record(
            "invoice_date_present",
            "Invoice Date Presence",
            "PASS",
            f"Invoice date present ({inv_date.isoformat()}).",
        )

    # Check date format validity & ordering (due date vs invoice date)
    date_format_issues: list[str] = []
    if inv_date_err:
        date_format_issues.append(f"Invoice date: {inv_date_err}")
    if due_date_err:
        date_format_issues.append(f"Due date: {due_date_err}")

    if date_format_issues:
        record(
            "date_validity",
            "Date Formats & Ordering",
            "FAIL",
            " ".join(date_format_issues),
        )
    elif inv_date and due_date and due_date < inv_date:
        record(
            "date_validity",
            "Date Formats & Ordering",
            "FAIL",
            (
                f"Due date ({due_date.isoformat()}) is earlier than "
                f"invoice date ({inv_date.isoformat()})."
            ),
        )
    elif raw_due_date is None or _clean_text(raw_due_date) == "":
        record(
            "date_validity",
            "Date Formats & Ordering",
            "WARN",
            "Due date is missing; verify payment terms manually.",
        )
    elif inv_date and due_date:
        record(
            "date_validity",
            "Date Formats & Ordering",
            "PASS",
            f"Dates valid (issued {inv_date.isoformat()}, due {due_date.isoformat()}).",
        )
    else:
        record(
            "date_validity",
            "Date Formats & Ordering",
            "PASS",
            f"Due date format valid ({due_date.isoformat()}).",
        )

    # 5. Missing line-item information & 6. Line-item calculations
    line_items = invoice_data.get("line_items") or []
    if not isinstance(line_items, list) or len(line_items) == 0:
        record(
            "line_items_complete",
            "Line-Item Completeness",
            "WARN",
            "No line items were extracted from the invoice.",
        )
        record(
            "line_items_math",
            "Line-Item Calculations",
            "WARN",
            "Skipped arithmetic verification because no line items are present.",
        )
        computed_subtotal = 0.0
        has_all_line_amounts = False
    else:
        missing_details: list[str] = []
        calc_errors: list[str] = []
        calc_warnings: list[str] = []
        computed_subtotal = 0.0
        has_all_line_amounts = True

        for idx, item in enumerate(line_items, start=1):
            if not isinstance(item, dict):
                missing_details.append(f"Row {idx} is malformed.")
                has_all_line_amounts = False
                continue

            desc = _clean_text(_get_line_field(item, "description", "Description"))
            qty = _to_float(_get_line_field(item, "quantity", "Quantity"))
            price = _to_float(_get_line_field(item, "unit_price", "Unit Price"))
            amount = _to_float(_get_line_field(item, "amount", "Amount"))

            row_missing = []
            if not desc:
                row_missing.append("description")
            if qty is None:
                row_missing.append("quantity")
            if price is None:
                row_missing.append("unit price")
            if amount is None:
                row_missing.append("amount")
                has_all_line_amounts = False
            else:
                computed_subtotal += amount

            if row_missing:
                missing_details.append(f"Row {idx} missing {', '.join(row_missing)}")

            if qty is not None and qty < 0:
                calc_warnings.append(f"Row {idx} has negative quantity ({qty:g})")
            if price is not None and price < 0:
                calc_warnings.append(f"Row {idx} has negative unit price ({_fmt_inr(price)})")

            if qty is not None and price is not None and amount is not None:
                expected = round(qty * price, 2)
                diff = round(amount - expected, 2)
                if abs(diff) > tol:
                    calc_errors.append(
                        f"Row {idx}: {qty:g} × {_fmt_inr(price)} = {_fmt_inr(expected)}, "
                        f"but invoice shows {_fmt_inr(amount)} (difference {_fmt_inr(diff)})"
                    )

        computed_subtotal = round(computed_subtotal, 2)

        if missing_details:
            record(
                "line_items_complete",
                "Line-Item Completeness",
                "WARN",
                "; ".join(missing_details) + ".",
            )
        else:
            record(
                "line_items_complete",
                "Line-Item Completeness",
                "PASS",
                f"All {len(line_items)} line item(s) have description, quantity, unit price, and amount.",
            )

        if calc_errors:
            record(
                "line_items_math",
                "Line-Item Calculations",
                "FAIL",
                "; ".join(calc_errors) + ".",
            )
        elif calc_warnings:
            record(
                "line_items_math",
                "Line-Item Calculations",
                "WARN",
                "; ".join(calc_warnings) + ".",
            )
        elif not has_all_line_amounts:
            record(
                "line_items_math",
                "Line-Item Calculations",
                "WARN",
                "Could not verify all rows because one or more line amounts are missing.",
            )
        else:
            record(
                "line_items_math",
                "Line-Item Calculations",
                "PASS",
                f"All {len(line_items)} line item(s) match Quantity × Unit Price within ±{_fmt_inr(tol)}.",
            )

    # Documented adjustments & rounding (optional fields)
    raw_subtotal = invoice_data.get("subtotal", invoice_data.get("reported_subtotal"))
    raw_tax = invoice_data.get("tax", invoice_data.get("reported_tax"))
    raw_total = invoice_data.get("grand_total", invoice_data.get("reported_total"))
    subtotal = _to_float(raw_subtotal)
    tax = _to_float(raw_tax)
    grand_total = _to_float(raw_total)

    other_charges = _to_float(invoice_data.get("other_charges")) or 0.0
    rounding = _to_float(invoice_data.get("rounding")) or _to_float(invoice_data.get("round_off")) or 0.0
    discount = _to_float(invoice_data.get("discount")) or 0.0
    subtotal_adjustment = _to_float(invoice_data.get("subtotal_adjustment")) or 0.0
    documented_subtotal_note = _clean_text(
        invoice_data.get("adjustment_note") or invoice_data.get("rounding_note")
    )

    # 7. Subtotal vs sum of line items (accounting for documented rounding/adjustments)
    if subtotal is None:
        record(
            "subtotal_check",
            "Subtotal Reconciliation",
            "WARN",
            (
                f"Subtotal is missing from the invoice. "
                f"Sum of extracted line items is {_fmt_inr(computed_subtotal)}."
            ),
        )
    elif not line_items or not has_all_line_amounts:
        record(
            "subtotal_check",
            "Subtotal Reconciliation",
            "WARN",
            (
                f"Billed subtotal is {_fmt_inr(subtotal)}, but line items are incomplete "
                "so the sum cannot be fully reconciled."
            ),
        )
    else:
        expected_subtotal = round(computed_subtotal + subtotal_adjustment, 2)
        subtotal_diff = round(subtotal - expected_subtotal, 2)
        # Allow exact match OR match when documented rounding accounts for the difference
        if abs(subtotal_diff) <= tol:
            adj_text = (
                f" (including adjustment of {_fmt_inr(subtotal_adjustment)})"
                if subtotal_adjustment
                else ""
            )
            record(
                "subtotal_check",
                "Subtotal Reconciliation",
                "PASS",
                f"Line items sum to {_fmt_inr(expected_subtotal)}{adj_text}, matching billed subtotal {_fmt_inr(subtotal)}.",
            )
        elif rounding and abs(round((expected_subtotal + rounding) - subtotal, 2)) <= tol:
            note_suffix = f" ({documented_subtotal_note})" if documented_subtotal_note else ""
            record(
                "subtotal_check",
                "Subtotal Reconciliation",
                "PASS",
                (
                    f"Line items ({_fmt_inr(computed_subtotal)}) + documented rounding "
                    f"({_fmt_inr(rounding)}){note_suffix} matches subtotal {_fmt_inr(subtotal)}."
                ),
            )
        else:
            record(
                "subtotal_check",
                "Subtotal Reconciliation",
                "FAIL",
                (
                    f"Line items sum to {_fmt_inr(computed_subtotal)}"
                    + (f" (adjusted: {_fmt_inr(expected_subtotal)})" if subtotal_adjustment else "")
                    + f", but billed subtotal is {_fmt_inr(subtotal)} "
                    f"(difference: {_fmt_inr(subtotal_diff)})."
                ),
            )

    # 8. Subtotal + Tax + Other Charges + Rounding - Discount == Grand Total
    if subtotal is None or grand_total is None:
        missing_gt = []
        if subtotal is None:
            missing_gt.append("subtotal")
        if grand_total is None:
            missing_gt.append("grand total")
        record(
            "grand_total_check",
            "Grand Total Reconciliation",
            "WARN",
            f"Cannot reconcile grand total because {', '.join(missing_gt)} is missing.",
        )
    else:
        tax_val = tax if tax is not None else 0.0
        expected_total = round(subtotal + tax_val + other_charges + rounding - discount, 2)
        total_diff = round(grand_total - expected_total, 2)

        parts = [f"Subtotal ({_fmt_inr(subtotal)})"]
        if tax is not None:
            parts.append(f"+ Tax ({_fmt_inr(tax_val)})")
        if other_charges:
            parts.append(f"+ Other Charges ({_fmt_inr(other_charges)})")
        if rounding:
            parts.append(f"+ Rounding ({_fmt_inr(rounding)})")
        if discount:
            parts.append(f"- Discount ({_fmt_inr(discount)})")
        formula = " ".join(parts)

        if tax is None and abs(total_diff) > tol:
            record(
                "grand_total_check",
                "Grand Total Reconciliation",
                "WARN",
                (
                    f"Tax amount is missing. {formula} = {_fmt_inr(expected_total)}, "
                    f"whereas grand total is {_fmt_inr(grand_total)} "
                    f"(gap of {_fmt_inr(total_diff)} may be tax or other charges)."
                ),
            )
        elif abs(total_diff) <= tol:
            record(
                "grand_total_check",
                "Grand Total Reconciliation",
                "PASS",
                f"{formula} equals billed grand total {_fmt_inr(grand_total)}.",
            )
        else:
            record(
                "grand_total_check",
                "Grand Total Reconciliation",
                "FAIL",
                (
                    f"{formula} = {_fmt_inr(expected_total)}, "
                    f"but billed grand total is {_fmt_inr(grand_total)} "
                    f"(difference: {_fmt_inr(total_diff)})."
                ),
            )

    # 9. Currency presence
    currency = _clean_text(invoice_data.get("currency")).upper()
    if not currency:
        record(
            "currency_present",
            "Currency Presence",
            "WARN",
            (
                f"Currency was not explicitly detected on the invoice. "
                f"Display defaults to {config.DEFAULT_CURRENCY} ({config.CURRENCY_SYMBOL}); confirm currency manually."
            ),
        )
    else:
        record(
            "currency_present",
            "Currency Presence",
            "PASS",
            f"Currency explicitly identified as {currency}.",
        )

    # 10. Unreadable or uncertain extracted fields
    uncertain_reasons: list[str] = []
    for warning_msg in invoice_data.get("extraction_warnings") or []:
        msg = _clean_text(warning_msg)
        if msg:
            uncertain_reasons.append(msg)

    for label, value in (
        ("vendor_name", vendor_name),
        ("vendor_address", vendor_address),
        ("invoice_number", invoice_number),
        ("purchase_order_number", _clean_text(invoice_data.get("purchase_order_number") or invoice_data.get("po_number"))),
        ("currency", currency),
    ):
        if _is_uncertain_text(value):
            uncertain_reasons.append(f"Field '{label}' contains uncertain marker '{value}'.")

    if isinstance(line_items, list):
        for idx, item in enumerate(line_items, start=1):
            if isinstance(item, dict):
                desc = _clean_text(_get_line_field(item, "description", "Description"))
                if _is_uncertain_text(desc):
                    uncertain_reasons.append(f"Line item {idx} description contains uncertain marker '{desc}'.")

    if uncertain_reasons:
        # Deduplicate while preserving order
        unique_reasons = list(dict.fromkeys(uncertain_reasons))
        record(
            "uncertain_fields",
            "Field Readability & Certainty",
            "WARN",
            " | ".join(unique_reasons),
        )
    else:
        record(
            "uncertain_fields",
            "Field Readability & Certainty",
            "PASS",
            "No unreadable or uncertain extraction flags reported.",
        )

    # Optional duplicate status pass-through (populated once duplicate_checker.py runs)
    if invoice_data.get("duplicate_found"):
        dup_note = _clean_text(invoice_data.get("duplicate_note")) or "Potential duplicate invoice found."
        record("duplicate_check", "Duplicate Invoice Check", "FAIL", dup_note)

    # Overall status — NEVER auto-approved for payment
    if discrepancies:
        overall = STATUS_DISCREPANCY
        overall_tone = "red"
    elif warnings:
        overall = STATUS_NEEDS_REVIEW
        overall_tone = "amber"
    else:
        overall = STATUS_CHECKS_PASSED
        overall_tone = "green"

    expected_tax_val = round(subtotal * (float(invoice_data.get("tax_rate") or 0.0) / 100.0), 2) if subtotal is not None else 0.0
    expected_grand_val = round((subtotal or 0.0) + (tax or 0.0) + other_charges + rounding - discount, 2)

    return {
        "overall": overall,
        "overall_tone": overall_tone,
        "auto_approved": False,
        "payment_note": "Invoices are never automatically approved for payment. Clerk review is required.",
        "checks": checks,
        "warnings": warnings,
        "discrepancies": discrepancies,
        "computed_subtotal": round(computed_subtotal, 2),
        "expected_tax": expected_tax_val,
        "expected_total": expected_grand_val,
    }
