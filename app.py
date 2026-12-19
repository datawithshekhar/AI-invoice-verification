"""City Council Accounts Department — AI Invoice Verification System.

Frontend dashboard built with Streamlit using sample invoice data.
No AI API, OCR engine, or database calls are connected yet; each module
will be integrated step by step in subsequent phases.
"""

from __future__ import annotations

import base64
import copy
import html
import time
from datetime import date, datetime
from typing import Any

import pandas as pd
import streamlit as st
from PIL import Image

import ai_extractor
import config
import database
import duplicate_checker
import extractor
import validator

# ---------------------------------------------------------------------------
# Sample Data (used when no document is uploaded; AI API is not connected)
# ---------------------------------------------------------------------------

SAMPLE_INVOICES: dict[str, dict[str, Any]] = {
    "CIV-2026-0412 — CivicRoad Infrastructure Ltd. (Balanced)": {
        "vendor_name": "CivicRoad Infrastructure Ltd.",
        "vendor_address": "420 Municipal Way, Suite 300, Oakridge",
        "vendor_tax_id": "TAX-88-4019283",
        "invoice_number": "INV-2026-0412",
        "po_number": "PO-PW-2026-118",
        "department": "Public Works & Roads",
        "invoice_date": date(2026, 12, 5),
        "due_date": date(2027, 1, 4),
        "tax_rate": 8.0,
        "line_items": [
            {
                "Description": "Asphalt Patching & Resurfacing (Oak St.)",
                "Quantity": 12.0,
                "Unit Price": 850.00,
                "Amount": 10200.00,
            },
            {
                "Description": "Traffic Control & Signage Crew (Days)",
                "Quantity": 5.0,
                "Unit Price": 620.00,
                "Amount": 3100.00,
            },
            {
                "Description": "Roadway Striping & Reflective Paint",
                "Quantity": 1.0,
                "Unit Price": 1550.00,
                "Amount": 1550.00,
            },
        ],
        "reported_subtotal": 14850.00,
        "reported_tax": 1188.00,
        "reported_total": 16038.00,
        "currency": "INR",
        "duplicate_found": False,
        "duplicate_note": "No matching vendor/invoice number found in council records.",
    },
    "CIV-2026-0419 — GreenPark Landscaping Services (Math Mismatch)": {
        "vendor_name": "GreenPark Landscaping Services",
        "vendor_address": "95 Parkview Terrace, Oakridge",
        "vendor_tax_id": "TAX-44-7721094",
        "invoice_number": "INV-2026-0419",
        "po_number": "PO-PK-2026-084",
        "department": "Parks & Recreation",
        "invoice_date": date(2026, 12, 10),
        "due_date": date(2026, 12, 24),
        "tax_rate": 8.0,
        "line_items": [
            {
                "Description": "Winter Turf Maintenance (Central Park)",
                "Quantity": 3.0,
                "Unit Price": 900.00,
                "Amount": 2700.00,
            },
            {
                "Description": "Tree Pruning & Debris Removal",
                "Quantity": 10.0,
                "Unit Price": 150.00,
                "Amount": 1500.00,
            },
        ],
        # Intentional discrepancy so reviewers can test correction workflow
        "reported_subtotal": 4350.00,
        "reported_tax": 348.00,
        "reported_total": 4698.00,
        "currency": "INR",
        "duplicate_found": False,
        "duplicate_note": "No matching vendor/invoice number found in council records.",
    },
}

SAMPLE_QUEUE_ROWS = [
    {
        "Invoice #": "INV-2026-0408",
        "Vendor": "MetroGrid Utilities Corp.",
        "Department": "Facilities & Energy",
        "Invoice Date": "2026-12-01",
        "Due Date": "2026-12-31",
        "Grand Total": 9420.50,
        "Status": "Approved",
    },
    {
        "Invoice #": "INV-2026-0410",
        "Vendor": "ClearWater Environmental Lab",
        "Department": "Water & Sanitation",
        "Invoice Date": "2026-12-03",
        "Due Date": "2027-01-02",
        "Grand Total": 3180.00,
        "Status": "Approved",
    },
    {
        "Invoice #": "INV-2026-0412",
        "Vendor": "CivicRoad Infrastructure Ltd.",
        "Department": "Public Works & Roads",
        "Invoice Date": "2026-12-05",
        "Due Date": "2027-01-04",
        "Grand Total": 16038.00,
        "Status": "Pending Review",
    },
    {
        "Invoice #": "INV-2026-0419",
        "Vendor": "GreenPark Landscaping Services",
        "Department": "Parks & Recreation",
        "Invoice Date": "2026-12-10",
        "Due Date": "2026-12-24",
        "Grand Total": 4698.00,
        "Status": "Flagged",
    },
    {
        "Invoice #": "INV-2026-0421",
        "Vendor": "CivicPrint Municipal Supplies",
        "Department": "Administration",
        "Invoice Date": "2026-12-14",
        "Due Date": "2027-01-13",
        "Grand Total": 1245.25,
        "Status": "Approved",
    },
]

DEPARTMENTS = [
    "Public Works & Roads",
    "Parks & Recreation",
    "Water & Sanitation",
    "Facilities & Energy",
    "Public Safety",
    "Administration",
    "Finance & Revenue",
]

MATH_TOLERANCE = config.MATH_TOLERANCE
DEFAULT_CURRENCY = config.DEFAULT_CURRENCY
CURRENCY_SYMBOL = config.CURRENCY_SYMBOL


# ---------------------------------------------------------------------------
# Styling (clean white theme with subtle civic blue accents)
# ---------------------------------------------------------------------------

def inject_custom_styles() -> None:
    """Apply clean municipal dashboard CSS styling."""
    st.markdown(
        """
        <style>
        .stApp {
            background-color: #FFFFFF;
            color: #0F172A;
        }
        [data-testid="stSidebar"] {
            background-color: #F8FAFC;
            border-right: 1px solid #E2E8F0;
        }
        [data-testid="stHeader"] {
            background-color: rgba(255, 255, 255, 0.92);
        }
        .block-container {
            padding-top: 1.5rem;
            padding-bottom: 2.5rem;
            max-width: 1320px;
        }

        /* Header banner */
        .cc-header {
            background: linear-gradient(135deg, #F8FAFF 0%, #EFF6FF 100%);
            border: 1px solid #DBEAFE;
            border-left: 4px solid #1D4ED8;
            border-radius: 10px;
            padding: 1.1rem 1.4rem;
            margin-bottom: 1.25rem;
            display: flex;
            justify-content: space-between;
            align-items: center;
            gap: 1rem;
            flex-wrap: wrap;
        }
        .cc-header-kicker {
            font-size: 0.72rem;
            font-weight: 700;
            letter-spacing: 0.08em;
            text-transform: uppercase;
            color: #1D4ED8;
            margin-bottom: 0.2rem;
        }
        .cc-header-title {
            font-size: 1.55rem;
            font-weight: 700;
            color: #0F172A;
            margin: 0;
            line-height: 1.25;
        }
        .cc-header-sub {
            font-size: 0.88rem;
            color: #475569;
            margin-top: 0.25rem;
        }

        /* Sidebar brand */
        .cc-sidebar-brand {
            padding: 0.6rem 0.2rem 0.9rem 0.2rem;
            border-bottom: 1px solid #E2E8F0;
            margin-bottom: 1rem;
        }
        .cc-sidebar-title {
            font-size: 1.02rem;
            font-weight: 700;
            color: #0F172A;
            margin: 0;
        }
        .cc-sidebar-sub {
            font-size: 0.76rem;
            color: #1D4ED8;
            font-weight: 600;
            letter-spacing: 0.04em;
            text-transform: uppercase;
            margin-top: 0.15rem;
        }

        /* KPI cards */
        .cc-kpi {
            background: #FFFFFF;
            border: 1px solid #E2E8F0;
            border-radius: 10px;
            padding: 0.9rem 1.05rem;
            box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
        }
        .cc-kpi-label {
            font-size: 0.76rem;
            font-weight: 600;
            color: #64748B;
            text-transform: uppercase;
            letter-spacing: 0.04em;
        }
        .cc-kpi-value {
            font-size: 1.38rem;
            font-weight: 700;
            color: #0F172A;
            margin-top: 0.2rem;
        }
        .cc-kpi-note {
            font-size: 0.75rem;
            color: #64748B;
            margin-top: 0.1rem;
        }

        /* Section headers */
        .cc-section-head {
            display: flex;
            align-items: center;
            justify-content: space-between;
            border-bottom: 1px solid #E2E8F0;
            padding-bottom: 0.45rem;
            margin: 0.2rem 0 0.85rem 0;
        }
        .cc-section-title {
            font-size: 1.02rem;
            font-weight: 700;
            color: #0F172A;
            margin: 0;
        }

        /* Pills & badges */
        .cc-pill {
            display: inline-block;
            font-size: 0.74rem;
            font-weight: 600;
            padding: 0.24rem 0.65rem;
            border-radius: 999px;
            border: 1px solid transparent;
            white-space: nowrap;
        }
        .cc-pill-blue {
            background: #EFF6FF;
            border-color: #BFDBFE;
            color: #1D4ED8;
        }
        .cc-pill-green {
            background: #ECFDF5;
            border-color: #A7F3D0;
            color: #065F46;
        }
        .cc-pill-amber {
            background: #FFFBEB;
            border-color: #FDE68A;
            color: #92400E;
        }
        .cc-pill-red {
            background: #FEF2F2;
            border-color: #FECACA;
            color: #991B1B;
        }
        .cc-pill-slate {
            background: #F1F5F9;
            border-color: #CBD5E1;
            color: #334155;
        }

        /* Field grid */
        .cc-field-grid {
            display: grid;
            grid-template-columns: repeat(2, minmax(0, 1fr));
            gap: 0.65rem;
            margin-bottom: 0.9rem;
        }
        .cc-field {
            background: #F8FAFC;
            border: 1px solid #E2E8F0;
            border-radius: 8px;
            padding: 0.6rem 0.8rem;
        }
        .cc-field-label {
            font-size: 0.72rem;
            font-weight: 600;
            color: #64748B;
            text-transform: uppercase;
            letter-spacing: 0.04em;
        }
        .cc-field-val {
            font-size: 0.93rem;
            font-weight: 600;
            color: #0F172A;
            margin-top: 0.15rem;
            word-break: break-word;
        }

        /* Totals box */
        .cc-totals {
            background: #F8FAFF;
            border: 1px solid #DBEAFE;
            border-radius: 8px;
            padding: 0.8rem 1rem;
            margin-top: 0.5rem;
        }
        .cc-total-row {
            display: flex;
            justify-content: space-between;
            font-size: 0.9rem;
            color: #334155;
            padding: 0.22rem 0;
        }
        .cc-total-grand {
            display: flex;
            justify-content: space-between;
            font-size: 1.08rem;
            font-weight: 700;
            color: #1E3A8A;
            border-top: 1px solid #BFDBFE;
            margin-top: 0.35rem;
            padding-top: 0.5rem;
        }

        /* Verification checks */
        .cc-check-item {
            display: flex;
            justify-content: space-between;
            align-items: center;
            gap: 0.75rem;
            padding: 0.5rem 0.7rem;
            border: 1px solid #E2E8F0;
            border-radius: 8px;
            margin-bottom: 0.45rem;
            background: #FFFFFF;
            font-size: 0.86rem;
        }
        .cc-check-label {
            color: #0F172A;
            font-weight: 500;
        }
        .cc-check-detail {
            color: #64748B;
            font-size: 0.78rem;
            display: block;
            margin-top: 0.1rem;
        }

        /* Paper preview card for sample invoice */
        .cc-paper {
            background: #FFFFFF;
            border: 1px solid #CBD5E1;
            border-top: 4px solid #1D4ED8;
            border-radius: 8px;
            padding: 1.1rem 1.2rem;
            box-shadow: 0 2px 6px rgba(15, 23, 42, 0.05);
            font-size: 0.84rem;
            color: #1E293B;
        }
        .cc-paper table {
            width: 100%;
            border-collapse: collapse;
            margin-top: 0.65rem;
            font-size: 0.8rem;
        }
        .cc-paper th {
            text-align: left;
            background: #EFF6FF;
            color: #1E3A8A;
            padding: 0.38rem 0.45rem;
            border-bottom: 1px solid #BFDBFE;
        }
        .cc-paper td {
            padding: 0.36rem 0.45rem;
            border-bottom: 1px solid #E2E8F0;
        }
        .cc-paper .num {
            text-align: right;
        }

        /* Primary button accent */
        div.stButton > button[kind="primary"] {
            background-color: #1D4ED8;
            border-color: #1D4ED8;
            color: #FFFFFF;
            font-weight: 600;
        }
        div.stButton > button[kind="primary"]:hover {
            background-color: #1E40AF;
            border-color: #1E40AF;
        }

        /* Info box tint */
        .cc-file-meta {
            background: #F8FAFC;
            border: 1px solid #E2E8F0;
            border-radius: 8px;
            padding: 0.55rem 0.8rem;
            font-size: 0.82rem;
            color: #334155;
            margin-bottom: 0.65rem;
            display: flex;
            justify-content: space-between;
            flex-wrap: wrap;
            gap: 0.4rem;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------------------
# Helpers: Validation, Formatting, Session State
# ---------------------------------------------------------------------------

def fmt_money(value: float) -> str:
    """Format numeric value as Indian Rupees (INR) with Indian digit grouping."""
    sign = "-" if value < 0 else ""
    abs_val = abs(value)
    whole, frac = f"{abs_val:.2f}".split(".")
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
    return f"{sign}{CURRENCY_SYMBOL}{whole}.{frac}"


def compute_verification(invoice: dict[str, Any]) -> dict[str, Any]:
    """Delegate all verification checks to validator.py."""
    return validator.validate_invoice(invoice, tolerance=MATH_TOLERANCE)


def status_pill(text: str, tone: str = "slate") -> str:
    """Return HTML markup for a styled status pill."""
    safe_text = html.escape(text)
    return f'<span class="cc-pill cc-pill-{tone}">{safe_text}</span>'


def render_sample_paper_preview(invoice: dict[str, Any]) -> None:
    """Render a clean mock invoice preview when no file is uploaded."""
    rows_html = ""
    for item in invoice.get("line_items", []):
        desc = html.escape(str(item.get("Description", "")))
        qty = float(item.get("Quantity") or 0.0)
        price = float(item.get("Unit Price") or 0.0)
        amt = float(item.get("Amount") or 0.0)
        rows_html += (
            f"<tr>"
            f"<td>{desc}</td>"
            f'<td class="num">{qty:g}</td>'
            f'<td class="num">{fmt_money(price)}</td>'
            f'<td class="num">{fmt_money(amt)}</td>'
            f"</tr>"
        )

    vendor = html.escape(invoice.get("vendor_name", ""))
    address = html.escape(invoice.get("vendor_address", ""))
    tax_id = html.escape(invoice.get("vendor_tax_id", ""))
    inv_no = html.escape(invoice.get("invoice_number", ""))
    po_no = html.escape(invoice.get("po_number", ""))
    inv_date = invoice.get("invoice_date")
    due_date = invoice.get("due_date")
    inv_date_str = inv_date.isoformat() if isinstance(inv_date, date) else str(inv_date)
    due_date_str = due_date.isoformat() if isinstance(due_date, date) else str(due_date)
    subtotal = fmt_money(float(invoice.get("reported_subtotal") or 0.0))
    tax = fmt_money(float(invoice.get("reported_tax") or 0.0))
    total = fmt_money(float(invoice.get("reported_total") or 0.0))
    tax_rate = float(invoice.get("tax_rate") or 0.0)

    st.markdown(
        f"""
        <div class="cc-paper">
            <div style="display:flex; justify-content:space-between; align-items:flex-start; gap:0.75rem;">
                <div>
                    <div style="font-size:1rem; font-weight:700; color:#0F172A;">{vendor}</div>
                    <div style="color:#64748B; font-size:0.76rem;">{address}</div>
                    <div style="color:#64748B; font-size:0.76rem;">{tax_id}</div>
                </div>
                <div style="text-align:right;">
                    <div style="font-size:0.95rem; font-weight:700; color:#1D4ED8;">INVOICE</div>
                    <div style="font-weight:600;">{inv_no}</div>
                    <div style="font-size:0.75rem; color:#64748B;">Ref: {po_no}</div>
                </div>
            </div>
            <div style="margin-top:0.65rem; display:flex; justify-content:space-between; font-size:0.76rem; color:#475569; background:#F8FAFC; padding:0.4rem 0.55rem; border-radius:6px;">
                <span><strong>Bill To:</strong> City Council Accounts Dept. &nbsp;|&nbsp; <strong>Currency:</strong> {DEFAULT_CURRENCY} ({CURRENCY_SYMBOL})</span>
                <span><strong>Issued:</strong> {html.escape(inv_date_str)} &nbsp;|&nbsp; <strong>Due:</strong> {html.escape(due_date_str)}</span>
            </div>
            <table>
                <thead>
                    <tr>
                        <th>Description</th>
                        <th class="num">Qty</th>
                        <th class="num">Unit Price</th>
                        <th class="num">Amount</th>
                    </tr>
                </thead>
                <tbody>{rows_html}</tbody>
            </table>
            <div style="margin-top:0.65rem; text-align:right; font-size:0.8rem; color:#334155;">
                <div>Subtotal: <strong>{subtotal}</strong></div>
                <div>Tax ({tax_rate:.1f}%): <strong>{tax}</strong></div>
                <div style="font-size:0.94rem; color:#1E3A8A; margin-top:0.2rem;">
                    Grand Total: <strong>{total}</strong>
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_uploaded_preview(uploaded_file: Any) -> None:
    """Preview an uploaded PDF, JPG, or PNG file safely without optional extras."""
    file_bytes = uploaded_file.getvalue()
    size_kb = len(file_bytes) / 1024
    file_type = uploaded_file.type or "application/octet-stream"
    safe_name = html.escape(uploaded_file.name)

    st.markdown(
        f"""
        <div class="cc-file-meta">
            <span><strong>File:</strong> {safe_name}</span>
            <span><strong>Size:</strong> {size_kb:,.1f} KB &nbsp;|&nbsp; <strong>Type:</strong> {html.escape(file_type)}</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    lower_name = uploaded_file.name.lower()
    if lower_name.endswith((".jpg", ".jpeg", ".png")):
        try:
            image = Image.open(uploaded_file)
            st.image(image, caption=f"Preview: {uploaded_file.name}", width="stretch")
        except Exception as exc:
            st.error(f"Could not render image preview: {exc}")
    elif lower_name.endswith(".pdf"):
        preview_imgs, total_pages, preview_err = extractor.render_pdf_preview_images(file_bytes, max_pages=5)
        if preview_imgs:
            for idx, page_img in enumerate(preview_imgs, start=1):
                st.image(page_img, caption=f"{uploaded_file.name} — Page {idx} of {total_pages}", width="stretch")
            if total_pages > len(preview_imgs):
                st.caption(f"Showing first {len(preview_imgs)} of {total_pages} pages in preview. All pages will be extracted.")
        else:
            if preview_err:
                st.warning(f"Could not render PDF page preview: {preview_err}")
            b64_pdf = base64.b64encode(file_bytes).decode("utf-8")
            pdf_html = (
                f'<iframe src="data:application/pdf;base64,{b64_pdf}" '
                f'width="100%" height="420" '
                f'style="border:1px solid #CBD5E1; border-radius:8px; background:#F8FAFC;">'
                f"</iframe>"
            )
            st.markdown(pdf_html, unsafe_allow_html=True)

        st.download_button(
            label="Download Uploaded PDF",
            data=file_bytes,
            file_name=uploaded_file.name,
            mime="application/pdf",
            width="stretch",
        )
    else:
        st.warning("Unsupported file type. Please upload a PDF, JPG, or PNG invoice.")


def init_session_state() -> None:
    """Initialize Streamlit session state with defaults."""
    default_key = next(iter(SAMPLE_INVOICES))
    if "selected_sample_key" not in st.session_state:
        st.session_state.selected_sample_key = default_key
    if "extracted_invoice" not in st.session_state:
        st.session_state.extracted_invoice = None
    if "extraction_source" not in st.session_state:
        st.session_state.extraction_source = ""
    if "review_decision" not in st.session_state:
        st.session_state.review_decision = None
    if "reviewer_notes" not in st.session_state:
        st.session_state.reviewer_notes = ""
    if "editor_version" not in st.session_state:
        st.session_state.editor_version = 0
    if "raw_extraction_result" not in st.session_state:
        st.session_state.raw_extraction_result = None
    if "ai_extraction_result" not in st.session_state:
        st.session_state.ai_extraction_result = None
    if "extraction_mode" not in st.session_state:
        st.session_state.extraction_mode = None
    if "current_record_id" not in st.session_state:
        st.session_state.current_record_id = None
    if "current_file_name" not in st.session_state:
        st.session_state.current_file_name = None
    if "original_extracted_snapshot" not in st.session_state:
        st.session_state.original_extracted_snapshot = None
    if "reviewer_name" not in st.session_state:
        st.session_state.reviewer_name = ""
    if "reviewer_id" not in st.session_state:
        st.session_state.reviewer_id = ""


def _parse_iso_date(value: str | None) -> date | None:
    """Safely parse YYYY-MM-DD strings into date objects, returning None if invalid."""
    if not value:
        return None
    try:
        return date.fromisoformat(str(value).strip())
    except ValueError:
        return None


def ai_data_to_ui_invoice(ai_data: dict[str, Any]) -> dict[str, Any]:
    """Convert validated Gemini JSON output into the dashboard's invoice dict."""
    ui_items = []
    for item in ai_data.get("line_items") or []:
        ui_items.append(
            {
                "Description": item.get("description") or "",
                "Quantity": float(item["quantity"]) if item.get("quantity") is not None else 0.0,
                "Unit Price": float(item["unit_price"]) if item.get("unit_price") is not None else 0.0,
                "Amount": float(item["amount"]) if item.get("amount") is not None else 0.0,
            }
        )

    subtotal = ai_data.get("subtotal")
    tax = ai_data.get("tax")
    grand_total = ai_data.get("grand_total")
    inferred_tax_rate = 0.0
    if subtotal and tax is not None and float(subtotal) > 0:
        inferred_tax_rate = round((float(tax) / float(subtotal)) * 100.0, 2)

    return {
        "vendor_name": ai_data.get("vendor_name") or "",
        "vendor_address": ai_data.get("vendor_address") or "",
        "vendor_tax_id": "",
        "invoice_number": ai_data.get("invoice_number") or "",
        "po_number": ai_data.get("purchase_order_number") or "",
        "department": DEPARTMENTS[0],
        "invoice_date": _parse_iso_date(ai_data.get("invoice_date")),
        "due_date": _parse_iso_date(ai_data.get("due_date")),
        "tax_rate": inferred_tax_rate,
        "line_items": ui_items,
        "reported_subtotal": float(subtotal) if subtotal is not None else None,
        "reported_tax": float(tax) if tax is not None else None,
        "reported_total": float(grand_total) if grand_total is not None else None,
        "currency": ai_data.get("currency"),
        "extraction_warnings": list(ai_data.get("extraction_warnings") or []),
        "duplicate_found": False,
        "duplicate_note": "Database duplicate check will run once database.py is connected.",
    }


def load_sample_into_state(sample_key: str, source_label: str) -> None:
    """Copy a sample invoice into session state and reset review status."""
    st.session_state.extracted_invoice = copy.deepcopy(SAMPLE_INVOICES[sample_key])
    st.session_state.original_extracted_snapshot = copy.deepcopy(SAMPLE_INVOICES[sample_key])
    st.session_state.extraction_source = source_label
    st.session_state.review_decision = None
    st.session_state.reviewer_notes = ""
    st.session_state.extraction_mode = "sample"
    st.session_state.raw_extraction_result = None
    st.session_state.ai_extraction_result = None
    st.session_state.current_record_id = None
    st.session_state.current_file_name = f"sample_{SAMPLE_INVOICES[sample_key]['invoice_number']}.pdf"
    st.session_state.editor_version += 1


def render_raw_extraction_panel(result: dict[str, Any]) -> None:
    """Display structured raw text extracted from an uploaded PDF or image invoice."""
    method_labels = {
        "digital_pdf": ("Digital PDF (PyMuPDF)", "green"),
        "ocr_pdf": ("Scanned PDF (Tesseract OCR)", "blue"),
        "mixed_pdf": ("Mixed PDF (Digital + OCR)", "amber"),
        "ocr_image": ("Image (Tesseract OCR)", "blue"),
        "none": ("Extraction Failed", "red"),
    }
    method_text, method_tone = method_labels.get(
        result.get("extraction_method", "none"),
        (str(result.get("extraction_method", "unknown")), "slate"),
    )

    total_chars = len(result.get("full_text", ""))
    st.markdown(
        f"""
        <div class="cc-field-grid">
            <div class="cc-field">
                <div class="cc-field-label">Uploaded File</div>
                <div class="cc-field-val">{html.escape(str(result.get("file_name", "")))}</div>
            </div>
            <div class="cc-field">
                <div class="cc-field-label">Extraction Method</div>
                <div class="cc-field-val">{status_pill(method_text, method_tone)}</div>
            </div>
            <div class="cc-field">
                <div class="cc-field-label">Pages Processed</div>
                <div class="cc-field-val">{int(result.get("page_count") or 0)}</div>
            </div>
            <div class="cc-field">
                <div class="cc-field-label">Characters Extracted</div>
                <div class="cc-field-val">{total_chars:,}</div>
            </div>
        </div>
        <div style="font-size:0.78rem; color:#475569; margin:-0.35rem 0 0.75rem 0;">
            <strong>Default Currency:</strong> {html.escape(str(result.get("currency", DEFAULT_CURRENCY)))} ({html.escape(str(result.get("currency_symbol", CURRENCY_SYMBOL)))}) — Indian Rupees
        </div>
        """,
        unsafe_allow_html=True,
    )

    if not result.get("success"):
        st.error(result.get("error") or "Failed to extract text from the uploaded document.")

    for warn in result.get("warnings", []):
        st.warning(warn)

    full_text = result.get("full_text", "")
    if full_text:
        st.markdown("**Extracted Raw Text**")
        st.text_area(
            "Extracted Raw Text",
            value=full_text,
            height=340,
            label_visibility="collapsed",
        )
        base_stem = str(result.get("file_name", "invoice")).rsplit(".", 1)[0]
        st.download_button(
            label="Download Extracted Text (.txt)",
            data=full_text.encode("utf-8"),
            file_name=f"{base_stem}_extracted.txt",
            mime="text/plain",
            width="stretch",
        )

    pages = result.get("pages", [])
    if pages:
        with st.expander(f"Page-by-Page Breakdown ({len(pages)} page{'s' if len(pages) != 1 else ''})", expanded=False):
            for page_info in pages:
                p_num = page_info.get("page_number")
                p_method = page_info.get("method")
                p_chars = page_info.get("char_count", 0)
                st.markdown(f"**Page {p_num}** — `{p_method}` ({p_chars:,} chars)")
                if page_info.get("warning"):
                    st.caption(f"Note: {page_info['warning']}")
                st.code(page_info.get("text") or "(no text detected)", language=None)

    with st.expander("Structured Output (JSON)", expanded=False):
        st.json(result)

    st.info(
        "Raw text extraction is complete (**no AI API used yet**). "
        "Structured field parsing (vendor, dates, line items, INR totals) will be connected "
        "when we implement `ai_extractor.py`."
    )


# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------

def render_header(active_page: str) -> None:
    """Render the City Council Accounts Department header banner."""
    if config.is_gemini_configured():
        badge = status_pill("OCR + Gemini AI Ready", "green")
    else:
        badge = status_pill("OCR Ready · API Key Missing", "amber")
    subtitles = {
        "Invoice Verification": "Upload, preview, extract, verify, and approve municipal vendor invoices.",
        "Verification Queue": "Track pending, approved, and flagged vendor invoices across city departments.",
        "System Status": "Overview of department configuration and upcoming module integrations.",
    }
    st.markdown(
        f"""
        <div class="cc-header">
            <div>
                <div class="cc-header-kicker">City Council · Accounts Payable Department</div>
                <div class="cc-header-title">AI Invoice Verification System</div>
                <div class="cc-header-sub">{html.escape(subtitles.get(active_page, ""))}</div>
            </div>
            <div>{badge}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_kpi_strip() -> None:
    """Display top summary KPIs sourced live from SQLite."""
    counts = database.get_status_counts()
    pending_count = counts.get("Pending Clerk Review", 0)
    reviewed_count = counts.get("Reviewed", 0) + counts.get("Approved", 0)
    investigate_count = (
        counts.get("Requires Further Investigation", 0)
        + counts.get("Flagged for Review", 0)
        + counts.get("Rejected", 0)
        + counts.get("Rejected - Duplicate", 0)
    )

    mode = st.session_state.extraction_mode
    raw_res = st.session_state.raw_extraction_result
    inv = st.session_state.extracted_invoice

    if mode == "document" and raw_res is not None:
        if inv and inv.get("reported_total") is not None:
            kpi_4_label = "Active Invoice Total"
            kpi_4_value = fmt_money(float(inv["reported_total"]))
            kpi_4_color = "#1D4ED8"
            kpi_4_note = inv.get("invoice_number") or "AI Extracted"
        else:
            kpi_4_label = "Last Extraction"
            kpi_4_value = "Success" if raw_res.get("success") else "Failed"
            kpi_4_color = "#065F46" if raw_res.get("success") else "#991B1B"
            kpi_4_note = f"{len(raw_res.get('full_text', '')):,} chars · {raw_res.get('page_count', 0)} page(s)"
    else:
        kpi_4_label = "Active Invoice Total"
        kpi_4_value = fmt_money(float(inv["reported_total"])) if (inv and inv.get("reported_total") is not None) else "—"
        kpi_4_color = "#1D4ED8"
        kpi_4_note = (inv.get("invoice_number") or "Active Invoice") if inv else "No invoice extracted yet"

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        st.markdown(
            f"""
            <div class="cc-kpi">
                <div class="cc-kpi-label">Pending Review</div>
                <div class="cc-kpi-value">{pending_count}</div>
                <div class="cc-kpi-note">Awaiting clerk verification</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with k2:
        st.markdown(
            f"""
            <div class="cc-kpi">
                <div class="cc-kpi-label">Reviewed</div>
                <div class="cc-kpi-value" style="color:#065F46;">{reviewed_count}</div>
                <div class="cc-kpi-note">Clerk check done (not paid)</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with k3:
        st.markdown(
            f"""
            <div class="cc-kpi">
                <div class="cc-kpi-label">Investigation / Rejected</div>
                <div class="cc-kpi-value" style="color:#991B1B;">{investigate_count}</div>
                <div class="cc-kpi-note">Needs follow-up or rejected</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with k4:
        st.markdown(
            f"""
            <div class="cc-kpi">
                <div class="cc-kpi-label">{html.escape(kpi_4_label)}</div>
                <div class="cc-kpi-value" style="color:{kpi_4_color};">{html.escape(kpi_4_value)}</div>
                <div class="cc-kpi-note">{html.escape(kpi_4_note)}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )


def render_verification_workspace() -> None:
    """Render the main 2-column invoice verification workspace + human review."""
    render_kpi_strip()
    st.markdown("<div style='height:0.9rem;'></div>", unsafe_allow_html=True)

    left_col, right_col = st.columns([1.0, 1.15], gap="large")

    # -----------------------------------------------------------------------
    # Left Column: Upload, Preview & Extract Trigger
    # -----------------------------------------------------------------------
    with left_col:
        with st.container(border=True):
            st.markdown(
                '<div class="cc-section-head">'
                '<span class="cc-section-title">1. Upload Invoice Document</span>'
                f'{status_pill("PDF · JPG · PNG", "slate")}'
                "</div>",
                unsafe_allow_html=True,
            )

            uploaded_file = st.file_uploader(
                "Upload vendor invoice",
                type=["pdf", "jpg", "jpeg", "png"],
                help="Supported formats: PDF, JPG, JPEG, and PNG.",
            )

            selected_sample = st.selectbox(
                "Sample invoice dataset (used when no file is uploaded)",
                options=list(SAMPLE_INVOICES.keys()),
                key="selected_sample_key",
            )

            if st.button(
                "Extract Invoice",
                type="primary",
                width="stretch",
                icon=":material/document_scanner:",
            ):
                if uploaded_file is not None:
                    with st.spinner("Step 1/2: Reading invoice document (PyMuPDF / Tesseract OCR)..."):
                        raw_result = extractor.extract_document(uploaded_file)

                    st.session_state.raw_extraction_result = raw_result
                    st.session_state.extraction_mode = "document"
                    st.session_state.review_decision = None
                    st.session_state.reviewer_notes = ""
                    st.session_state.ai_extraction_result = None
                    st.session_state.extracted_invoice = None
                    st.session_state.current_record_id = None
                    st.session_state.current_file_name = uploaded_file.name

                    if raw_result["success"]:
                        with st.spinner("Step 2/2: Parsing structured invoice fields with Gemini AI..."):
                            ai_result = ai_extractor.extract_invoice_data(raw_result["full_text"])
                        st.session_state.ai_extraction_result = ai_result
                        if ai_result["success"] and ai_result["data"]:
                            ui_inv = ai_data_to_ui_invoice(ai_result["data"])
                            st.session_state.extracted_invoice = ui_inv
                            st.session_state.original_extracted_snapshot = copy.deepcopy(ui_inv)
                            st.session_state.extraction_source = (
                                f"{uploaded_file.name} · {raw_result['extraction_method']} + Gemini ({ai_result['model']})"
                            )
                            st.session_state.editor_version += 1
                            st.toast("Invoice extracted and structured by Gemini AI.", icon=":material/check_circle:")
                        else:
                            st.toast("Raw text extracted, but AI parsing failed.", icon=":material/warning:")
                    else:
                        st.toast("Could not extract text from this file.", icon=":material/error:")
                    st.rerun()
                else:
                    with st.spinner("Loading sample invoice data..."):
                        time.sleep(0.35)
                    load_sample_into_state(
                        selected_sample,
                        f"Sample invoice: {SAMPLE_INVOICES[selected_sample]['invoice_number']}",
                    )
                    st.toast("Sample invoice data loaded.", icon=":material/check_circle:")
                    st.rerun()

        with st.container(border=True):
            preview_label = "Uploaded File Preview" if uploaded_file is not None else "Sample Invoice Preview"
            st.markdown(
                '<div class="cc-section-head">'
                '<span class="cc-section-title">2. Invoice Preview</span>'
                f'{status_pill(preview_label, "blue")}'
                "</div>",
                unsafe_allow_html=True,
            )

            if uploaded_file is not None:
                render_uploaded_preview(uploaded_file)
            else:
                render_sample_paper_preview(SAMPLE_INVOICES[selected_sample])
                st.caption("Upload a PDF/JPG/PNG above to preview your own invoice, or click **Extract Invoice** to test with this sample.")

    # -----------------------------------------------------------------------
    # Right Column: Extracted Info, Line Items, Totals & Verification Status
    # -----------------------------------------------------------------------
    with right_col:
        mode = st.session_state.extraction_mode
        raw_res = st.session_state.raw_extraction_result
        ai_res = st.session_state.ai_extraction_result
        invoice = st.session_state.extracted_invoice

        if mode == "document" and ai_res and ai_res.get("success") and invoice:
            badge_label = "Gemini AI Extracted"
            badge_tone = "green"
        elif mode == "document" and raw_res is not None:
            badge_label = "Raw Text Only (AI Error)" if raw_res.get("success") else "Extraction Failed"
            badge_tone = "amber" if raw_res.get("success") else "red"
        elif mode == "sample" and invoice:
            badge_label = "Sample Output"
            badge_tone = "blue"
        else:
            badge_label = "Awaiting Extraction"
            badge_tone = "slate"

        with st.container(border=True):
            st.markdown(
                '<div class="cc-section-head">'
                '<span class="cc-section-title">3. Extracted Invoice Information</span>'
                f'{status_pill(badge_label, badge_tone)}'
                "</div>",
                unsafe_allow_html=True,
            )

            if mode == "document" and raw_res is not None and not invoice:
                if ai_res and ai_res.get("error"):
                    st.error(f"Gemini AI extraction failed: {ai_res['error']}")
                render_raw_extraction_panel(raw_res)
            elif not invoice:
                st.info(
                    "Upload a PDF, JPG, or PNG invoice and click **Extract Invoice** to run "
                    "document reading + Gemini AI structured extraction. Or leave the uploader empty "
                    "and click **Extract Invoice** to explore the structured sample dashboard."
                )
            else:
                st.caption(f"Source: {st.session_state.extraction_source}")
                inv_date = invoice.get("invoice_date")
                due_date = invoice.get("due_date")
                inv_date_str = inv_date.isoformat() if isinstance(inv_date, date) else (str(inv_date) if inv_date else "Not found")
                due_date_str = due_date.isoformat() if isinstance(due_date, date) else (str(due_date) if due_date else "Not found")
                vendor_display = str(invoice.get("vendor_name") or "").strip() or "Not found"
                address_display = str(invoice.get("vendor_address") or "").strip()
                inv_num_display = str(invoice.get("invoice_number") or "").strip() or "Not found"
                po_display = str(invoice.get("po_number") or "").strip() or "Not available"
                currency_display = str(invoice.get("currency") or "").strip() or f"{DEFAULT_CURRENCY} (default)"

                st.markdown(
                    f"""
                    <div class="cc-field-grid">
                        <div class="cc-field">
                            <div class="cc-field-label">Vendor Name</div>
                            <div class="cc-field-val">{html.escape(vendor_display)}</div>
                        </div>
                        <div class="cc-field">
                            <div class="cc-field-label">Invoice Number</div>
                            <div class="cc-field-val">{html.escape(inv_num_display)}</div>
                        </div>
                        <div class="cc-field">
                            <div class="cc-field-label">Invoice Date</div>
                            <div class="cc-field-val">{html.escape(inv_date_str)}</div>
                        </div>
                        <div class="cc-field">
                            <div class="cc-field-label">Due Date</div>
                            <div class="cc-field-val">{html.escape(due_date_str)}</div>
                        </div>
                        <div class="cc-field">
                            <div class="cc-field-label">Department</div>
                            <div class="cc-field-val">{html.escape(str(invoice.get("department", "")))}</div>
                        </div>
                        <div class="cc-field">
                            <div class="cc-field-label">Purchase Order</div>
                            <div class="cc-field-val">{html.escape(po_display)}</div>
                        </div>
                    </div>
                    <div style="font-size:0.78rem; color:#475569; margin:-0.35rem 0 0.75rem 0;">
                        <strong>Currency:</strong> {html.escape(currency_display)} ({CURRENCY_SYMBOL})
                        {f' &nbsp;|&nbsp; <strong>Vendor Address:</strong> {html.escape(address_display)}' if address_display else ''}
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

                # Show AI / OCR warnings if any
                combined_warnings = list(invoice.get("extraction_warnings") or [])
                if mode == "document" and raw_res:
                    for w in raw_res.get("warnings") or []:
                        if w not in combined_warnings:
                            combined_warnings.append(w)
                if combined_warnings:
                    with st.expander(f"Extraction Warnings ({len(combined_warnings)})", expanded=True):
                        for w in combined_warnings:
                            st.warning(w)

                # Line-item table
                st.markdown("**Line Items**")
                items_df = pd.DataFrame(invoice.get("line_items", []))
                if not items_df.empty:
                    st.dataframe(
                        items_df,
                        hide_index=True,
                        width="stretch",
                        column_config={
                            "Description": st.column_config.TextColumn("Description", width="large"),
                            "Quantity": st.column_config.NumberColumn("Quantity", format="%.2f"),
                            "Unit Price": st.column_config.NumberColumn("Unit Price (₹)", format="₹%.2f"),
                            "Amount": st.column_config.NumberColumn("Amount (₹)", format="₹%.2f"),
                        },
                    )
                else:
                    st.warning("No line items recorded.")

                # Subtotal, Tax & Grand Total (preserve null visibly if AI couldn't read a value)
                raw_sub = invoice.get("reported_subtotal")
                raw_tax = invoice.get("reported_tax")
                raw_total = invoice.get("reported_total")
                tax_rate = float(invoice.get("tax_rate") or 0.0)
                sub_str = fmt_money(float(raw_sub)) if raw_sub is not None else "Not found (null)"
                tax_str = fmt_money(float(raw_tax)) if raw_tax is not None else "Not found (null)"
                total_str = fmt_money(float(raw_total)) if raw_total is not None else "Not found (null)"
                tax_label = f"Tax ({tax_rate:.1f}%)" if (raw_sub is not None and raw_tax is not None and tax_rate > 0) else "Tax / GST"
                st.markdown(
                    f"""
                    <div class="cc-totals">
                        <div class="cc-total-row">
                            <span>Subtotal</span>
                            <strong>{sub_str}</strong>
                        </div>
                        <div class="cc-total-row">
                            <span>{tax_label}</span>
                            <strong>{tax_str}</strong>
                        </div>
                        <div class="cc-total-grand">
                            <span>Grand Total</span>
                            <span>{total_str}</span>
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

                # Keep original extracted raw text & validated JSON accessible for verification
                if mode == "document" and raw_res is not None:
                    st.markdown("<div style='height:0.65rem;'></div>", unsafe_allow_html=True)
                    with st.expander("Original Extracted Raw Text (for verification)", expanded=False):
                        render_raw_extraction_panel(raw_res)
                    if ai_res and ai_res.get("data"):
                        with st.expander("Validated Gemini JSON Output", expanded=False):
                            st.json(ai_res["data"])

        # Verification Status & Duplicate Detection Section
        if invoice:
            dup_result = duplicate_checker.check_duplicate(
                invoice,
                exclude_record_id=st.session_state.current_record_id,
            )
            invoice_for_validation = dict(invoice)
            if dup_result["status"] == duplicate_checker.STATUS_CONFIRMED_DUPLICATE:
                invoice_for_validation["duplicate_found"] = True
                invoice_for_validation["duplicate_note"] = dup_result["summary"]
            else:
                invoice_for_validation["duplicate_found"] = False

            results = validator.validate_invoice(invoice_for_validation, tolerance=MATH_TOLERANCE)
            with st.container(border=True):
                st.markdown(
                    '<div class="cc-section-head">'
                    '<span class="cc-section-title">4. Verification Status</span>'
                    f'{status_pill(results["overall"], results["overall_tone"])}'
                    "</div>",
                    unsafe_allow_html=True,
                )

                st.caption(results.get("payment_note", "Invoices are never automatically approved for payment."))

                if results.get("discrepancies"):
                    for msg in results["discrepancies"]:
                        st.error(f"**Discrepancy:** {msg}")

                if results.get("warnings"):
                    for msg in results["warnings"]:
                        st.warning(f"**Review Needed:** {msg}")

                for check in results["checks"]:
                    tone = {"PASS": "green", "WARN": "amber", "FAIL": "red"}[check["status"]]
                    st.markdown(
                        f"""
                        <div class="cc-check-item">
                            <div>
                                <span class="cc-check-label">{html.escape(check["name"])}</span>
                                <span class="cc-check-detail">{html.escape(check["detail"])}</span>
                            </div>
                            {status_pill(check["status"], tone)}
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )

            # Duplicate Detection Card (SQLite)
            with st.container(border=True):
                st.markdown(
                    '<div class="cc-section-head">'
                    '<span class="cc-section-title">Duplicate Invoice Check (SQLite)</span>'
                    f'{status_pill(dup_result["label"], dup_result["tone"])}'
                    "</div>",
                    unsafe_allow_html=True,
                )
                if dup_result["status"] == duplicate_checker.STATUS_CONFIRMED_DUPLICATE:
                    st.error(dup_result["summary"])
                elif dup_result["status"] == duplicate_checker.STATUS_POSSIBLE_DUPLICATE:
                    st.warning(dup_result["summary"])
                else:
                    st.success(dup_result["summary"])

                for match in dup_result["matches"]:
                    rec = match["record"]
                    m_label = (
                        "Confirmed Duplicate"
                        if match["match_type"] == duplicate_checker.STATUS_CONFIRMED_DUPLICATE
                        else "Possible Duplicate"
                    )
                    m_tone = "red" if match["match_type"] == duplicate_checker.STATUS_CONFIRMED_DUPLICATE else "amber"
                    rec_amt = fmt_money(float(rec["amount"])) if rec.get("amount") is not None else "—"
                    st.markdown(
                        f"""
                        <div class="cc-field" style="margin-bottom:0.55rem; border-left:3px solid {'#DC2626' if m_tone == 'red' else '#D97706'};">
                            <div style="display:flex; justify-content:space-between; align-items:center; gap:0.5rem; flex-wrap:wrap;">
                                <strong>Existing Record: {html.escape(str(rec.get('record_id', '')))}</strong>
                                {status_pill(f"{m_label} · {match['confidence']} Confidence", m_tone)}
                            </div>
                            <div style="font-size:0.82rem; color:#334155; margin-top:0.35rem;">
                                <strong>Vendor:</strong> {html.escape(str(rec.get('vendor_name') or '—'))} &nbsp;|&nbsp;
                                <strong>Invoice #:</strong> {html.escape(str(rec.get('invoice_number') or '—'))} &nbsp;|&nbsp;
                                <strong>Date:</strong> {html.escape(str(rec.get('invoice_date') or '—'))}
                            </div>
                            <div style="font-size:0.82rem; color:#334155; margin-top:0.15rem;">
                                <strong>Amount:</strong> {rec_amt} ({html.escape(str(rec.get('currency') or 'INR'))}) &nbsp;|&nbsp;
                                <strong>Processing:</strong> {html.escape(str(rec.get('processing_status') or '—'))} &nbsp;|&nbsp;
                                <strong>Clerk Review:</strong> {html.escape(str(rec.get('review_status') or '—'))}
                            </div>
                            <div style="font-size:0.78rem; color:#64748B; margin-top:0.2rem;">
                                <strong>Why flagged:</strong> {html.escape(match['reason'])}<br/>
                                <strong>Recorded at:</strong> {html.escape(str(rec.get('created_at') or '—'))}
                            </div>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )
        else:
            dup_result = None
            results = None

    # -----------------------------------------------------------------------
    # Full-Width Section: Human Review & Correction
    # -----------------------------------------------------------------------
    if st.session_state.extracted_invoice:
        render_human_review_section(results, dup_result)


def _persist_clerk_decision(
    invoice: dict[str, Any],
    processing_status: str,
    review_status: str,
    notes: str,
    reviewer_name: str,
    reviewer_id: str,
) -> dict[str, Any]:
    """Insert a new invoice record or update the active record with full audit trail."""
    record_id = st.session_state.current_record_id
    original_snapshot = st.session_state.original_extracted_snapshot or invoice

    if record_id:
        updated = database.update_review_status(
            record_id=record_id,
            review_status=review_status,
            reviewer_notes=notes,
            reviewer_name=reviewer_name,
            reviewer_id=reviewer_id,
            processing_status=processing_status,
            corrected_data=invoice,
        )
        if updated:
            return updated

    saved = database.save_invoice_record(
        invoice_data=invoice,
        processing_status=processing_status,
        review_status=review_status,
        reviewer_notes=notes,
        reviewer_name=reviewer_name,
        reviewer_id=reviewer_id,
        original_data=original_snapshot,
        file_name=st.session_state.current_file_name,
    )
    st.session_state.current_record_id = saved["record_id"]
    return saved


def render_human_review_section(
    validation_result: dict[str, Any] | None = None,
    dup_result: dict[str, Any] | None = None,
) -> None:
    """Full clerk review & correction workflow with audit trail (no payment approval)."""
    invoice = st.session_state.extracted_invoice
    original = st.session_state.original_extracted_snapshot or invoice
    ver = st.session_state.editor_version
    v_res = validation_result or validator.validate_invoice(invoice, tolerance=MATH_TOLERANCE)
    processing_status = v_res["overall"]
    dup_blocked = bool(dup_result and dup_result.get("requires_clerk_block"))
    has_discrepancies = bool(v_res.get("discrepancies"))
    has_warnings = bool(v_res.get("warnings"))

    st.markdown("<div style='height:0.5rem;'></div>", unsafe_allow_html=True)
    with st.container(border=True):
        decision = st.session_state.review_decision
        if decision:
            d_status = decision["status"]
            pill_tone = "green" if d_status == "Reviewed" else ("red" if "Rejected" in d_status else "amber")
            pill_label = f"Decision: {d_status}"
        else:
            pill_tone = "slate"
            pill_label = "Pending Clerk Review"

        st.markdown(
            '<div class="cc-section-head">'
            '<span class="cc-section-title">5. Clerk Review & Correction</span>'
            f'{status_pill(pill_label, pill_tone)}'
            "</div>",
            unsafe_allow_html=True,
        )

        st.caption(
            "Verify against the uploaded document on the left. This workflow records clerk review "
            "decisions only and **does not authorize or approve payment**."
        )

        if decision:
            rec_note = f" · Record ID: `{decision['record_id']}`" if decision.get("record_id") else ""
            reviewer_str = f"{decision.get('reviewer_name', '')} ({decision.get('reviewer_id', '')})"
            st.success(
                f"**{decision['status']}** by {reviewer_str} at {decision['timestamp']}{rec_note} — "
                f"{decision['notes'] or 'No notes provided.'}"
            )

        # Persistent alerts during review so duplicates & discrepancies stay visible
        if dup_result and dup_result.get("status") == duplicate_checker.STATUS_CONFIRMED_DUPLICATE:
            st.error(f"**Duplicate Warning (Active During Review):** {dup_result['summary']}")
        elif dup_result and dup_result.get("status") == duplicate_checker.STATUS_POSSIBLE_DUPLICATE:
            st.warning(f"**Possible Duplicate Warning (Active During Review):** {dup_result['summary']}")

        if has_discrepancies:
            st.error(
                "**Unresolved Discrepancies:** "
                + " | ".join(v_res["discrepancies"])
            )
        elif has_warnings:
            st.warning(
                "**Unresolved Review Warnings:** "
                + " | ".join(v_res["warnings"])
            )

        # Vendor & invoice metadata edits
        st.markdown("**Vendor & Invoice Details**")
        c1, c2, c3, c4 = st.columns(4)
        with c1:
            vendor_edit = st.text_input(
                "Vendor Name",
                value=invoice.get("vendor_name", ""),
                key=f"edit_vendor_{ver}",
            )
        with c2:
            inv_num_edit = st.text_input(
                "Invoice Number",
                value=invoice.get("invoice_number", ""),
                key=f"edit_inv_num_{ver}",
            )
        with c3:
            inv_date_edit = st.date_input(
                "Invoice Date",
                value=invoice.get("invoice_date") or date.today(),
                key=f"edit_inv_date_{ver}",
            )
        with c4:
            due_date_edit = st.date_input(
                "Due Date",
                value=invoice.get("due_date") or date.today(),
                key=f"edit_due_date_{ver}",
            )

        addr_col, curr_col = st.columns([2.5, 0.8])
        with addr_col:
            address_edit = st.text_input(
                "Vendor Address",
                value=invoice.get("vendor_address", ""),
                key=f"edit_addr_{ver}",
            )
        with curr_col:
            currency_edit = st.text_input(
                "Currency",
                value=invoice.get("currency") or DEFAULT_CURRENCY,
                key=f"edit_currency_{ver}",
            )

        d1, d2, d3 = st.columns([1.4, 1.0, 0.8])
        current_dept = invoice.get("department", DEPARTMENTS[0])
        dept_index = DEPARTMENTS.index(current_dept) if current_dept in DEPARTMENTS else 0
        with d1:
            dept_edit = st.selectbox(
                "Department / Cost Center",
                options=DEPARTMENTS,
                index=dept_index,
                key=f"edit_dept_{ver}",
            )
        with d2:
            po_edit = st.text_input(
                "Purchase Order #",
                value=invoice.get("po_number", ""),
                key=f"edit_po_{ver}",
            )
        with d3:
            tax_rate_edit = st.number_input(
                "Tax Rate (%)",
                min_value=0.0,
                max_value=50.0,
                value=float(invoice.get("tax_rate") or 0.0),
                step=0.5,
                key=f"edit_tax_rate_{ver}",
            )

        # Editable line items
        st.markdown("**Edit Line Items** *(add, modify, or remove rows)*")
        edited_df = st.data_editor(
            pd.DataFrame(invoice.get("line_items", [])),
            num_rows="dynamic",
            hide_index=True,
            width="stretch",
            key=f"edit_line_items_{ver}",
            column_config={
                "Description": st.column_config.TextColumn("Description", width="large", required=True),
                "Quantity": st.column_config.NumberColumn("Quantity", min_value=0.0, format="%.2f"),
                "Unit Price": st.column_config.NumberColumn("Unit Price (₹)", min_value=0.0, format="₹%.2f"),
                "Amount": st.column_config.NumberColumn("Amount (₹)", min_value=0.0, format="₹%.2f"),
            },
        )

        # Auto-recalculate vs manual totals override
        recalc_auto = st.checkbox(
            "Automatically recalculate line amounts, subtotal, tax, and grand total when applying corrections",
            value=True,
            key=f"recalc_auto_{ver}",
        )

        t1, t2, t3 = st.columns(3)
        with t1:
            subtotal_edit = st.number_input(
                "Subtotal (₹)",
                min_value=0.0,
                value=float(invoice.get("reported_subtotal") or 0.0),
                step=1.0,
                disabled=recalc_auto,
                key=f"edit_sub_{ver}",
            )
        with t2:
            tax_edit = st.number_input(
                "Tax / GST (₹)",
                min_value=0.0,
                value=float(invoice.get("reported_tax") or 0.0),
                step=1.0,
                disabled=recalc_auto,
                key=f"edit_tax_{ver}",
            )
        with t3:
            total_edit = st.number_input(
                "Grand Total (₹)",
                min_value=0.0,
                value=float(invoice.get("reported_total") or 0.0),
                step=1.0,
                disabled=recalc_auto,
                key=f"edit_total_{ver}",
            )

        if st.button(
            "Apply Corrections & Re-verify",
            type="primary",
            width="stretch",
            icon=":material/check:",
        ):
            new_rows: list[dict[str, Any]] = []
            for _, row in edited_df.iterrows():
                desc = str(row.get("Description") or "").strip()
                qty = float(row.get("Quantity") or 0.0)
                price = float(row.get("Unit Price") or 0.0)
                raw_amt = float(row.get("Amount") or 0.0)
                amt = round(qty * price, 2) if recalc_auto else round(raw_amt, 2)
                if desc or qty or price or amt:
                    new_rows.append(
                        {
                            "Description": desc or "Untitled Item",
                            "Quantity": qty,
                            "Unit Price": price,
                            "Amount": amt,
                        }
                    )

            invoice["vendor_name"] = vendor_edit.strip()
            invoice["vendor_address"] = address_edit.strip()
            invoice["invoice_number"] = inv_num_edit.strip()
            invoice["invoice_date"] = inv_date_edit
            invoice["due_date"] = due_date_edit
            invoice["department"] = dept_edit
            invoice["po_number"] = po_edit.strip()
            invoice["currency"] = (currency_edit.strip().upper() or DEFAULT_CURRENCY)
            invoice["tax_rate"] = float(tax_rate_edit)
            invoice["line_items"] = new_rows

            if recalc_auto:
                new_subtotal = round(sum(r["Amount"] for r in new_rows), 2)
                new_tax = round(new_subtotal * (float(tax_rate_edit) / 100.0), 2)
                invoice["reported_subtotal"] = new_subtotal
                invoice["reported_tax"] = new_tax
                invoice["reported_total"] = round(new_subtotal + new_tax, 2)
            else:
                invoice["reported_subtotal"] = round(float(subtotal_edit), 2)
                invoice["reported_tax"] = round(float(tax_edit), 2)
                invoice["reported_total"] = round(float(total_edit), 2)

            if "rev_name_input" in st.session_state:
                st.session_state.reviewer_name = st.session_state["rev_name_input"]
            if "rev_id_input" in st.session_state:
                st.session_state.reviewer_id = st.session_state["rev_id_input"]
            if "rev_notes_input" in st.session_state:
                st.session_state.reviewer_notes = st.session_state["rev_notes_input"]
            st.session_state.editor_version += 1
            st.toast("Corrections applied and verification updated.", icon=":material/verified:")
            st.rerun()

        # Audit Comparison: Original Extracted vs Corrected Values
        changes = database.compute_changes_diff(original, invoice)
        with st.expander(
            f"Original Extracted vs. Corrected Values ({len(changes)} change{'s' if len(changes) != 1 else ''})",
            expanded=bool(changes),
        ):
            if changes:
                diff_rows = [
                    {
                        "Field": c["field"],
                        "Original Extracted": str(c["original"]) if c["original"] is not None else "null",
                        "Corrected Value": str(c["corrected"]) if c["corrected"] is not None else "null",
                    }
                    for c in changes
                ]
                st.dataframe(pd.DataFrame(diff_rows), hide_index=True, width="stretch")
            else:
                st.caption("No edits have been made yet; current values match the original extraction.")

        # Reviewer Identity (stored in session state across correction reruns)
        st.divider()
        st.markdown("**Reviewer Details & Final Decision**")
        r1, r2 = st.columns(2)
        with r1:
            reviewer_name = st.text_input(
                "Reviewer Name *",
                value=st.session_state.reviewer_name,
                placeholder="e.g., Priya Sharma",
                key="rev_name_input",
            )
            st.session_state.reviewer_name = reviewer_name
        with r2:
            reviewer_id = st.text_input(
                "Reviewer ID / Designation *",
                value=st.session_state.reviewer_id,
                placeholder="e.g., ACCT-CLK-104 (Accounts Clerk)",
                key="rev_id_input",
            )
            st.session_state.reviewer_id = reviewer_id

        notes_edit = st.text_area(
            "Review Notes / Justification",
            value=st.session_state.reviewer_notes,
            placeholder="Document corrections made, reasons for rejection/investigation, or duplicate review findings...",
            height=80,
            key="rev_notes_input",
        )
        st.session_state.reviewer_notes = notes_edit

        confirm_corrections = st.checkbox(
            "I confirm that the invoice information shown above matches the original uploaded document (including any corrections).",
            value=False,
            key=f"confirm_corr_{ver}",
        )

        dup_override = False
        if dup_blocked and dup_result:
            dup_override = st.checkbox(
                "I have reviewed the matching SQLite duplicate record(s) and confirm this is NOT a duplicate.",
                value=False,
                key=f"dup_override_{ver}",
            )

        reviewer_ok = bool(reviewer_name.strip() and reviewer_id.strip())
        if not reviewer_ok:
            st.caption("Enter **Reviewer Name** and **Reviewer ID / Designation** to save a review decision.")

        mark_reviewed_disabled = (
            not reviewer_ok
            or not confirm_corrections
            or (dup_blocked and not (dup_override and bool(notes_edit.strip())))
        )

        b1, b2, b3, b4 = st.columns([1.25, 1.35, 1.05, 0.75])
        with b1:
            if st.button(
                "Mark as Reviewed",
                width="stretch",
                icon=":material/task_alt:",
                disabled=mark_reviewed_disabled,
                help=(
                    "Requires reviewer name, ID, confirmation checkbox, and (if duplicate) override + justification note. Does NOT approve payment."
                    if mark_reviewed_disabled
                    else "Save clerk review decision as 'Reviewed'. Does NOT approve payment."
                ),
            ):
                saved = _persist_clerk_decision(
                    invoice=invoice,
                    processing_status=processing_status,
                    review_status="Reviewed",
                    notes=notes_edit.strip(),
                    reviewer_name=reviewer_name.strip(),
                    reviewer_id=reviewer_id.strip(),
                )
                st.session_state.reviewer_name = reviewer_name.strip()
                st.session_state.reviewer_id = reviewer_id.strip()
                st.session_state.reviewer_notes = notes_edit.strip()
                st.session_state.review_decision = {
                    "status": "Reviewed",
                    "record_id": saved["record_id"],
                    "reviewer_name": reviewer_name.strip(),
                    "reviewer_id": reviewer_id.strip(),
                    "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M"),
                    "notes": notes_edit.strip(),
                }
                st.toast(f"Saved as Reviewed ({saved['record_id']}). No payment approved.", icon=":material/task_alt:")
                st.rerun()

        with b2:
            if st.button(
                "Further Investigation",
                width="stretch",
                icon=":material/manage_search:",
                disabled=not reviewer_ok,
                help="Save as 'Requires Further Investigation' in SQLite.",
            ):
                inv_note = notes_edit.strip() or "Escalated by clerk for further investigation."
                saved = _persist_clerk_decision(
                    invoice=invoice,
                    processing_status=processing_status,
                    review_status="Requires Further Investigation",
                    notes=inv_note,
                    reviewer_name=reviewer_name.strip(),
                    reviewer_id=reviewer_id.strip(),
                )
                st.session_state.reviewer_name = reviewer_name.strip()
                st.session_state.reviewer_id = reviewer_id.strip()
                st.session_state.reviewer_notes = inv_note
                st.session_state.review_decision = {
                    "status": "Requires Further Investigation",
                    "record_id": saved["record_id"],
                    "reviewer_name": reviewer_name.strip(),
                    "reviewer_id": reviewer_id.strip(),
                    "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M"),
                    "notes": inv_note,
                }
                st.toast(f"Saved for investigation ({saved['record_id']}).", icon=":material/manage_search:")
                st.rerun()

        with b3:
            if st.button(
                "Reject Invoice",
                width="stretch",
                icon=":material/block:",
                disabled=not reviewer_ok,
                help="Save as 'Rejected' in SQLite (records reason and audit trail).",
            ):
                rej_note = notes_edit.strip() or (dup_result["summary"] if dup_result and dup_blocked else "Rejected by clerk during review.")
                saved = _persist_clerk_decision(
                    invoice=invoice,
                    processing_status=processing_status,
                    review_status="Rejected",
                    notes=rej_note,
                    reviewer_name=reviewer_name.strip(),
                    reviewer_id=reviewer_id.strip(),
                )
                st.session_state.reviewer_name = reviewer_name.strip()
                st.session_state.reviewer_id = reviewer_id.strip()
                st.session_state.reviewer_notes = rej_note
                st.session_state.review_decision = {
                    "status": "Rejected",
                    "record_id": saved["record_id"],
                    "reviewer_name": reviewer_name.strip(),
                    "reviewer_id": reviewer_id.strip(),
                    "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M"),
                    "notes": rej_note,
                }
                st.toast(f"Rejected and logged ({saved['record_id']}).", icon=":material/block:")
                st.rerun()

        with b4:
            if st.button(
                "Reset",
                width="stretch",
                icon=":material/restart_alt:",
            ):
                load_sample_into_state(
                    st.session_state.selected_sample_key,
                    f"Sample invoice: {SAMPLE_INVOICES[st.session_state.selected_sample_key]['invoice_number']}",
                )
                st.rerun()


def render_queue_page() -> None:
    """Display live invoice records and full audit trail from SQLite."""
    render_kpi_strip()
    st.markdown("<div style='height:0.9rem;'></div>", unsafe_allow_html=True)

    with st.container(border=True):
        st.markdown(
            '<div class="cc-section-head">'
            '<span class="cc-section-title">Accounts Payable Invoice Queue (SQLite)</span>'
            f'{status_pill("Live Database", "green")}'
            "</div>",
            unsafe_allow_html=True,
        )

        status_options = [
            "Pending Clerk Review",
            "Reviewed",
            "Requires Further Investigation",
            "Rejected",
            "Approved",
            "Flagged for Review",
            "Rejected - Duplicate",
        ]
        status_filter = st.multiselect(
            "Filter by clerk review status",
            options=status_options,
            default=status_options,
        )

        records = database.get_all_invoices(review_statuses=status_filter if status_filter else None)
        if not records:
            st.info(
                "No invoice records saved in SQLite yet. Review an invoice on the "
                "**Invoice Verification** page and record a clerk decision (**Mark as Reviewed**, "
                "**Further Investigation**, or **Reject Invoice**) to store it here."
            )
            return

        display_rows = [
            {
                "Record ID": r["record_id"],
                "Vendor Name": r["vendor_name"] or "—",
                "Invoice #": r["invoice_number"] or "—",
                "Invoice Date": r["invoice_date"] or "—",
                "Amount": r["amount"],
                "Currency": r["currency"],
                "Processing Status": r["processing_status"],
                "Clerk Review": r["review_status"],
                "Reviewer": f"{r.get('reviewer_name') or '—'} ({r.get('reviewer_id') or '—'})",
                "Reviewed At": r.get("reviewed_at") or r["created_at"],
            }
            for r in records
        ]
        st.dataframe(
            pd.DataFrame(display_rows),
            hide_index=True,
            width="stretch",
            column_config={
                "Amount": st.column_config.NumberColumn("Amount (₹)", format="₹%.2f"),
            },
        )

        # Audit Trail Inspector
        st.markdown("<div style='height:0.6rem;'></div>", unsafe_allow_html=True)
        selected_id = st.selectbox(
            "Inspect Original vs. Corrected Audit Trail",
            options=[r["record_id"] for r in records],
        )
        detail = database.get_invoice_by_record_id(selected_id)
        if detail:
            st.caption(
                f"**Reviewer:** {detail.get('reviewer_name') or '—'} ({detail.get('reviewer_id') or '—'}) "
                f"| **Decision:** {detail['review_status']} | **Notes:** {detail.get('reviewer_notes') or '—'}"
            )
            changes = detail.get("change_log") or []
            if changes:
                st.markdown("**Field Changes Made During Review**")
                st.dataframe(pd.DataFrame(changes), hide_index=True, width="stretch")
            else:
                st.caption("No field edits recorded (original extracted values preserved unchanged).")
            c_orig, c_corr = st.columns(2)
            with c_orig:
                with st.expander("Original Extracted Snapshot (JSON)", expanded=False):
                    st.json(detail.get("original_data") or {})
            with c_corr:
                with st.expander("Final / Corrected Snapshot (JSON)", expanded=False):
                    st.json(detail.get("corrected_data") or {})

        st.caption(f"Showing {len(records)} live record(s) from `{database._resolve_db_path().name}`.")


def render_system_status_page() -> None:
    """Show integration readiness checklist for upcoming project steps."""
    with st.container(border=True):
        st.markdown(
            '<div class="cc-section-head">'
            '<span class="cc-section-title">Module Integration Roadmap</span>'
            f'{status_pill("Frontend Ready", "green")}'
            "</div>",
            unsafe_allow_html=True,
        )

        gemini_status = "Key configured in .env (masked)" if config.is_gemini_configured() else "GEMINI_API_KEY not set"
        gemini_tone = "green" if config.is_gemini_configured() else "amber"
        roadmap = [
            ("app.py — Streamlit Dashboard", "Active (document OCR + Gemini AI + sample mode)", "READY", "green"),
            ("config.py — Environment & Settings", "INR defaults, OCR settings, Gemini config", "READY", "green"),
            ("extractor.py — PDF Text & Tesseract OCR", "PyMuPDF + Tesseract 5.5.3 active", "READY", "green"),
            ("ai_extractor.py — Gemini AI Extraction", f"google-genai SDK · {gemini_status}", "READY", gemini_tone),
            ("validator.py — Automated Math & Rules", "10 checks active (never auto-approves payment)", "READY", "green"),
            ("duplicate_checker.py — Duplicate Detection", "Exact + possible match checks (never amount alone)", "READY", "green"),
            ("database.py — SQLite Persistence", "Live invoices & line_items tables active", "READY", "green"),
        ]

        for name, detail, status, tone in roadmap:
            st.markdown(
                f"""
                <div class="cc-check-item">
                    <div>
                        <span class="cc-check-label">{html.escape(name)}</span>
                        <span class="cc-check-detail">{html.escape(detail)}</span>
                    </div>
                    {status_pill(status, tone)}
                </div>
                """,
                unsafe_allow_html=True,
            )


# ---------------------------------------------------------------------------
# Entry Point
# ---------------------------------------------------------------------------

def main() -> None:
    """Configure and render the City Council AI Invoice Verification System."""
    st.set_page_config(
        page_title="City Council · AI Invoice Verification System",
        page_icon=":material/account_balance:",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    inject_custom_styles()
    database.init_db()
    init_session_state()

    with st.sidebar:
        st.markdown(
            """
            <div class="cc-sidebar-brand">
                <div class="cc-sidebar-title">City Council</div>
                <div class="cc-sidebar-sub">Accounts Department</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        active_page = st.radio(
            "Navigation",
            options=[
                "Invoice Verification",
                "Verification Queue",
                "System Status",
            ],
            label_visibility="collapsed",
        )

        st.divider()
        st.markdown("**System Mode**")
        if config.is_gemini_configured():
            st.markdown(status_pill("OCR + Gemini AI Ready", "green"), unsafe_allow_html=True)
        else:
            st.markdown(status_pill("OCR Ready · Key Missing", "amber"), unsafe_allow_html=True)
        st.caption(
            "Fiscal Year: 2026-27  \n"
            f"Currency: {DEFAULT_CURRENCY} ({CURRENCY_SYMBOL})  \n"
            f"Tolerance: ±{CURRENCY_SYMBOL}0.01  \n"
            "Supported: PDF, JPG, PNG"
        )

    render_header(active_page)

    if active_page == "Invoice Verification":
        render_verification_workspace()
    elif active_page == "Verification Queue":
        render_queue_page()
    else:
        render_system_status_page()


if __name__ == "__main__":
    main()
