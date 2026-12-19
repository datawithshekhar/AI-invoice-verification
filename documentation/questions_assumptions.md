# City Council Discovery Questions, Working Assumptions & Deployment Risks

**Project:** City Council Accounts Department — AI Invoice Verification System  
**Purpose:** Clarify business rules, legal/compliance obligations, IT integration needs, and operational risks with the City Council **before** moving this prototype into production.  
**Document Date:** `2026-12-19`

> **Fact vs. Assumption Key:**
> - **Confirmed Fact** — Verified directly in the current codebase, installed environment, or test runs.
> - **Working Assumption** — Temporary design choice adopted in the prototype pending formal City Council confirmation.
> - **Open Question** — Decision required from City Council stakeholders prior to production deployment.

---

## Confirmed Prototype Baseline (Facts)

Before reviewing open questions, these capabilities are **confirmed** in the current repository:
- **Formats:** Digital PDF, scanned/mixed PDF (PyMuPDF + Tesseract `v5.5.3.20260724`), JPG/JPEG, and PNG (`extractor.py`).
- **OCR Language:** English (`eng`) and orientation/script detection (`osd`) only.
- **Currency:** Indian Rupees (`INR` / `₹`) with Indian digit grouping across config, UI, validation, and database defaults.
- **AI Extraction:** Official `google-genai` SDK (`3.12.0`) calling `gemini-3.5-flash-lite` using `GEMINI_API_KEY` from local `.env` (sanitized from UI/logs).
- **Storage & Audit Trail:** Local SQLite (`invoices.db`) storing `invoices`, `line_items`, `original_data_json`, `corrected_data_json`, `change_log_json`, `reviewer_name`, `reviewer_id`, and `reviewed_at`.
- **Validation & Safety:** 10 automated checks in `validator.py` with `±₹0.01` rounding tolerance; `auto_approved` is always `False`.
- **Duplicate Detection:** Normalized vendor + invoice number matching (`Confirmed Duplicate`), corroborated/fuzzy matching (`Possible Duplicate`), and strict guardrail ensuring amount alone never flags a duplicate.
- **Authentication:** None implemented yet — Reviewer Name and Reviewer ID are currently self-entered free-text fields.
- **Testing Status:** 32 automated unit tests passing; 6-case automated pipeline run logged in `documentation/verification_log.md`; manual UI checks marked `Pending`.

---

## Discovery Questions & Working Assumptions

### 1. Supported Invoice Formats
| ID | Open Question for City Council | Confirmed Fact (Current System) | Working Assumption |
| :--- | :--- | :--- | :--- |
| **Q1.1** | Which file formats do vendors submit (PDF, JPG, PNG, TIFF, Word/Excel, email body, XML/e-Invoice JSON, paper scans)? | Accepts `.pdf`, `.jpg`, `.jpeg`, `.png` only. | Standard vendor invoices arrive as PDF, JPG, or PNG; unsupported formats are rejected with a clear message. |
| **Q1.2** | What is the maximum page count and file size per invoice (e.g., multi-page contractor BOQ attachments)? | Preview renders up to 5 pages; extraction processes all PDF pages. No hard upload size policy beyond Streamlit defaults. | Typical invoices are 1–10 pages and under 20 MB; larger tenders/annexures will be handled separately. |
| **Q1.3** | Will the council scan paper invoices using dedicated scanners (minimum 300 DPI) or mobile phone photos? | Lower-quality blurry JPGs (`TC-03`) showed OCR price/text errors caught as discrepancies. | Production scans will meet ≥ 300 DPI, upright orientation, and minimal skew. |

### 2. Languages and Currencies
| ID | Open Question for City Council | Confirmed Fact (Current System) | Working Assumption |
| :--- | :--- | :--- | :--- |
| **Q2.1** | Are all invoices issued in English, or do regional languages (e.g., Kannada, Hindi, Marathi, Tamil) appear on headers, line items, or stamps? | Only Tesseract `eng` and `osd` language packs are installed. | All production invoices are primarily in English; regional-language support can be scoped separately if required. |
| **Q2.2** | Should the system support **INR (`₹`) only**, or also foreign currencies (USD, EUR, GBP) with FX conversion rules? | UI, `config.py`, `validator.py`, and database default to `INR` (`₹`). | All municipal accounts payable invoices are denominated in **INR (`₹`)**. Foreign-currency invoices require explicit council FX policy. |
| **Q2.3** | Are invoices using `₹` glyphs instead of `Rs.`/`INR` common in scanned copies? | Sample tests used `Rs.`/`INR`; Tesseract `eng` can occasionally misread the `₹` glyph in low-res scans. | Both `₹` and `Rs.`/`INR` appear; AI extraction and human review will verify ambiguous currency markers. |

### 3. Supplier Identification
| ID | Open Question for City Council | Confirmed Fact (Current System) | Working Assumption |
| :--- | :--- | :--- | :--- |
| **Q3.1** | Does the council maintain an official **Approved Vendor Master List** with unique Vendor IDs and **GSTIN / PAN** numbers? | Prototype identifies suppliers solely by normalized `vendor_name` (stripping suffixes like `Pvt. Ltd.`, `Limited`, `Inc.`). | No vendor master integration exists in the prototype; matching currently relies on vendor name normalization. |
| **Q3.2** | Can a single parent supplier operate under multiple branch names, trade names, or GSTINs? | Vendor normalization only strips legal suffixes and punctuation; distinct branch names will not match automatically. | Production should adopt **Vendor ID + GSTIN** as the primary supplier key alongside normalized name. |
| **Q3.3** | Should invoices from unregistered or non-empanelled vendors be automatically blocked for investigation? | No vendor whitelist check is currently implemented. | Unlisted vendors are currently treated as normal invoices pending clerk review. |

### 4. Duplicate Invoice Policy
| ID | Open Question for City Council | Confirmed Fact (Current System) | Working Assumption |
| :--- | :--- | :--- | :--- |
| **Q4.1** | Should duplicate checks span all historical fiscal years or reset per financial year (e.g., `FY 2026-27`)? | `duplicate_checker.py` checks against **all** rows in SQLite regardless of date/fiscal year. | Checking across all stored history is safest to prevent year-boundary duplicate payments. |
| **Q4.2** | How should **revised/re-issued invoices**, **credit notes**, and **partial/milestone bills** sharing a base PO or invoice number be handled? | Exact normalized vendor + invoice number always triggers `Confirmed Duplicate` (even if amount differs, with a note to verify revised invoice). | Clerks review and decide whether to `Reject`, escalate for `Requires Further Investigation`, or override with written justification. |
| **Q4.3** | Who is authorized to override a `Confirmed Duplicate` or `Possible Duplicate` block? | Any clerk can currently tick the override checkbox and supply a text note. | In production, duplicate overrides should require **supervisor/finance officer** authorization. |

### 5. Required Invoice Fields
| ID | Open Question for City Council | Confirmed Fact (Current System) | Working Assumption |
| :--- | :--- | :--- | :--- |
| **Q5.1** | Which fields are **legally mandatory** for Indian municipal GST invoices (e.g., Supplier GSTIN, Council GSTIN, HSN/SAC codes, CGST/SGST/IGST split, place of supply, bank details, authorized signature)? | Prototype extracts `vendor_name`, `vendor_address`, `invoice_number`, `invoice_date`, `due_date`, `purchase_order_number`, `line_items`, `subtotal`, total `tax`, `grand_total`, `currency`. | Mandatory fields are currently limited to core header, line-item, and total fields; **GSTIN, HSN/SAC, and CGST/SGST/IGST breakdown** should be confirmed and added if legally required. |
| **Q5.2** | Is a valid **Purchase Order (PO) number** or **Work Order / Tender ID** mandatory before clerk review can be completed? | Missing PO number is stored as `null` and does not currently block review. | PO numbers are captured when present but treated as optional in the prototype. |
| **Q5.3** | What rounding tolerance is acceptable for GST and grand total math (e.g., `±₹0.01`, `±₹1.00` round-off)? | Default tolerance is `±₹0.01` (`config.MATH_TOLERANCE`), with support for documented `rounding`/`discount`/`other_charges` fields. | Strict `±₹0.01` tolerance is assumed unless a documented round-off line appears on the invoice. |

### 6. Existing Payment Systems
| ID | Open Question for City Council | Confirmed Fact (Current System) | Working Assumption |
| :--- | :--- | :--- | :--- |
| **Q6.1** | Which ERP / treasury / accounting system does the council use for payments (e.g., PFMS, IFMS, Tally, SAP, Oracle, custom portal)? | Prototype is standalone with local SQLite only; no ERP export/API integration exists. | Output is reviewed inside Streamlit first; future integration will use CSV/Excel export or a council-approved API. |
| **Q6.2** | Should this application perform **three-way matching** (Invoice vs. Purchase Order vs. Goods Receipt Note / Work Completion Certificate)? | Currently performs invoice-only checks and duplicate detection against prior invoices. | Three-way matching is out of scope for v1 unless council provides PO/GRN data feeds. |
| **Q6.3** | What export format does the accounts team need for downstream entry (CSV, XLSX, JSON, PDF audit pack)? | Text download (`.txt`) exists for raw OCR text; queue is viewable in-app. | Structured CSV/XLSX export of `Reviewed` records will be added after schema sign-off. |

### 7. Data Retention
| ID | Open Question for City Council | Confirmed Fact (Current System) | Working Assumption |
| :--- | :--- | :--- | :--- |
| **Q7.1** | How many years must uploaded invoice files, OCR text, extracted JSON, and audit logs be retained under municipal/CAG/tax audit rules? | No automated retention or purge policy is configured; SQLite records persist indefinitely. | Retain financial records and audit logs for **7–8 years** (common statutory benchmark), subject to council legal confirmation. |
| **Q7.2** | Are uploaded original PDF/image files required to be archived in immutable object storage alongside database records? | `uploads/` is ignored by Git and Streamlit processes uploaded files in memory without permanent file archiving. | Production requires durable, backed-up archival storage linked by `record_id` to each SQLite/PostgreSQL record. |
| **Q7.3** | What is the backup frequency, recovery point objective (RPO), and disaster recovery plan for the database? | Local single-file SQLite (`invoices.db`) has no automated backups. | Automated daily encrypted backups and restore drills will be configured before production. |

### 8. Privacy and Security
| ID | Open Question for City Council | Confirmed Fact (Current System) | Working Assumption |
| :--- | :--- | :--- | :--- |
| **Q8.1** | Do invoices contain personally identifiable information (PII) such as sole-proprietor names, personal PAN/Aadhaar, residential addresses, phone numbers, or bank account numbers? | Full raw invoice text is sent to the external Google Gemini API for structured parsing. | Assume invoices **may contain PII and sensitive banking/contract data**; legal/DPO review is mandatory before sending live vendor data to a cloud LLM. |
| **Q8.2** | Is the council subject to data residency requirements (e.g., data must remain inside India under government cloud/DPDP guidelines)? | Current prototype uses the public Gemini API endpoint (`google-genai`) via an API key. | Public cloud endpoints may not satisfy government residency rules; verify whether Vertex AI (India region), on-prem OCR/LLM, or contractual DPA is required. |
| **Q8.3** | How will API keys, DB credentials, and HTTPS/TLS encryption be managed in production? | `GEMINI_API_KEY` is stored in local `.env` (git-ignored) and redacted from error messages/UI; app currently serves plain HTTP on `localhost:8501`. | Production will use a secrets manager (never `.env` on shared laptops), rotated keys, and HTTPS behind a reverse proxy. |

### 9. Access Control
| ID | Open Question for City Council | Confirmed Fact (Current System) | Working Assumption |
| :--- | :--- | :--- | :--- |
| **Q9.1** | Who should have access to the system (Accounts Clerks, Senior Auditors, Finance Officers, Department Heads, IT Admins) and with what **role-based permissions (RBAC)**? | Prototype has **no login or RBAC**; any user opening the URL can edit records, override duplicates, or view the entire queue. | Production must enforce authenticated login with distinct roles: Clerk (extract/edit/review), Supervisor (duplicate overrides/final sign-off), Auditor (read-only), Admin (config). |
| **Q9.2** | Should the app integrate with the council's SSO / Active Directory / Microsoft Entra ID / Google Workspace? | Reviewer Name and Reviewer ID are currently typed manually. | SSO/authenticated identity will replace free-text reviewer fields so audit trails are tamper-resistant. |
| **Q9.3** | Should department staff only view invoices belonging to their own department? | Queue currently displays all invoices across all departments. | Central Accounts Payable staff view all records; department users (if granted access) are scoped to their cost center. |

### 10. AI API Usage
| ID | Open Question for City Council | Confirmed Fact (Current System) | Working Assumption |
| :--- | :--- | :--- | :--- |
| **Q10.1** | Is the council legally permitted to transmit municipal invoice text to **Google Gemini** (or another external AI provider)? | Prototype uses `gemini-3.5-flash-lite` via `google-genai` SDK. | External AI usage is assumed acceptable **only for synthetic/sample testing** until IT Security & Legal approve a production tier/agreement (including zero-training/data-retention terms). |
| **Q10.2** | What is the approved monthly AI API budget and fallback plan if the API is down or hits rate limits? | If Gemini fails or times out, the app preserves raw extracted text and displays a sanitized error without crashing. | Paid enterprise tier with rate-limit monitoring and manual-entry fallback is required for uninterrupted AP operations. |
| **Q10.3** | Should the council pin a specific stable Gemini model version and require re-validation before upgrading models? | `gemini-2.5-flash` returned HTTP 404 during setup and was updated to `gemini-3.5-flash-lite`. | Model changes must be controlled via configuration and re-tested against the benchmark suite before promotion. |

### 11. Invoice Processing Volumes
| ID | Open Question for City Council | Confirmed Fact (Current System) | Working Assumption |
| :--- | :--- | :--- | :--- |
| **Q11.1** | How many invoices are processed per day/month on average and during peak periods (e.g., March fiscal year-end)? | SQLite is single-writer and suitable for prototypes / low concurrency; UI processes one uploaded invoice at a time. | Assume prototype target of **< 500 invoices/month** and **1–3 concurrent clerks**. Higher volume or concurrency requires PostgreSQL + background task queue. |
| **Q11.2** | Is batch/bulk upload (e.g., 50 PDFs at once) or email-inbox ingestion required? | Only single-file manual upload via Streamlit is implemented. | Single-invoice interactive review is assumed for v1; bulk/email ingestion is a phase-2 requirement. |

### 12. Human Approval Requirements
| ID | Open Question for City Council | Confirmed Fact (Current System) | Working Assumption |
| :--- | :--- | :--- | :--- |
| **Q12.1** | What are the council's **multi-level financial delegation / approval thresholds** (e.g., `< ₹50,000` Clerk + Officer, `₹50,000–₹5,00,000` Finance Manager, `> ₹5,00,000` Commissioner)? | Prototype implements **single-step clerk review only** (`Reviewed`, `Requires Further Investigation`, `Rejected`) with **no payment approval**. | This system remains an **AI verification & clerk-review assistant**; formal payment authorization stays in the council's regulated financial workflow. |
| **Q12.2** | Should `Reviewed` records be locked (immutable) so edits after sign-off require a supervisor reopen and fresh audit entry? | Currently, clicking `Apply Corrections & Re-verify` after saving updates the same `record_id` while retaining `original_data_json`. | Production should lock finalized records and record versioned amendment histories instead of overwriting finalized review entries. |
| **Q12.3** | What segregation-of-duties (SoD) controls are mandatory (e.g., the person who enters an invoice cannot be the sole person overriding a discrepancy or approving payment)? | Not enforced yet because authentication/RBAC is not yet implemented. | Separate roles for preparer/clerk, reviewer/supervisor, and payment authorizer must be enforced before live financial use. |

---

## Key Risks Requiring Council Confirmation Before Production

| Risk | Severity | Why It Matters | Required Action / Mitigation Before Go-Live |
| :--- | :---: | :--- | :--- |
| **External Cloud AI & Data Residency / PII** | **Critical** | Sending live vendor invoices (potentially containing bank details, PAN/GSTIN, signatures, or PII) to a public Gemini API endpoint may violate government data residency, confidentiality, or DPDP obligations. | Legal/DPO approval, enterprise zero-training terms (e.g., Vertex AI India region) or on-prem alternative, and PII assessment. |
| **No Authentication or RBAC** | **Critical** | Currently anyone accessing the app URL can view invoices, enter any Reviewer Name/ID, modify records, or override duplicate blocks. | Implement SSO/authentication, strict RBAC, and segregation of duties before exposing outside `localhost`. |
| **Shared/Leaked API Key Risk** | **High** | A development `GEMINI_API_KEY` was pasted during prototyping. Shared/dev keys lack enterprise quotas, audit logging, and rotation policies. | Rotate the key immediately before deployment, move secrets to a dedicated secrets manager, and serve over HTTPS only. |
| **SQLite Single-File Concurrency & No Backups** | **High** | SQLite does not scale well for multi-clerk concurrent writes and lacks point-in-time recovery, high availability, and encrypted archival of uploaded PDFs. | Migrate to managed PostgreSQL (with automated encrypted backups) and immutable object storage for original invoice files. |
| **OCR & Blurry Scan Errors** | **High** | Verified in `TC-02` and `TC-03`: Tesseract misread quantities and prices on degraded scans (`₹850` → `₹1,690`). While validation caught the discrepancy, **subtle single-digit OCR errors could still match math if unnoticed** (e.g., wrong GSTIN or invoice #). | Enforce ≥ 300 DPI scan SOP, consider regional/enhanced OCR if needed, and keep mandatory human visual comparison against the original document. |
| **Missing Indian GST Compliance Fields** | **Medium** | Current schema extracts total `tax` only — not `GSTIN`, `HSN/SAC`, `CGST/SGST/IGST` split, or place of supply. | Confirm statutory GST fields required for audit and extend Pydantic schema, validator, and DB accordingly. |
| **Duplicate Override & Revised-Invoice Ambiguity** | **Medium** | Currently any clerk can override a duplicate block with free-text justification; no vendor master (`Vendor ID` / `GSTIN`) backs vendor normalization. | Integrate official Vendor Master list, define policy for credit notes/revised bills, and restrict duplicate overrides to supervisors. |
| **Model Deprecation / API Availability** | **Medium** | `gemini-2.5-flash` returned HTTP 404 during setup and required switching to `gemini-3.5-flash-lite`. Cloud models evolve continuously. | Pin approved model versions, keep the regression test suite (`sample_invoices/` + unit tests), and re-verify before every model upgrade. |
| **Audit Record Immutability** | **Medium** | Original snapshots are saved in `original_data_json`, but finalized records are not yet cryptographically locked against subsequent edits. | Add record locking, append-only audit event logs, and immutable retention policies matching municipal audit regulations. |

---

## Sign-Off Checklist (Prior to Production)
- [ ] IT Security & Legal approve AI provider, data residency, and PII handling.
- [ ] Finance Director signs off on mandatory GST/invoice fields, rounding tolerance, and duplicate override policy.
- [ ] Department confirms existing ERP integration format and Vendor Master source.
- [ ] IT Infrastructure provisions HTTPS hosting, SSO/RBAC, PostgreSQL, document archiving, and encrypted backups.
- [ ] Accounts team completes all **6 manual UI verification cases** in `documentation/verification_log.md`.
