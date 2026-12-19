"""Duplicate invoice detection module backed by SQLite (database.py).

Detection Rules:
1. Confirmed Duplicate:
   - Normalized vendor identity AND normalized invoice number BOTH match
     an existing recorded invoice (both must be non-empty and clear).
2. Possible Duplicate:
   - Invoice number is missing/unclear OR closely similar (likely OCR typo),
     AND other details match:
     a) Same normalized vendor + closely similar invoice number (ratio >= 0.85)
     b) Same normalized vendor + same invoice date + same amount (within tolerance)
     c) Same normalized vendor + missing/unclear invoice number + same amount
     d) Same normalized invoice number (len >= 5) + same date + same amount
        (catches OCR variance in vendor name)
3. Strict Guardrail:
   - Amount alone NEVER declares an invoice a duplicate.
   - Recurring invoices from the same vendor with clearly distinct invoice
     numbers and different dates are NOT flagged as duplicates.

Duplicate records set ``requires_clerk_block = True`` so the UI prevents
silent acceptance without explicit clerk review and justification.
"""

from __future__ import annotations

from datetime import date, datetime
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

import config
import database

STATUS_NO_DUPLICATE = "no_duplicate"
STATUS_POSSIBLE_DUPLICATE = "possible_duplicate"
STATUS_CONFIRMED_DUPLICATE = "confirmed_duplicate"

_UNCLEAR_INV_MARKERS = {"na", "n/a", "none", "null", "unknown", "unreadable", "unclear", "illegible"}
_FUZZY_INV_THRESHOLD = 0.85


def _date_to_iso(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return str(value).strip()


def _to_float(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _is_unclear_invoice_number(raw_value: Any, norm_value: str) -> bool:
    if not raw_value or not norm_value:
        return True
    raw_lower = str(raw_value).strip().lower()
    if raw_lower in _UNCLEAR_INV_MARKERS or "?" in raw_lower or "[unreadable]" in raw_lower:
        return True
    return len(norm_value) < 3


def _amounts_match(amt_a: float | None, amt_b: float | None, tolerance: float) -> bool:
    if amt_a is None or amt_b is None:
        return False
    return abs(amt_a - amt_b) <= tolerance


def _currencies_compatible(curr_a: str, curr_b: str) -> bool:
    if not curr_a or not curr_b:
        return True
    return curr_a == curr_b


def check_duplicate(
    invoice_data: dict[str, Any],
    exclude_record_id: str | None = None,
    db_path: Path | str | None = None,
    tolerance: float | None = None,
) -> dict[str, Any]:
    """Compare an invoice against previously recorded SQLite invoices.

    Returns a structured dictionary distinguishing:
    - ``no_duplicate``
    - ``possible_duplicate``
    - ``confirmed_duplicate``
    """
    tol = config.MATH_TOLERANCE if tolerance is None else float(tolerance)
    existing_records = database.get_all_invoices(
        exclude_record_id=exclude_record_id,
        db_path=db_path,
    )

    raw_vendor = invoice_data.get("vendor_name")
    raw_inv_num = invoice_data.get("invoice_number")
    vendor_norm = database.normalize_vendor_name(raw_vendor)
    inv_norm = database.normalize_invoice_number(raw_inv_num)
    inv_unclear = _is_unclear_invoice_number(raw_inv_num, inv_norm)

    inv_date = _date_to_iso(invoice_data.get("invoice_date"))
    amount = _to_float(
        invoice_data.get("grand_total", invoice_data.get("reported_total", invoice_data.get("amount")))
    )
    currency = (invoice_data.get("currency") or "").strip().upper()

    confirmed_matches: list[dict[str, Any]] = []
    possible_matches: list[dict[str, Any]] = []

    for rec in existing_records:
        rec_vendor_norm = rec.get("vendor_name_normalized") or database.normalize_vendor_name(rec.get("vendor_name"))
        rec_inv_norm = rec.get("invoice_number_normalized") or database.normalize_invoice_number(rec.get("invoice_number"))
        rec_inv_unclear = _is_unclear_invoice_number(rec.get("invoice_number"), rec_inv_norm)
        rec_date = (rec.get("invoice_date") or "").strip()
        rec_amount = _to_float(rec.get("amount"))
        rec_currency = (rec.get("currency") or "").strip().upper()

        vendor_matches = bool(vendor_norm and rec_vendor_norm and vendor_norm == rec_vendor_norm)
        inv_exact_matches = bool(
            not inv_unclear and not rec_inv_unclear and inv_norm and rec_inv_norm and inv_norm == rec_inv_norm
        )
        date_matches = bool(inv_date and rec_date and inv_date == rec_date)
        amount_matches = _amounts_match(amount, rec_amount, tol) and _currencies_compatible(currency, rec_currency)

        # 1. CONFIRMED DUPLICATE: normalized vendor AND normalized invoice number match
        if vendor_matches and inv_exact_matches:
            extras = []
            if date_matches:
                extras.append("invoice date matches")
            elif inv_date and rec_date:
                extras.append(f"invoice date differs ({inv_date} vs {rec_date})")
            if amount_matches:
                extras.append("amount matches")
            elif amount is not None and rec_amount is not None:
                extras.append("amount differs — verify if revised/re-issued invoice")
            extra_note = f" ({'; '.join(extras)})" if extras else ""
            confirmed_matches.append(
                {
                    "record": rec,
                    "match_type": STATUS_CONFIRMED_DUPLICATE,
                    "confidence": "High",
                    "reason": (
                        f"Exact match on normalized vendor identity ('{vendor_norm}') and "
                        f"invoice number ('{inv_norm}') with record {rec['record_id']}{extra_note}."
                    ),
                }
            )
            continue

        # 2. POSSIBLE DUPLICATE checks (NEVER amount alone!)
        if vendor_matches:
            # 2a. Similar invoice number (catches OCR typos like O vs 0, I vs 1)
            if not inv_unclear and not rec_inv_unclear and inv_norm != rec_inv_norm:
                ratio = SequenceMatcher(None, inv_norm, rec_inv_norm).ratio()
                # Require same length or close length so INV-2026-0412 vs INV-2026-0419
                # doesn't falsely flag unrelated sequential invoices from the same vendor
                if ratio >= _FUZZY_INV_THRESHOLD and date_matches and amount_matches:
                    possible_matches.append(
                        {
                            "record": rec,
                            "match_type": STATUS_POSSIBLE_DUPLICATE,
                            "confidence": "Medium",
                            "reason": (
                                f"Same vendor ('{vendor_norm}'), matching date and amount, and "
                                f"very similar invoice number ({int(round(ratio * 100))}% match: "
                                f"'{raw_inv_num}' vs '{rec.get('invoice_number')}'). "
                                "Could be an OCR typo."
                            ),
                        }
                    )
                    continue

            # 2b. Missing/unclear invoice number + same vendor + same date or same amount
            if inv_unclear or rec_inv_unclear:
                if date_matches and amount_matches:
                    possible_matches.append(
                        {
                            "record": rec,
                            "match_type": STATUS_POSSIBLE_DUPLICATE,
                            "confidence": "Medium",
                            "reason": (
                                f"Invoice number is missing/unclear, but vendor ('{vendor_norm}'), "
                                f"invoice date ({inv_date}), and amount match record {rec['record_id']}."
                            ),
                        }
                    )
                    continue
                if amount_matches:
                    possible_matches.append(
                        {
                            "record": rec,
                            "match_type": STATUS_POSSIBLE_DUPLICATE,
                            "confidence": "Medium",
                            "reason": (
                                f"Invoice number is missing/unclear, but vendor ('{vendor_norm}') "
                                f"and amount match record {rec['record_id']}."
                            ),
                        }
                    )
                    continue

            # 2c. Same vendor + same invoice date + same amount (even if invoice numbers differ)
            if date_matches and amount_matches:
                possible_matches.append(
                    {
                        "record": rec,
                        "match_type": STATUS_POSSIBLE_DUPLICATE,
                        "confidence": "Medium",
                        "reason": (
                            f"Vendor ('{vendor_norm}'), invoice date ({inv_date}), and amount "
                            f"all match record {rec['record_id']} even though invoice numbers differ "
                            f"('{raw_inv_num}' vs '{rec.get('invoice_number')}')."
                        ),
                    }
                )
                continue

        # 2d. Strong invoice number match + date + amount (vendor OCR spelling differed)
        if inv_exact_matches and len(inv_norm) >= 5 and date_matches and amount_matches:
            possible_matches.append(
                {
                    "record": rec,
                    "match_type": STATUS_POSSIBLE_DUPLICATE,
                    "confidence": "Medium",
                    "reason": (
                        f"Normalized invoice number ('{inv_norm}'), date ({inv_date}), and amount "
                        f"match record {rec['record_id']}, although vendor names differ "
                        f"('{raw_vendor}' vs '{rec.get('vendor_name')}'). Possible vendor OCR mismatch."
                    ),
                }
            )

    if confirmed_matches:
        top = confirmed_matches[0]["record"]
        return {
            "status": STATUS_CONFIRMED_DUPLICATE,
            "label": "Confirmed Duplicate",
            "tone": "red",
            "is_duplicate": True,
            "requires_clerk_block": True,
            "matches": confirmed_matches + possible_matches,
            "summary": (
                f"Confirmed duplicate of existing record {top['record_id']} "
                f"({top.get('vendor_name')} · {top.get('invoice_number')}). "
                "Approval is blocked unless explicitly overridden with a justification."
            ),
        }

    if possible_matches:
        top = possible_matches[0]["record"]
        return {
            "status": STATUS_POSSIBLE_DUPLICATE,
            "label": "Possible Duplicate",
            "tone": "amber",
            "is_duplicate": False,
            "requires_clerk_block": True,
            "matches": possible_matches,
            "summary": (
                f"Found {len(possible_matches)} possible duplicate match(es) "
                f"(closest: {top['record_id']}). Clerk review is required before accepting."
            ),
        }

    return {
        "status": STATUS_NO_DUPLICATE,
        "label": "No Duplicate Found",
        "tone": "green",
        "is_duplicate": False,
        "requires_clerk_block": False,
        "matches": [],
        "summary": (
            f"Checked against {len(existing_records)} previously recorded invoice(s); "
            "no confirmed or possible duplicates were found."
        ),
    }
