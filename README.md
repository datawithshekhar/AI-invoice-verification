# AI Invoice Verification System

**City Council Accounts Payable Verification Dashboard — Prototype**

A modular Python and Streamlit application that helps municipal accounts clerks extract, verify, check for duplicates, and review vendor invoices submitted as digital PDFs, scanned PDFs, or images (**JPG / PNG**). All monetary displays, reconciliations, and defaults use **Indian Rupees (`INR` / `₹`)** with Indian digit grouping.

> **Important Governance Principle:** This application is a **human-in-the-loop verification assistant**. It **never automatically approves any invoice for payment** (`auto_approved` is always `False`). Every record requires an explicit clerk decision (`Reviewed`, `Requires Further Investigation`, or `Rejected`) recorded with reviewer identity and an audit trail.

---

## 1. Project Overview

Municipal accounts departments process vendor invoices arriving in mixed formats—clean digital PDFs, scanned paper copies, and occasional low-resolution images. This project provides a single, transparent workspace where clerks can:

- Upload and preview an invoice side by side with extracted data.
- Read embedded text directly from digital PDFs and automatically fall back to **Tesseract OCR** for scanned pages and images.
- Parse raw text into strictly validated structured fields using the **Google Gemini API** (`google-genai` SDK).
- Run **10 automated completeness and mathematical verification checks** with plain-English warning reasons.
- Detect **confirmed** and **possible duplicate** submissions against previously saved **SQLite** records.
- Edit errors, view an **Original Extracted vs. Corrected Values** diff table, and log the final clerk review decision.

**Project Status:** Working prototype verified locally with **32/32 automated unit tests passing** and a **6-case automated pipeline test run** logged verbatim in [`documentation/verification_log.md`](documentation/verification_log.md). Manual browser UI verification of the 6 test cases is marked **`Pending`**. This repository is **not yet hardened for production deployment** (see [Known Limitations](#15-known-limitations) and [Security Considerations](#16-security-considerations)).

---

## 2. Problem Statement

Manual invoice checking in a city council accounts department is slow and error-prone:

- Clerks re-type vendor names, invoice numbers, dates, line items, and totals from inconsistent layouts.
- Arithmetic errors, missing GST/tax breakdowns, or invalid dates can slip through during high-volume periods.
- Vendors sometimes re-submit the same invoice with slightly different formatting (e.g., `"Pvt. Ltd."` vs. `"LIMITED"`, or `"INV-2026-0412"` vs. `"inv 2026 / 0412"`), risking duplicate payments.
- When corrections are made on paper or in spreadsheets, there is often no clear audit trail showing **what was originally received** versus **what was changed and by whom**.

This system reduces repetitive data entry while keeping **every financial decision strictly under human control**.

---

## 3. Main Features

| Feature | For Accounts Clerks / Council | Technical Implementation |
| :--- | :--- | :--- |
| **Clean Municipal Dashboard** | White/blue City Council interface with KPI strip, preview, status pills, and verification queue. | `app.py` (Streamlit `1.55.0`, live SQLite KPIs, INR Indian grouping) |
| **Multi-Format Upload & Preview** | Upload `PDF`, `JPG`, `JPEG`, or `PNG`; inspect rendered PDF pages directly in the app. | `extractor.py` (`pymupdf` page preview + Pillow image rendering) |
| **Hybrid Digital + OCR Reading** | Reads digital PDF text directly; automatically runs OCR on scanned or mixed PDF pages. | PyMuPDF + Tesseract OCR (`v5.5.3.20260724`, Pillow preprocessing) |
| **Structured AI Extraction** | Extracts vendor, address, invoice #, dates, PO #, line items, subtotal, tax, total, and currency. | `ai_extractor.py` (`google-genai` `3.12.0`, `gemini-3.5-flash-lite`, Pydantic schema) |
| **Anti-Hallucination Guardrails** | Uses `null` for missing/unreadable fields; flags OCR artifacts instead of guessing values. | `temperature=0.0`, strict system prompt, `extraction_warnings` |
| **10-Point Verification Engine** | Explains every missing field, invalid date, math mismatch, or uncertainty flag clearly. | `validator.py` (`±₹0.01` tolerance, documented rounding/adjustments) |
| **Duplicate Invoice Detection** | Separates **Confirmed Duplicates** from **Possible Duplicates**; blocks silent acceptance. | `duplicate_checker.py` + `database.py` (never relies on amount alone) |
| **Human Review & Audit Trail** | Edit header/line items/totals, view original-vs-corrected diffs, log Reviewer Name & ID. | Immutable `original_data_json`, `corrected_data_json`, `change_log_json` |
| **Raw Evidence Preservation** | Always keeps original raw extracted text (`.txt` download) and validated JSON viewable. | Expandable verification panels in `app.py` |

---

## 4. Application Architecture

The codebase separates UI, document reading, AI parsing, business rules, duplicate checking, and storage into focused modules:

```mermaid
flowchart LR
    U["Uploaded Invoice (PDF / JPG / PNG)"] --> E["extractor.py (PyMuPDF + Tesseract OCR)"]
    E --> R["Raw Text + Page Metadata"]
    R --> A["ai_extractor.py (Google Gemini + Pydantic)"]
    A --> V["validator.py (10 Verification Checks)"]
    A --> D["duplicate_checker.py (SQLite Comparison)"]
    V --> UI["app.py (Streamlit Clerk Dashboard)"]
    D --> UI
    R --> UI
    UI --> C["Clerk Review & Corrections"]
    C --> DB["database.py (SQLite Audit Trail)"]
    DB --> D
```

---

## 5. Technology Stack

| Layer | Technology (Verified Versions) | Purpose |
| :--- | :--- | :--- |
| **Language** | Python `3.14.0` | Application runtime |
| **Web UI** | Streamlit `1.55.0` | Accounts department dashboard and interactive review |
| **Data & Tables** | pandas `2.3.3` | Line-item tables, editable grids, and queue views |
| **PDF Processing** | PyMuPDF (`pymupdf` `2.3`) | Digital PDF text extraction and page-to-image rendering (no Poppler needed) |
| **OCR Engine** | Tesseract OCR `v5.5.3.20260724` + `pytesseract` `0.3.13` + Pillow `12.1.1` | Optical character recognition for scanned PDFs and JPG/PNG invoices |
| **AI Extraction** | `google-genai` `3.12.0` (`gemini-3.5-flash-lite`) | Structured JSON extraction from raw invoice text |
| **Schema Validation** | Pydantic `2.13.4` | Strict type and structure validation of AI JSON output |
| **Database** | SQLite (Python stdlib `sqlite3`) | Local record storage, duplicate matching, and audit trail |
| **Configuration** | `python-dotenv` `1.2.2` | Environment variable loading from `.env` |
| **Testing** | Python `unittest` + Streamlit `AppTest` | Unit tests and UI integration smoke tests |

---

## 6. Project Folder Structure

```text
AI-invoicebased-verification/
├── app.py                              # Main Streamlit dashboard & clerk review workflow
├── config.py                           # Central settings, INR defaults, Tesseract & Gemini config
├── extractor.py                        # Digital PDF extraction (PyMuPDF) & Tesseract OCR
├── ai_extractor.py                     # Google Gemini integration & Pydantic schema validation
├── validator.py                        # 10-check verification engine (never auto-approves payment)
├── duplicate_checker.py                # Normalized & corroborated duplicate detection
├── database.py                         # SQLite CRUD, schema migrations, and audit trail
├── requirements.txt                    # Python package dependencies
├── .env.example                        # Safe template for environment variables
├── .gitignore                          # Excludes .env, .venv, *.db, uploads/, caches
├── README.md                           # Project documentation (this file)
├── documentation/
│   ├── verification_log.md             # 6-case test matrix, verbatim outputs, manual checklists
│   └── questions_assumptions.md        # City Council discovery questions, assumptions & risks
├── sample_invoices/
│   ├── sample_digital_invoice_inr.pdf  # TC-01: Clean digital PDF (INR)
│   ├── sample_scanned_invoice_inr.pdf  # TC-02: Image-only scanned PDF (INR)
│   ├── sample_mixed_invoice_inr.pdf    # Mixed 2-page PDF (Page 1 digital, Page 2 scanned)
│   ├── sample_invoice_inr.png          # Sample PNG invoice
│   ├── sample_invoice_inr.jpg          # Sample JPG invoice
│   ├── tc03_blurry_invoice_inr.jpg     # TC-03: Blurry, tilted low-quality JPEG scan
│   ├── tc04_incomplete_invoice_inr.pdf # TC-04: Invoice missing key fields
│   ├── tc05_multiline_invoice_inr.pdf  # TC-05: 8-line municipal GST invoice
│   └── tc06_duplicate_invoice_inr.pdf  # TC-06: Duplicate of TC-01 with format variations
├── tests/
│   ├── test_validator.py               # 13 unit tests for validation rules & statuses
│   ├── test_duplicate_checker.py       # 11 unit tests for SQLite, audit trail & duplicate logic
│   └── test_invoice_edge_cases.py      # 8 unit tests for math, missing fields & edge cases
└── uploads/                            # Reserved for uploaded files (contents ignored by Git)
```

*(Note: `.env` and `invoices.db` are created locally at runtime and excluded from version control via `.gitignore`.)*

---

## 7. Installation Instructions

### Prerequisites
- **Python 3.10+** (verified on **Python 3.14.0**)
- **pip** and **Git**
- **Tesseract OCR** installed on your system:
  - **Windows (via `winget`):**
    ```powershell
    winget install --source winget --id tesseract-ocr.tesseract --exact
    ```
    Default path: `C:\Program Files\Tesseract-OCR\tesseract.exe`
  - **macOS:** `brew install tesseract`
  - **Ubuntu / Debian:** `sudo apt install tesseract-ocr`
- A **Google Gemini API key** from Google AI Studio.

### Setup Steps (Windows PowerShell)

```powershell
# 1. Clone the repository and enter the project folder
git clone <your-repo-url>
cd AI-invoicebased-verification

# 2. Create and activate a virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 3. Install Python dependencies
pip install -r requirements.txt
```

*(Note: On Windows, if `python3` triggers the Microsoft Store alias, use `python` or `py`.)*

---

## 8. Environment Variable Configuration

Copy `.env.example` to `.env` and fill in your values:

```powershell
Copy-Item .env.example .env
```

```env
# Google Gemini API Configuration
GEMINI_API_KEY=your_gemini_api_key_here
GEMINI_MODEL=gemini-3.5-flash-lite

# Tesseract OCR Path (leave blank if tesseract is already on PATH)
TESSERACT_CMD=C:\Program Files\Tesseract-OCR\tesseract.exe

# Database Configuration
DATABASE_PATH=invoices.db

# Validation & Currency Settings
DEFAULT_CURRENCY=INR
MATH_TOLERANCE=0.01
```

> **Note:** During setup, `gemini-2.5-flash` returned HTTP 404 for new accounts and recommended **`gemini-3.5-flash-lite`**, which is verified working with this repository. Never commit `.env` to Git.

---

## 9. How to Run the Application

From the project folder (with your virtual environment activated):

```powershell
streamlit run app.py
```

Open **`http://localhost:8501`** in your browser.

### Quick Walkthrough
1. **No file uploaded:** Select one of the built-in sample datasets and click **Extract Invoice** to explore the dashboard offline.
2. **Real file uploaded:** Upload any PDF, JPG, or PNG (try files in `sample_invoices/`) and click **Extract Invoice** to run the full **OCR/PDF → Gemini AI → Validation → Duplicate Check** pipeline.
3. **Review & Record Decision:** Inspect the original preview, raw text, warnings, and duplicate check; apply any edits; enter **Reviewer Name** and **Reviewer ID**; confirm details match the source document; then choose **Mark as Reviewed**, **Further Investigation**, or **Reject Invoice**.
4. **Audit Trail:** Open **Verification Queue** in the sidebar to filter saved SQLite records and compare **Original Extracted** vs. **Final / Corrected** snapshots.

---

## 10. How Invoice Extraction Works

Extraction runs in two transparent stages:

1. **Document Reading (`extractor.py`)**
   - Rejects empty (`0 byte`), corrupt, password-protected, missing, or unsupported files with clear error messages.
   - For **digital PDFs**, extracts embedded text per page using **PyMuPDF**.
   - If a PDF page has fewer than `30` non-whitespace characters (`MIN_TEXT_CHARS_PER_PAGE`), it renders that page at `250 DPI` and runs **Tesseract OCR**. Mixed PDFs handle digital and scanned pages separately.
   - For **JPG / PNG** images, applies Pillow preprocessing (EXIF orientation fix, grayscale conversion, autocontrast) before running Tesseract OCR.
   - Returns a structured dictionary containing `extraction_method`, `page_count`, `full_text`, per-page details, `warnings`, and `error`.
2. **Structured AI Parsing (`ai_extractor.py`)**
   - Sends the raw text to Google Gemini (`response_mime_type="application/json"`, `temperature=0.0`) with a strict **Pydantic** schema (`InvoiceDataSchema`).
   - Normalizes Indian rupee indicators (`₹`, `Rs.`, `Rs`, `Rupees`, `INR`) to `"INR"`.
   - Uses `null` for missing or unreadable values and records OCR artifacts in `extraction_warnings` instead of inventing numbers.
   - Validates the returned JSON with `json.loads()` and `InvoiceDataSchema.model_validate()`, and sanitizes all error messages so API keys are redacted.

The **original raw extracted text** and **validated JSON output** always remain viewable inside expandable panels so clerks can verify the AI's work directly.

---

## 11. How Validation Works

`validator.py` executes **10 deterministic checks** and records a clear reason for every warning or failure:

1. **Vendor Information** — checks `vendor_name` and `vendor_address`.
2. **Invoice Number** — verifies invoice number is present.
3. **Invoice Date Presence** — flags missing invoice date.
4. **Date Formats & Ordering** — enforces `YYYY-MM-DD` and verifies `due_date >= invoice_date`.
5. **Line-Item Completeness** — flags missing rows or missing descriptions, quantities, unit prices, or amounts.
6. **Line-Item Calculations** — checks `quantity × unit_price == amount` within `±₹0.01` (also warns on negative values).
7. **Subtotal Reconciliation** — compares sum of line items (accounting for documented `subtotal_adjustment` or `rounding`) against billed subtotal.
8. **Grand Total Reconciliation** — checks `subtotal + tax + other_charges + rounding - discount == grand_total`.
9. **Currency Presence** — warns when currency is absent (display defaults to `INR` / `₹`).
10. **Field Readability & Certainty** — surfaces AI/OCR warnings and flags uncertain tokens (`n/a`, `unknown`, `unreadable`, `[unclear]`, `???`).

**Assigned Statuses:**
- **`Checks passed: ready for clerk review`** — all 10 checks passed.
- **`Needs human review`** — missing, uncertain, or incomplete information.
- **`Potential discrepancy`** — mathematical or date/document inconsistencies (or confirmed duplicate in the live UI).

**`auto_approved` is always `False`.**

---

## 12. How Duplicate Detection Works

`duplicate_checker.py` compares each invoice against previously recorded rows in **SQLite** (`database.py`):

- **Normalization:**
  - Vendor names are lowercased with punctuation and trailing corporate suffixes stripped (e.g., `"CivicRoad Infrastructure Pvt. Ltd."` and `"CIVICROAD INFRASTRUCTURE LIMITED"` both normalize to `"civicroad infrastructure"`).
  - Invoice numbers keep lowercase alphanumeric characters only (e.g., `"INV-2026-0412"` and `"inv 2026 / 0412"` both normalize to `"inv20260412"`).
- **Match Classification:**
  - **`Confirmed Duplicate` (High confidence):** Both normalized vendor identity **and** normalized invoice number match an existing record.
  - **`Possible Duplicate` (Medium confidence):** Invoice numbers are missing/unclear or closely similar (OCR typo ratio `≥ 0.85`), **and** corroborating details match (vendor + date + amount, vendor + unclear invoice # + amount, or strong invoice # + date + amount with vendor OCR variance).
  - **`No Duplicate Found`:** No confirmed or possible match exists.
- **Anti-False-Positive Guardrails:**
  - **Amount alone never triggers a duplicate.**
  - Recurring invoices from the same vendor with distinct invoice numbers and different dates are **not** flagged as duplicates.
- **Preventing Silent Acceptance:** Both confirmed and possible duplicates display the **full matching existing record** and **disable `Mark as Reviewed`** until the clerk either rejects/escalates the invoice or explicitly ticks the duplicate override checkbox and enters a written justification.

---

## 13. Testing Instructions

### Automated Unit Tests (Verified: `32 / 32 Passed`)

```powershell
python -m unittest discover -s tests -v
```

| Test File | Tests | What It Covers |
| :--- | :---: | :--- |
| `tests/test_validator.py` | 13 | All 10 validation checks, rounding/adjustments, UI schema compatibility, `auto_approved=False`. |
| `tests/test_duplicate_checker.py` | 11 | SQLite CRUD, audit-trail snapshots & diffs, confirmed/possible duplicates, amount-alone & recurring-vendor guardrails. |
| `tests/test_invoice_edge_cases.py` | 8 | Floating-point precision (`0.10 + 0.20`), fractional quantities, 8-line GST math, empty payloads, cross-currency and `???` invoice # edge cases. |

Tests use isolated temporary SQLite databases and **never modify your live `invoices.db`**.

### Six-Case Document Test Suite
See **[`documentation/verification_log.md`](documentation/verification_log.md)** for full expected vs. actual results captured from executing the real pipeline on:

- **TC-01** — Clean digital PDF (`sample_digital_invoice_inr.pdf`) → `Checks passed: ready for clerk review` / `No Duplicate Found`
- **TC-02** — Scanned image-only PDF (`sample_scanned_invoice_inr.pdf`) → OCR fallback caught garbled Row 3 qty as `null` → `Needs human review` / `Confirmed Duplicate`
- **TC-03** — Blurry, tilted JPG (`tc03_blurry_invoice_inr.jpg`) → Real OCR distortion caught as `Potential discrepancy` / `Possible Duplicate`
- **TC-04** — Incomplete PDF (`tc04_incomplete_invoice_inr.pdf`) → 7 missing-field warnings, zero invented values → `Needs human review`
- **TC-05** — Multi-line-item PDF (`tc05_multiline_invoice_inr.pdf`) → All 8 items & `₹1,14,519.00` GST total exact → `Checks passed: ready for clerk review`
- **TC-06** — Duplicate PDF (`tc06_duplicate_invoice_inr.pdf`) → Corporate suffix & format variation matched → `Confirmed Duplicate`

*Manual browser verification sign-offs for all 6 cases are honestly marked **`Pending`** until reviewed directly in the Streamlit UI.*

---

## 14. Questions and Assumptions

Before deploying this system for live council operations, review **[`documentation/questions_assumptions.md`](documentation/questions_assumptions.md)**, which separates **confirmed facts** from **working assumptions** and documents open questions and risk ratings covering:

- Supported formats, scan DPI, languages (`eng` only currently), and currencies (`INR` default)
- Official Vendor Master / GSTIN identification and duplicate override authority
- Mandatory Indian GST fields (`GSTIN`, `HSN/SAC`, `CGST/SGST/IGST` split) and PO/GRN matching
- ERP/payment system integration, data retention, backups, and processing volumes
- Privacy/data residency (PII sent to external Gemini API), RBAC/SSO, and multi-level approvals

---

## 15. Known Limitations

- **Prototype storage:** Local single-file **SQLite** (`invoices.db`) is not designed for high-concurrency multi-clerk writes or automated backups.
- **No login or RBAC:** Reviewer Name and Reviewer ID are currently free-text inputs; any user with URL access can act on records or override duplicate blocks.
- **English OCR only:** Only Tesseract `eng` and `osd` packs are installed; regional Indian languages are not supported yet.
- **No GSTIN / HSN / CGST-SGST split fields:** Current schema extracts total `tax` only.
- **Blurry scan sensitivity:** Low-resolution scans (demonstrated in `TC-03`) can distort numbers and descriptions; Tesseract's `eng` model can also misread the `₹` glyph. Mandatory human visual review remains essential.
- **Single-file interactive uploads:** Batch/bulk uploads, email ingestion, PDF archival storage, and ERP export (CSV/XLSX/API) are not yet implemented.
- **No record locking after review:** Finalized `Reviewed` records preserve `original_data_json`, but are not yet cryptographically locked against subsequent edits.

---

## 16. Security Considerations

- **API Key Hygiene:** `GEMINI_API_KEY` is read strictly from environment variables / `.env` (listed in `.gitignore`), never printed in the UI, and stripped via `_sanitize_error()` if an upstream SDK exception echoes a credential.
- **Rotate Development Key:** Any API key used during prototyping/chat sessions should be revoked and rotated before staging or production use.
- **Cloud AI & Data Sensitivity:** Because raw invoice text is sent to the Google Gemini API, Legal/DPO and IT Security must approve data residency, PII handling, and zero-training terms (e.g., Vertex AI in an India region) before uploading real council vendor invoices.
- **Transport & Access:** Local Streamlit runs on plain HTTP (`localhost:8501`). Production hosting must enforce HTTPS/TLS, authentication/SSO, role-based access control, and segregation of duties.
- **XSS Safety in UI:** User- and AI-supplied text rendered inside HTML cards is escaped using Python's `html.escape()`.

---

## 17. Deployment Instructions

> **Note:** No production deployment has been performed yet. The checklist below outlines the recommended path from this local prototype to a council staging or production environment.

### Option A — Internal Staging / Demo Server
1. Provision a restricted internal server (Linux/Windows VM or container) with Python 3.11+ and `tesseract-ocr` installed.
2. Clone the repository and install dependencies into a virtual environment (`pip install -r requirements.txt`).
3. Configure secrets through the host environment or secrets manager (do **not** copy dev `.env` files).
4. Run Streamlit behind an **HTTPS reverse proxy** (e.g., Nginx / Caddy) with authentication enabled:
   ```bash
   streamlit run app.py --server.headless true --server.address 127.0.0.1 --server.port 8501
   ```
5. Restrict network access to authorized council staff only and upload **synthetic/test invoices only** until security approvals are complete.

### Option B — Production Readiness Checklist
Before processing live City Council invoices:
- [ ] Migrate storage from SQLite to managed **PostgreSQL** with encrypted daily backups.
- [ ] Archive original uploaded PDFs/images in immutable object storage linked by `record_id`.
- [ ] Add **SSO authentication, RBAC**, and supervisor-only duplicate override permissions.
- [ ] Complete IT Security / Legal review for **cloud AI data residency** (or move to Vertex AI / on-prem OCR + LLM).
- [ ] Rotate all API keys and load them via a secrets manager.
- [ ] Add statutory Indian GST fields (`GSTIN`, `HSN/SAC`, `CGST/SGST/IGST`) if confirmed required.
- [ ] Complete all 6 manual browser checks in [`documentation/verification_log.md`](documentation/verification_log.md) and obtain sign-offs in [`documentation/questions_assumptions.md`](documentation/questions_assumptions.md).
