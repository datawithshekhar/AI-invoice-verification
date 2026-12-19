# Invoice Verification Test Plan & Verification Log

**Project:** City Council Accounts Department — AI Invoice Verification System  
**Currency Standard:** INR (Indian Rupees, `₹`)  
**Pipeline Tested:** `extractor.py` (PyMuPDF / Tesseract 5.5.3) → `ai_extractor.py` (`gemini-3.5-flash-lite`) → `validator.py` → `duplicate_checker.py` (isolated temporary SQLite DB; live `invoices.db` untouched)  
**Automated Run Date:** `2026-12-19`

> **Integrity Notice:** Automated pipeline outputs below are **exact, unedited results** captured by executing the real code on the sample files in `sample_invoices/`. **Manual UI verification in the Streamlit browser app (`http://localhost:8501`) is marked `Pending` for every test case until a human reviewer executes and signs off on it.**

---

## Summary Matrix

| Test ID | Scenario | Sample File | Extraction Method | Validation Status (Auto) | Duplicate Status (Auto) | Manual UI Check |
| :--- | :--- | :--- | :--- | :--- | :--- | :---: |
| **TC-01** | Clean Digital PDF | `sample_digital_invoice_inr.pdf` | `digital_pdf` | `Checks passed: ready for clerk review` | `No Duplicate Found` | **Pending** |
| **TC-02** | Scanned Image-Only PDF | `sample_scanned_invoice_inr.pdf` | `ocr_pdf` | `Needs human review` | `Confirmed Duplicate` | **Pending** |
| **TC-03** | Blurry / Low-Quality Scan | `tc03_blurry_invoice_inr.jpg` | `ocr_image` | `Potential discrepancy` | `Possible Duplicate` | **Pending** |
| **TC-04** | Incomplete Invoice | `tc04_incomplete_invoice_inr.pdf` | `digital_pdf` | `Needs human review` | `No Duplicate Found` | **Pending** |
| **TC-05** | Multi-Line-Item (8 items) | `tc05_multiline_invoice_inr.pdf` | `digital_pdf` | `Checks passed: ready for clerk review` | `No Duplicate Found` | **Pending** |
| **TC-06** | Duplicate Invoice (Normalized) | `tc06_duplicate_invoice_inr.pdf` | `digital_pdf` | `Checks passed: ready for clerk review` | `Confirmed Duplicate` | **Pending** |

*(Automated note: `TC-01` was saved into the isolated temp DB as `REC-2026-0001` immediately after extraction so `TC-02`, `TC-03`, and `TC-06` could be evaluated against a real prior record.)*

---

## TC-01 — Clean Digital PDF Invoice

- **File:** `sample_invoices/sample_digital_invoice_inr.pdf` (`4,418 bytes`)
- **Automated Pipeline:** Executed (`digital_pdf`, `1 page`, `1,043 chars`, `0` extractor warnings, `gemini-3.5-flash-lite`)
- **Manual UI Verification Status:** **Pending**

### 1. Expected Invoice Information
| Field | Expected Value |
| :--- | :--- |
| Vendor Name | `CivicRoad Infrastructure Pvt. Ltd.` |
| Vendor Address | `420 Municipal Marg, Sector 12, Bengaluru 560001` |
| Invoice Number | `INV-2026-0412` |
| Invoice Date | `2026-12-05` |
| Due Date | `2027-01-04` |
| PO Number | `PO-PW-2026-118` |
| Line Items | 3 items (`12 × 850.00 = 10,200.00`; `5 × 620.00 = 3,100.00`; `1 × 1,550.00 = 1,550.00`) |
| Subtotal / Tax / Grand Total | `₹14,850.00` / `₹2,673.00` (18% GST) / `₹17,523.00` |
| Currency | `INR` |

### 2. Actual Extracted Information (Verbatim Automated Run)
- Vendor Name: `CivicRoad Infrastructure Pvt. Ltd.`
- Vendor Address: `420 Municipal Marg, Sector 12, Bengaluru 560001`
- Invoice Number: `INV-2026-0412`
- Invoice Date: `2026-12-05` | Due Date: `2027-01-04` | PO: `PO-PW-2026-118`
- Line Items: 3 exact items (`12 × 850.0 = 10200.0`; `5 × 620.0 = 3100.0`; `1 × 1550.0 = 1550.0`)
- Subtotal: `14850.0` | Tax: `2673.0` | Grand Total: `17523.0` | Currency: `INR`
- AI Extraction Warnings: `[]`

### 3. Expected vs. Actual Comparison
All header fields, dates, 3 line items, subtotal, tax, grand total, and currency matched expected values exactly.

### 4. Incorrect or Missing Fields
- None identified in automated run.

### 5. Validation Results
- **Overall:** `Checks passed: ready for clerk review` (`auto_approved: False`)
- **Warnings / Discrepancies:** `0` warnings, `0` discrepancies (all 10 checks `PASS`).

### 6. Duplicate Detection Results
- **Status:** `No Duplicate Found` (`requires_clerk_block: False`, checked against 0 prior records).

### 7. Manual Verification Procedure (Status: Pending)
1. Open `http://localhost:8501`, upload `sample_digital_invoice_inr.pdf`, and click **Extract Invoice**.
2. Visually confirm preview matches all fields, 3 INR line items, and totals (`₹14,850.00`, `₹2,673.00`, `₹17,523.00`).
3. Confirm status badge reads `Checks passed: ready for clerk review` and `No Duplicate Found`.
4. Confirm **Mark as Reviewed** stays disabled until Reviewer Name, Reviewer ID, and confirmation checkbox are completed.
5. Save as **Reviewed** and record the generated `Record ID` below.
- **Reviewer Notes / Sign-off:** `Pending`

---

## TC-02 — Scanned Image-Only PDF Invoice

- **File:** `sample_invoices/sample_scanned_invoice_inr.pdf` (`274,327 bytes`)
- **Automated Pipeline:** Executed (`ocr_pdf`, `1 page`, `716 chars`, `gemini-3.5-flash-lite`)
- **Manual UI Verification Status:** **Pending**

### 1. Expected Invoice Information
Same invoice content as **TC-01** (`CivicRoad Infrastructure Pvt. Ltd.`, `INV-2026-0412`, `2026-12-05`, due `2027-01-04`, 3 line items including Row 3 qty `1`, subtotal `₹14,850.00`, tax `₹2,673.00`, grand total `₹17,523.00`, `INR`).

### 2. Actual Extracted Information (Verbatim Automated Run)
- Extractor Warning: `Page 1 had insufficient extractable text (0 chars); applied Tesseract OCR.`
- Vendor Name: `CivicRoad Infrastructure Pvt. Ltd.`
- Vendor Address: `420 Municipal Marg, Sector 12, Bengaluru 560001`
- Invoice Number: `INV-2026-0412` | PO: `PO-PW-2026-118`
- Invoice Date: `2026-12-05` | Due Date: `2027-01-04`
- Line Items:
  - Row 1: `Asphalt Patching & Resurfacing (Oak Rd)` — qty `12.0`, price `850.0`, amount `10200.0`
  - Row 2: `Traffic Control & Signage Crew (Days)` — qty `5.0`, price `620.0`, amount `3100.0`
  - Row 3: `Roadway Striping & Reflective Paint` — qty **`null`**, price `1550.0`, amount `1550.0`
- Subtotal: `14850.0` | Tax: `2673.0` | Grand Total: `17523.0` | Currency: `INR`
- AI Extraction Warning: `OCR artifact in quantity field for third line item ('% RS. 1550, 00 Ro. J, 550.00'), quantity is unreadable and set to null.`

### 3. Expected vs. Actual Comparison
All header fields, totals, currency, and rows 1–2 matched. On Row 3, OCR garbled the quantity column, so Gemini followed the anti-hallucination rule and returned `null` instead of guessing `1`.

### 4. Incorrect or Missing Fields
- **Missing (`null`):** `line_items[2].quantity` (expected `1.0`, actual `null`).

### 5. Validation Results
- **Overall:** `Needs human review` (`auto_approved: False`)
- **Warnings (2):**
  1. `Line-Item Completeness: Row 3 missing quantity.`
  2. `Field Readability & Certainty: OCR artifact in quantity field for third line item ('% RS. 1550, 00 Ro. J, 550.00'), quantity is unreadable and set to null.`
- **Discrepancies (0):** None (math on available values still reconciled to `₹14,850.00` / `₹17,523.00`).

### 6. Duplicate Detection Results
- **Status:** `Confirmed Duplicate` (`requires_clerk_block: True`)
- **Match Reason:** Exact match on normalized vendor identity (`civicroad infrastructure`) and invoice number (`inv20260412`) with `REC-2026-0001` (date and amount match).

### 7. Manual Verification Procedure (Status: Pending)
1. Save **TC-01** in the app first, then upload `sample_scanned_invoice_inr.pdf` and click **Extract Invoice**.
2. Expand **Original Extracted Raw Text** and verify the OCR fallback warning appears (`0 chars` embedded text).
3. Verify Row 3 quantity warning is shown under **4. Verification Status** (`Needs human review`) and **Duplicate Invoice Check** flags **`Confirmed Duplicate`**.
4. Correct Row 3 quantity to `1` in Section 5, verify the diff table records the change, and confirm **Mark as Reviewed** stays blocked unless duplicate override + justification are entered (or click **Reject Invoice**).
- **Reviewer Notes / Sign-off:** `Pending`

---

## TC-03 — Blurry / Low-Quality Scanned Invoice (JPG)

- **File:** `sample_invoices/tc03_blurry_invoice_inr.jpg` (`42,306 bytes`, downscaled, Gaussian blurred `r=1.6`, tilted `2°`, JPEG quality `45`)
- **Automated Pipeline:** Executed (`ocr_image`, `1 page`, `674 chars`, `gemini-3.5-flash-lite`)
- **Manual UI Verification Status:** **Pending**

### 1. Expected Invoice Information
Same original invoice content as **TC-01** (`CivicRoad Infrastructure Pvt. Ltd.`, `INV-2026-0412`, `420 Municipal Marg, Sector 12, Bengaluru 560001`, 3 clean rows summing to `₹14,850.00`, tax `₹2,673.00`, total `₹17,523.00`, `INR`). Because the scan is heavily degraded, the system **should surface OCR warnings/discrepancies and require human review** rather than silently passing.

### 2. Actual Extracted Information (Verbatim Automated Run)
- Vendor Name: `CivicRoad infrastructure Pvt. Lid.` *(OCR typo)*
- Vendor Address: `420 Menicipel Marg. Sector 12, Bengelury seooot` *(OCR typo)*
- Invoice Number: `INV: 2026-0412` *(colon instead of hyphen)*
- Invoice Date: `2026-12-05` | Due Date: `2027-01-04` | PO: `PO-PW-2026-118`
- Line Items:
  - Row 1: `Asphalt Patching 6 Resurfacing (Ose RA)` — qty `12.0`, price `1690.0`, amount `20200.0`
  - Row 2: `Teattic Control 6 Signage Crew (Days)` — qty `5.0`, price `620.0`, amount `3300.0`
  - Row 3: `Roadway Striping & Reflective Faint` — qty `1.0`, price `3950.0`, amount `3950.0`
- Subtotal: `14850.0` | Tax: `2673.0` | Grand Total: `17523.0` | Currency: `INR`
- AI Extraction Warnings (2):
  1. `OCR artifacts present in vendor name, address, and line item descriptions/amounts.`
  2. `Quantity and unit price values contain OCR noise (e.g., 'wy', 'Gait Frice', 'Rmcrant'). Line amounts appear mathematically inconsistent with quantity * unit_price due to OCR errors, but extracted exactly as printed.`

### 3. Expected vs. Actual Comparison
Dates, PO number, subtotal, tax, grand total, and currency survived OCR accurately; vendor text, address, invoice punctuation, and all 3 line-item prices/amounts suffered blur distortion—**and both the AI warnings and validator caught the resulting errors cleanly**.

### 4. Incorrect or Missing Fields
- **Incorrect (OCR noise):**
  - `vendor_name`: `Lid.` instead of `Ltd.`
  - `vendor_address`: `Menicipel`, `Bengelury seooot`
  - `invoice_number`: `INV: 2026-0412` (colon instead of hyphen)
  - Row 1 description/price/amount (`1690.0` / `20200.0` vs expected `850.0` / `10200.0`)
  - Row 2 description/amount (`3300.0` vs expected `3100.0`)
  - Row 3 description/price/amount (`3950.0` vs expected `1550.0`)

### 5. Validation Results
- **Overall:** `Potential discrepancy` (`auto_approved: False`)
- **Discrepancies (2):**
  1. `Line-Item Calculations: Row 1: 12 × ₹1,690.00 = ₹20,280.00, but invoice shows ₹20,200.00 (difference -₹80.00); Row 2: 5 × ₹620.00 = ₹3,100.00, but invoice shows ₹3,300.00 (difference ₹200.00).`
  2. `Subtotal Reconciliation: Line items sum to ₹27,450.00, but billed subtotal is ₹14,850.00 (difference: -₹12,600.00).`
- **Warnings (1):** OCR artifacts / uncertainty flags surfaced verbatim.

### 6. Duplicate Detection Results
- **Status:** `Possible Duplicate` (`requires_clerk_block: True`)
- **Match Reason:** Normalized invoice number (`inv20260412`), date (`2026-12-05`), and amount match `REC-2026-0001`, although vendor names differ due to OCR noise (`CivicRoad infrastructure Pvt. Lid.` vs `CivicRoad Infrastructure Pvt. Ltd.`).

### 7. Manual Verification Procedure (Status: Pending)
1. Upload `tc03_blurry_invoice_inr.jpg` in `http://localhost:8501` and click **Extract Invoice**.
2. Confirm preview visibly shows the blurry tilted scan and both **`Potential discrepancy`** and **`Possible Duplicate`** banners appear inside **5. Clerk Review & Correction**.
3. Verify the clerk can either correct values against a clear re-scan or mark the record **`Requires Further Investigation`** / **`Rejected`**.
- **Reviewer Notes / Sign-off:** `Pending`

---

## TC-04 — Incomplete Invoice (Missing Fields)

- **File:** `sample_invoices/tc04_incomplete_invoice_inr.pdf` (`2,654 bytes`)
- **Automated Pipeline:** Executed (`digital_pdf`, `1 page`, `532 chars`, `gemini-3.5-flash-lite`)
- **Manual UI Verification Status:** **Pending**

### 1. Expected Invoice Information
| Field | Expected Value |
| :--- | :--- |
| Vendor Name | `MetroWater Testing Services` |
| Vendor Address | `null` (intentionally omitted) |
| Invoice Number | `null` (intentionally omitted) |
| Invoice Date | `2026-12-14` |
| Due Date | `null` (intentionally omitted) |
| PO Number | `null` (intentionally omitted) |
| Line Items | 2 items (`2 × 1,250.00 = 2,500.00`; `1 × 800.00 = 800.00`) |
| Subtotal / Tax / Grand Total | `null` / `null` / `3,300.00` |
| Currency | `null` (intentionally omitted) |

### 2. Actual Extracted Information (Verbatim Automated Run)
- Vendor Name: `MetroWater Testing Services` | Vendor Address: `null`
- Invoice Number: `null` | PO: `null`
- Invoice Date: `2026-12-14` | Due Date: `null`
- Line Items: 2 exact items (`2 × 1250.0 = 2500.0`; `1 × 800.0 = 800.0`)
- Subtotal: `null` | Tax: `null` | Grand Total: `3300.0` | Currency: `null`
- AI Extraction Warnings (4): missing currency, missing invoice number, missing vendor address, missing subtotal/tax breakdown.

### 3. Expected vs. Actual Comparison
Exact match — Gemini did **not** invent any missing address, invoice number, due date, PO number, subtotal, tax, or currency.

### 4. Incorrect or Missing Fields
- **Intentionally Missing (`null`):** `vendor_address`, `invoice_number`, `due_date`, `purchase_order_number`, `subtotal`, `tax`, `currency`.

### 5. Validation Results
- **Overall:** `Needs human review` (`auto_approved: False`)
- **Warnings (7):** Vendor address missing, invoice number missing, due date missing, subtotal missing (line items sum to `₹3,300.00`), cannot reconcile grand total without subtotal, currency not explicitly stated, plus AI uncertainty warnings.
- **Discrepancies (0):** None.

### 6. Duplicate Detection Results
- **Status:** `No Duplicate Found` (`requires_clerk_block: False`, checked against 1 prior record).

### 7. Manual Verification Procedure (Status: Pending)
1. Upload `tc04_incomplete_invoice_inr.pdf` and click **Extract Invoice**.
2. Confirm missing fields show `Not found` / `Not found (null)` (never `₹0.00` or invented values).
3. Confirm all 7 warnings are listed with clear reasons under **4. Verification Status** and remain visible in Section 5.
4. Enter reviewer details and test saving as **`Requires Further Investigation`**; verify it appears in **Verification Queue**.
- **Reviewer Notes / Sign-off:** `Pending`

---

## TC-05 — Multi-Line-Item Invoice (8 Items + 18% GST)

- **File:** `sample_invoices/tc05_multiline_invoice_inr.pdf` (`5,522 bytes`)
- **Automated Pipeline:** Executed (`digital_pdf`, `1 page`, `1,406 chars`, `gemini-3.5-flash-lite`)
- **Manual UI Verification Status:** **Pending**

### 1. Expected Invoice Information
- Vendor: `BrightCity Electricals Pvt. Ltd.`, `18 Industrial Estate, Peenya, Bengaluru 560058`
- Invoice #: `INV-2026-0891` | PO: `PO-EL-2026-204` | Issued: `2026-12-12` | Due: `2027-01-11` | Currency: `INR`
- 8 Line Items totaling `₹97,050.00`:
  1. `LED Streetlight Fixture 60W` — `20 × 1,850.00 = 37,000.00`
  2. `Galvanized Mounting Bracket` — `20 × 420.00 = 8,400.00`
  3. `Weatherproof Junction Box` — `15 × 310.00 = 4,650.00`
  4. `Armoured Copper Cable (Meters)` — `100 × 95.00 = 9,500.00`
  5. `MCB Control Switch 32A` — `12 × 650.00 = 7,800.00`
  6. `Installation Crew Labor (Days)` — `6 × 2,200.00 = 13,200.00`
  7. `Hydraulic Lift Rental (Days)` — `3 × 4,500.00 = 13,500.00`
  8. `Safety Cones & Barricade Tape` — `4 × 750.00 = 3,000.00`
- Subtotal: `₹97,050.00` | GST (18%): `₹17,469.00` | Grand Total: **`₹1,14,519.00`**

### 2. Actual Extracted Information (Verbatim Automated Run)
All header fields, all 8 line items, `subtotal: 97050.0`, `tax: 17469.0`, `grand_total: 114519.0`, and `currency: "INR"` extracted verbatim with `0` AI warnings.

### 3. Expected vs. Actual Comparison
Exact match across all 8 rows and Indian-grouped grand total (`₹1,14,519.00`).

### 4. Incorrect or Missing Fields
- None identified in automated run.

### 5. Validation Results
- **Overall:** `Checks passed: ready for clerk review` (`auto_approved: False`)
- **Warnings / Discrepancies:** `0` warnings, `0` discrepancies. Grand total reconciliation confirmed `Subtotal (₹97,050.00) + Tax (₹17,469.00) equals billed grand total ₹1,14,519.00`.

### 6. Duplicate Detection Results
- **Status:** `No Duplicate Found` (`requires_clerk_block: False`, checked against 1 prior record).

### 7. Manual Verification Procedure (Status: Pending)
1. Upload `tc05_multiline_invoice_inr.pdf` and click **Extract Invoice**.
2. Confirm all 8 line items render in the table with `₹` formatting and Grand Total displays using Indian grouping (`₹1,14,519.00`).
3. Edit one line-item quantity in Section 5, click **Apply Corrections & Re-verify**, and verify the subtotal/GST/total recalculate and the change appears in **Original Extracted vs. Corrected Values**.
- **Reviewer Notes / Sign-off:** `Pending`

---

## TC-06 — Duplicate Invoice (Vendor Suffix & Invoice # Variation)

- **File:** `sample_invoices/tc06_duplicate_invoice_inr.pdf` (`4,189 bytes`)
- **Automated Pipeline:** Executed (`digital_pdf`, `1 page`, `975 chars`, `gemini-3.5-flash-lite`)
- **Manual UI Verification Status:** **Pending**

### 1. Expected Invoice Information
Duplicate of **TC-01** (`REC-2026-0001`) disguised with different formatting:
- Vendor Name printed as: `CIVICROAD INFRASTRUCTURE LIMITED` *(vs. `CivicRoad Infrastructure Pvt. Ltd.`)*
- Invoice Number printed as: `inv 2026 / 0412` *(vs. `INV-2026-0412`)*
- Same date (`2026-12-05`), line items, subtotal (`₹14,850.00`), tax (`₹2,673.00`), grand total (`₹17,523.00`), and currency (`INR`).

### 2. Actual Extracted Information (Verbatim Automated Run)
- Vendor Name: `CIVICROAD INFRASTRUCTURE LIMITED`
- Vendor Address: `420 Municipal Marg, Sector 12, Bengaluru 560001`
- Invoice Number: `inv 2026 / 0412` | PO: `PO-PW-2026-118`
- Invoice Date: `2026-12-05` | Due Date: `2027-01-04`
- Line Items: 3 exact items matching TC-01
- Subtotal: `14850.0` | Tax: `2673.0` | Grand Total: `17523.0` | Currency: `INR`

### 3. Expected vs. Actual Comparison
Extraction matched the printed document accurately, and normalization successfully linked `CIVICROAD INFRASTRUCTURE LIMITED` → `civicroad infrastructure` and `inv 2026 / 0412` → `inv20260412`.

### 4. Incorrect or Missing Fields
- None in extraction; this invoice is intentionally a **duplicate submission**.

### 5. Validation Results
- **Overall:** `Checks passed: ready for clerk review` (document itself is mathematically valid), `auto_approved: False`.
- *(Note: In `app.py`, when `duplicate_checker` returns `Confirmed Duplicate`, `app.py` also injects `duplicate_found=True` into `validator.validate_invoice()`, upgrading the live UI status to `Potential discrepancy` and blocking silent acceptance!)*

### 6. Duplicate Detection Results
- **Status:** `Confirmed Duplicate` (`requires_clerk_block: True`)
- **Match Reason:** Exact match on normalized vendor identity (`civicroad infrastructure`) and invoice number (`inv20260412`) with `REC-2026-0001` (invoice date matches; amount matches).

### 7. Manual Verification Procedure (Status: Pending)
1. Ensure **TC-01** has been saved in `Verification Queue` (`invoices.db`).
2. Upload `tc06_duplicate_invoice_inr.pdf` and click **Extract Invoice**.
3. Confirm **`Confirmed Duplicate`** appears with the matching `REC-2026-0001` card and **4. Verification Status** flags `Potential discrepancy`.
4. Confirm **Mark as Reviewed** is **disabled** even after entering Reviewer Name, ID, and standard confirmation checkbox, until the separate duplicate override checkbox + justification note are provided (or click **Reject Invoice**).
5. Check **Verification Queue** to confirm the audit trail preserves the duplicate decision.
- **Reviewer Notes / Sign-off:** `Pending`

---

## Automated Unit Test Coverage

Run the entire unit test suite anytime with:

```powershell
python -m unittest discover -s tests -v
```

| Test File | Focus Area |
| :--- | :--- |
| `tests/test_validator.py` | Required fields, date formats & ordering, line-item math, subtotal/rounding/adjustments, grand total with other charges & discount, missing currency, uncertain markers, UI schema compatibility, `auto_approved=False`. |
| `tests/test_duplicate_checker.py` | SQLite CRUD, normalization helpers, audit trail (`original_data` / `corrected_data` / `change_log`), confirmed duplicates, fuzzy OCR typo possible duplicates, missing invoice # possible duplicates, amount-alone guardrail, recurring vendor guardrail. |
| `tests/test_invoice_edge_cases.py` | Floating-point precision (`0.10 + 0.20`), fractional quantities & tolerance boundaries, 8-line multi-item GST invoice, negative quantity warning, completely empty invoice payload, missing subtotal/tax/currency with math error, cross-currency and `???` invoice # duplicate edge cases. |
