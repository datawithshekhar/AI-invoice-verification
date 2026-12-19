"""SQLite database operations module for the AI Invoice Verification System.

Stores processed invoice records with:
- Unique internal record ID (e.g., REC-2026-0001)
- Vendor name (plus normalized form for duplicate matching)
- Invoice number (plus normalized form for duplicate matching)
- Invoice date, due date, purchase order number, department
- Monetary amounts (subtotal, tax, grand total/amount) and currency (default INR)
- Processing status (from validator.py) and clerk review status
- Reviewer notes, source filename, and timestamps
- Associated line items in a normalized child table
"""

from __future__ import annotations

import json
import re
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path
from typing import Any

import config

# ---------------------------------------------------------------------------
# Normalization helpers (shared with duplicate_checker.py)
# ---------------------------------------------------------------------------

_CORPORATE_SUFFIXES = (
    "private limited",
    "pvt ltd",
    "pvt. ltd.",
    "pvt",
    "private",
    "limited",
    "ltd",
    "incorporated",
    "inc",
    "corporation",
    "corp",
    "llc",
    "llp",
    "company",
    "co",
)


def normalize_vendor_name(value: str | None) -> str:
    """Normalize a vendor name for reliable duplicate comparison.

    Lowercases, removes punctuation and common legal entity suffixes
    (e.g., 'Pvt. Ltd.', 'Limited', 'Inc.'), and collapses whitespace.
    """
    if not value:
        return ""
    text = str(value).lower()
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()

    # Strip trailing corporate suffixes iteratively
    changed = True
    while changed and text:
        changed = False
        for suffix in _CORPORATE_SUFFIXES:
            clean_suffix = re.sub(r"[^a-z0-9\s]", " ", suffix).strip()
            if text == clean_suffix:
                break
            if text.endswith(" " + clean_suffix):
                text = text[: -(len(clean_suffix) + 1)].strip()
                changed = True
                break
    return text


def normalize_invoice_number(value: str | None) -> str:
    """Normalize an invoice number by keeping lowercase alphanumeric chars only."""
    if not value:
        return ""
    return re.sub(r"[^a-z0-9]", "", str(value).lower())


def _resolve_db_path(db_path: Path | str | None = None) -> Path:
    return Path(db_path) if db_path is not None else Path(config.DATABASE_PATH)


@contextmanager
def _connect(db_path: Path | str | None = None) -> Iterator[sqlite3.Connection]:
    """Open a SQLite connection that always commits/rolls back and closes cleanly."""
    path = _resolve_db_path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _date_to_iso(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    text = str(value).strip()
    return text or None


def _to_float(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _generate_record_id(conn: sqlite3.Connection, row_id: int) -> str:
    year = datetime.now().year
    candidate = f"REC-{year}-{row_id:04d}"
    # Guard against unlikely collision if rows were manually edited
    existing = conn.execute("SELECT 1 FROM invoices WHERE record_id = ?", (candidate,)).fetchone()
    if existing:
        candidate = f"REC-{year}-{row_id:04d}-{int(datetime.now().timestamp())}"
    return candidate


# ---------------------------------------------------------------------------
# Schema Initialization
# ---------------------------------------------------------------------------

def _serialize_json_safe(data: Any) -> str | None:
    """Serialize invoice dict (including date objects) cleanly to JSON text."""
    if data is None:
        return None

    def _default(obj: Any) -> str:
        if isinstance(obj, (date, datetime)):
            return obj.isoformat()
        return str(obj)

    return json.dumps(data, default=_default, ensure_ascii=False)


def _deserialize_json_safe(raw: str | None) -> Any:
    if not raw:
        return None
    try:
        return json.loads(raw)
    except (TypeError, json.JSONDecodeError):
        return None


def compute_changes_diff(original: dict[str, Any] | None, current: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Compute a field-by-field diff between original extracted and corrected values."""
    if not original or not current:
        return []

    def _norm(val: Any) -> str:
        if val is None:
            return ""
        if isinstance(val, datetime):
            return val.date().isoformat()
        if isinstance(val, date):
            return val.isoformat()
        return str(val).strip()

    field_pairs = [
        ("Vendor Name", "vendor_name", ("vendor_name",)),
        ("Vendor Address", "vendor_address", ("vendor_address",)),
        ("Invoice Number", "invoice_number", ("invoice_number",)),
        ("Invoice Date", "invoice_date", ("invoice_date",)),
        ("Due Date", "due_date", ("due_date",)),
        ("PO Number", "po_number", ("purchase_order_number", "po_number")),
        ("Department", "department", ("department",)),
        ("Currency", "currency", ("currency",)),
        ("Subtotal", "subtotal", ("subtotal", "reported_subtotal")),
        ("Tax", "tax", ("tax", "reported_tax")),
        ("Grand Total", "grand_total", ("grand_total", "reported_total", "amount")),
    ]

    def _pick(d: dict[str, Any], keys: tuple[str, ...]) -> Any:
        for k in keys:
            if k in d and d[k] is not None:
                return d[k]
        return None

    changes: list[dict[str, Any]] = []
    for label, field_key, keys in field_pairs:
        old_val = _pick(original, keys)
        new_val = _pick(current, keys)
        if field_key in ("subtotal", "tax", "grand_total"):
            old_num = _to_float(old_val)
            new_num = _to_float(new_val)
            if old_num == new_num:
                continue
            if old_num is not None and new_num is not None and abs(old_num - new_num) <= 0.001:
                continue
            changes.append({"field": label, "original": old_num, "corrected": new_num})
        else:
            old_s = _norm(old_val)
            new_s = _norm(new_val)
            if old_s != new_s:
                changes.append({"field": label, "original": old_s or "(empty)", "corrected": new_s or "(empty)"})

    # Compare line items summary
    def _norm_items(d: dict[str, Any]) -> list[dict[str, Any]]:
        out = []
        for item in d.get("line_items") or []:
            if not isinstance(item, dict):
                continue
            desc = (item.get("description") if "description" in item else item.get("Description")) or ""
            qty = _to_float(item.get("quantity") if "quantity" in item else item.get("Quantity"))
            price = _to_float(item.get("unit_price") if "unit_price" in item else item.get("Unit Price"))
            amt = _to_float(item.get("amount") if "amount" in item else item.get("Amount"))
            out.append({"description": str(desc).strip(), "quantity": qty, "unit_price": price, "amount": amt})
        return out

    old_items = _norm_items(original)
    new_items = _norm_items(current)
    if old_items != new_items:
        changes.append(
            {
                "field": "Line Items",
                "original": f"{len(old_items)} item(s)",
                "corrected": f"{len(new_items)} item(s) (modified)",
            }
        )

    return changes


def init_db(db_path: Path | str | None = None) -> Path:
    """Create SQLite database tables, migrate new audit columns, and create indexes."""
    path = _resolve_db_path(db_path)
    with _connect(path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS invoices (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                record_id TEXT UNIQUE,
                vendor_name TEXT,
                vendor_name_normalized TEXT NOT NULL DEFAULT '',
                vendor_address TEXT,
                invoice_number TEXT,
                invoice_number_normalized TEXT NOT NULL DEFAULT '',
                invoice_date TEXT,
                due_date TEXT,
                purchase_order_number TEXT,
                department TEXT,
                subtotal REAL,
                tax REAL,
                amount REAL,
                currency TEXT NOT NULL DEFAULT 'INR',
                processing_status TEXT NOT NULL,
                review_status TEXT NOT NULL DEFAULT 'Pending Clerk Review',
                reviewer_name TEXT NOT NULL DEFAULT '',
                reviewer_id TEXT NOT NULL DEFAULT '',
                reviewer_notes TEXT NOT NULL DEFAULT '',
                original_data_json TEXT,
                corrected_data_json TEXT,
                change_log_json TEXT,
                reviewed_at TEXT,
                file_name TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        # Safe schema migration for existing DB files created before audit columns
        existing_cols = {row["name"] for row in conn.execute("PRAGMA table_info(invoices)").fetchall()}
        migrations = [
            ("reviewer_name", "TEXT NOT NULL DEFAULT ''"),
            ("reviewer_id", "TEXT NOT NULL DEFAULT ''"),
            ("original_data_json", "TEXT"),
            ("corrected_data_json", "TEXT"),
            ("change_log_json", "TEXT"),
            ("reviewed_at", "TEXT"),
        ]
        for col_name, col_def in migrations:
            if col_name not in existing_cols:
                conn.execute(f"ALTER TABLE invoices ADD COLUMN {col_name} {col_def}")

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS line_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                invoice_record_id TEXT NOT NULL,
                description TEXT,
                quantity REAL,
                unit_price REAL,
                amount REAL,
                FOREIGN KEY (invoice_record_id)
                    REFERENCES invoices(record_id)
                    ON DELETE CASCADE
            )
            """
        )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_invoices_vendor_inv
            ON invoices(vendor_name_normalized, invoice_number_normalized)
            """
        )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_invoices_vendor_date
            ON invoices(vendor_name_normalized, invoice_date)
            """
        )
    return path


# ---------------------------------------------------------------------------
# CRUD Operations
# ---------------------------------------------------------------------------

def save_invoice_record(
    invoice_data: dict[str, Any],
    processing_status: str,
    review_status: str = "Pending Clerk Review",
    reviewer_notes: str = "",
    reviewer_name: str = "",
    reviewer_id: str = "",
    original_data: dict[str, Any] | None = None,
    file_name: str | None = None,
    db_path: Path | str | None = None,
) -> dict[str, Any]:
    """Insert a processed invoice record with original/corrected snapshots and line items."""
    init_db(db_path)

    vendor_name = (invoice_data.get("vendor_name") or "").strip() or None
    invoice_number = (invoice_data.get("invoice_number") or "").strip() or None
    vendor_norm = normalize_vendor_name(vendor_name)
    inv_num_norm = normalize_invoice_number(invoice_number)

    subtotal = _to_float(invoice_data.get("subtotal", invoice_data.get("reported_subtotal")))
    tax = _to_float(invoice_data.get("tax", invoice_data.get("reported_tax")))
    amount = _to_float(
        invoice_data.get("grand_total", invoice_data.get("reported_total", invoice_data.get("amount")))
    )
    currency = (invoice_data.get("currency") or config.DEFAULT_CURRENCY).strip().upper() or config.DEFAULT_CURRENCY
    now_iso = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    reviewed_at = now_iso if review_status != "Pending Clerk Review" else None

    orig_snapshot = original_data if original_data is not None else invoice_data
    change_log = compute_changes_diff(orig_snapshot, invoice_data)

    with _connect(db_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO invoices (
                record_id, vendor_name, vendor_name_normalized, vendor_address,
                invoice_number, invoice_number_normalized, invoice_date, due_date,
                purchase_order_number, department, subtotal, tax, amount, currency,
                processing_status, review_status, reviewer_name, reviewer_id,
                reviewer_notes, original_data_json, corrected_data_json,
                change_log_json, reviewed_at, file_name, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                None,
                vendor_name,
                vendor_norm,
                (invoice_data.get("vendor_address") or "").strip() or None,
                invoice_number,
                inv_num_norm,
                _date_to_iso(invoice_data.get("invoice_date")),
                _date_to_iso(invoice_data.get("due_date")),
                (invoice_data.get("purchase_order_number") or invoice_data.get("po_number") or "").strip() or None,
                (invoice_data.get("department") or "").strip() or None,
                subtotal,
                tax,
                amount,
                currency,
                processing_status,
                review_status,
                (reviewer_name or "").strip(),
                (reviewer_id or "").strip(),
                (reviewer_notes or "").strip(),
                _serialize_json_safe(orig_snapshot),
                _serialize_json_safe(invoice_data),
                _serialize_json_safe(change_log),
                reviewed_at,
                file_name,
                now_iso,
                now_iso,
            ),
        )
        row_id = int(cur.lastrowid)
        record_id = _generate_record_id(conn, row_id)
        conn.execute("UPDATE invoices SET record_id = ? WHERE id = ?", (record_id, row_id))

        for item in invoice_data.get("line_items") or []:
            if not isinstance(item, dict):
                continue
            desc = (item.get("description") if "description" in item else item.get("Description")) or ""
            qty = _to_float(item.get("quantity") if "quantity" in item else item.get("Quantity"))
            price = _to_float(item.get("unit_price") if "unit_price" in item else item.get("Unit Price"))
            line_amt = _to_float(item.get("amount") if "amount" in item else item.get("Amount"))
            conn.execute(
                """
                INSERT INTO line_items (invoice_record_id, description, quantity, unit_price, amount)
                VALUES (?, ?, ?, ?, ?)
                """,
                (record_id, str(desc).strip() or None, qty, price, line_amt),
            )

        row = conn.execute("SELECT * FROM invoices WHERE record_id = ?", (record_id,)).fetchone()
        return dict(row)


def update_review_status(
    record_id: str,
    review_status: str,
    reviewer_notes: str = "",
    reviewer_name: str = "",
    reviewer_id: str = "",
    processing_status: str | None = None,
    corrected_data: dict[str, Any] | None = None,
    db_path: Path | str | None = None,
) -> dict[str, Any] | None:
    """Update clerk review decision, reviewer details, and corrected values snapshot."""
    init_db(db_path)
    now_iso = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with _connect(db_path) as conn:
        existing = conn.execute("SELECT * FROM invoices WHERE record_id = ?", (record_id,)).fetchone()
        if not existing:
            return None

        new_proc = processing_status if processing_status is not None else existing["processing_status"]
        orig_data = _deserialize_json_safe(existing["original_data_json"])
        corr_json = existing["corrected_data_json"]
        changelog_json = existing["change_log_json"]

        vendor_name = existing["vendor_name"]
        vendor_norm = existing["vendor_name_normalized"]
        vendor_addr = existing["vendor_address"]
        inv_num = existing["invoice_number"]
        inv_num_norm = existing["invoice_number_normalized"]
        inv_date = existing["invoice_date"]
        due_date = existing["due_date"]
        po_num = existing["purchase_order_number"]
        dept = existing["department"]
        subtotal = existing["subtotal"]
        tax = existing["tax"]
        amount = existing["amount"]
        currency = existing["currency"]

        if corrected_data is not None:
            vendor_name = (corrected_data.get("vendor_name") or "").strip() or None
            vendor_norm = normalize_vendor_name(vendor_name)
            vendor_addr = (corrected_data.get("vendor_address") or "").strip() or None
            inv_num = (corrected_data.get("invoice_number") or "").strip() or None
            inv_num_norm = normalize_invoice_number(inv_num)
            inv_date = _date_to_iso(corrected_data.get("invoice_date"))
            due_date = _date_to_iso(corrected_data.get("due_date"))
            po_num = (corrected_data.get("purchase_order_number") or corrected_data.get("po_number") or "").strip() or None
            dept = (corrected_data.get("department") or "").strip() or None
            subtotal = _to_float(corrected_data.get("subtotal", corrected_data.get("reported_subtotal")))
            tax = _to_float(corrected_data.get("tax", corrected_data.get("reported_tax")))
            amount = _to_float(
                corrected_data.get("grand_total", corrected_data.get("reported_total", corrected_data.get("amount")))
            )
            currency = (corrected_data.get("currency") or config.DEFAULT_CURRENCY).strip().upper() or config.DEFAULT_CURRENCY
            corr_json = _serialize_json_safe(corrected_data)
            changelog_json = _serialize_json_safe(compute_changes_diff(orig_data, corrected_data))

            # Sync line items to match corrected invoice
            conn.execute("DELETE FROM line_items WHERE invoice_record_id = ?", (record_id,))
            for item in corrected_data.get("line_items") or []:
                if not isinstance(item, dict):
                    continue
                desc = (item.get("description") if "description" in item else item.get("Description")) or ""
                qty = _to_float(item.get("quantity") if "quantity" in item else item.get("Quantity"))
                price = _to_float(item.get("unit_price") if "unit_price" in item else item.get("Unit Price"))
                line_amt = _to_float(item.get("amount") if "amount" in item else item.get("Amount"))
                conn.execute(
                    """
                    INSERT INTO line_items (invoice_record_id, description, quantity, unit_price, amount)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (record_id, str(desc).strip() or None, qty, price, line_amt),
                )

        conn.execute(
            """
            UPDATE invoices
            SET vendor_name = ?, vendor_name_normalized = ?, vendor_address = ?,
                invoice_number = ?, invoice_number_normalized = ?, invoice_date = ?,
                due_date = ?, purchase_order_number = ?, department = ?,
                subtotal = ?, tax = ?, amount = ?, currency = ?,
                processing_status = ?, review_status = ?,
                reviewer_name = ?, reviewer_id = ?, reviewer_notes = ?,
                corrected_data_json = ?, change_log_json = ?,
                reviewed_at = ?, updated_at = ?
            WHERE record_id = ?
            """,
            (
                vendor_name,
                vendor_norm,
                vendor_addr,
                inv_num,
                inv_num_norm,
                inv_date,
                due_date,
                po_num,
                dept,
                subtotal,
                tax,
                amount,
                currency,
                new_proc,
                review_status,
                (reviewer_name or existing["reviewer_name"] or "").strip(),
                (reviewer_id or existing["reviewer_id"] or "").strip(),
                (reviewer_notes or "").strip(),
                corr_json,
                changelog_json,
                now_iso,
                now_iso,
                record_id,
            ),
        )
        row = conn.execute("SELECT * FROM invoices WHERE record_id = ?", (record_id,)).fetchone()
        return dict(row) if row else None


def get_invoice_by_record_id(
    record_id: str,
    db_path: Path | str | None = None,
) -> dict[str, Any] | None:
    """Fetch a single invoice record including line items and parsed audit snapshots."""
    init_db(db_path)
    with _connect(db_path) as conn:
        row = conn.execute("SELECT * FROM invoices WHERE record_id = ?", (record_id,)).fetchone()
        if not row:
            return None
        record = dict(row)
        items = conn.execute(
            "SELECT description, quantity, unit_price, amount FROM line_items WHERE invoice_record_id = ? ORDER BY id",
            (record_id,),
        ).fetchall()
        record["line_items"] = [dict(i) for i in items]
        record["original_data"] = _deserialize_json_safe(record.get("original_data_json"))
        record["corrected_data"] = _deserialize_json_safe(record.get("corrected_data_json"))
        record["change_log"] = _deserialize_json_safe(record.get("change_log_json")) or []
        return record


def get_all_invoices(
    review_statuses: list[str] | None = None,
    exclude_record_id: str | None = None,
    db_path: Path | str | None = None,
) -> list[dict[str, Any]]:
    """Return stored invoice records ordered from newest to oldest."""
    init_db(db_path)
    clauses: list[str] = []
    params: list[Any] = []

    if review_statuses:
        placeholders = ",".join("?" for _ in review_statuses)
        clauses.append(f"review_status IN ({placeholders})")
        params.extend(review_statuses)

    if exclude_record_id:
        clauses.append("record_id != ?")
        params.append(exclude_record_id)

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    query = f"SELECT * FROM invoices {where_sql} ORDER BY id DESC"

    with _connect(db_path) as conn:
        rows = conn.execute(query, params).fetchall()
        return [dict(r) for r in rows]


def get_status_counts(db_path: Path | str | None = None) -> dict[str, int]:
    """Return counts of stored invoices grouped by clerk review status."""
    init_db(db_path)
    with _connect(db_path) as conn:
        rows = conn.execute(
            "SELECT review_status, COUNT(*) AS cnt FROM invoices GROUP BY review_status"
        ).fetchall()
    counts = {row["review_status"]: int(row["cnt"]) for row in rows}
    counts["Total"] = sum(counts.values())
    return counts


def delete_invoice_record(record_id: str, db_path: Path | str | None = None) -> bool:
    """Delete an invoice record (and cascade line items). Returns True if deleted."""
    init_db(db_path)
    with _connect(db_path) as conn:
        cur = conn.execute("DELETE FROM invoices WHERE record_id = ?", (record_id,))
        return cur.rowcount > 0
