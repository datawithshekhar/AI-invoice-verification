"""Unit tests for database.py and duplicate_checker.py.

Uses isolated temporary SQLite databases so the project's live invoices.db
is never modified by tests.

Run with:
    python -m unittest discover -s tests -v
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import database
import duplicate_checker


def make_invoice(**overrides) -> dict:
    base = {
        "vendor_name": "CivicRoad Infrastructure Pvt. Ltd.",
        "vendor_address": "420 Municipal Marg, Bengaluru 560001",
        "invoice_number": "INV-2026-0412",
        "invoice_date": "2026-12-05",
        "due_date": "2027-01-04",
        "purchase_order_number": "PO-PW-2026-118",
        "department": "Public Works & Roads",
        "subtotal": 14850.0,
        "tax": 2673.0,
        "grand_total": 17523.0,
        "currency": "INR",
        "line_items": [
            {
                "description": "Asphalt Patching",
                "quantity": 12.0,
                "unit_price": 850.0,
                "amount": 10200.0,
            }
        ],
    }
    base.update(overrides)
    return base


class TestDatabaseAndDuplicateChecker(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmpdir.name) / "test_invoices.db"
        database.init_db(self.db_path)

    def tearDown(self) -> None:
        self._tmpdir.cleanup()

    def test_normalization_helpers(self) -> None:
        self.assertEqual(
            database.normalize_vendor_name("CivicRoad Infrastructure Pvt. Ltd."),
            database.normalize_vendor_name("CIVICROAD INFRASTRUCTURE LIMITED"),
        )
        self.assertEqual(
            database.normalize_invoice_number("INV-2026-0412"),
            database.normalize_invoice_number("inv 2026 / 0412"),
        )

    def test_save_fetch_update_delete_record(self) -> None:
        saved = database.save_invoice_record(
            make_invoice(),
            processing_status="Checks passed: ready for clerk review",
            review_status="Pending Clerk Review",
            reviewer_notes="Initial save",
            file_name="inv_0412.pdf",
            db_path=self.db_path,
        )
        self.assertTrue(saved["record_id"].startswith("REC-"))
        self.assertEqual(saved["vendor_name"], "CivicRoad Infrastructure Pvt. Ltd.")
        self.assertEqual(saved["invoice_number"], "INV-2026-0412")
        self.assertEqual(saved["amount"], 17523.0)
        self.assertEqual(saved["currency"], "INR")
        self.assertEqual(saved["review_status"], "Pending Clerk Review")

        fetched = database.get_invoice_by_record_id(saved["record_id"], db_path=self.db_path)
        self.assertIsNotNone(fetched)
        self.assertEqual(len(fetched["line_items"]), 1)

        updated = database.update_review_status(
            saved["record_id"],
            review_status="Approved",
            reviewer_notes="Verified by clerk",
            db_path=self.db_path,
        )
        self.assertEqual(updated["review_status"], "Approved")
        self.assertEqual(updated["reviewer_notes"], "Verified by clerk")

        counts = database.get_status_counts(db_path=self.db_path)
        self.assertEqual(counts["Approved"], 1)
        self.assertEqual(counts["Total"], 1)

        self.assertTrue(database.delete_invoice_record(saved["record_id"], db_path=self.db_path))
        self.assertIsNone(database.get_invoice_by_record_id(saved["record_id"], db_path=self.db_path))

    def test_audit_trail_original_vs_corrected_and_reviewer_details(self) -> None:
        original = make_invoice(vendor_address="Old Addr", grand_total=17523.0)
        corrected = make_invoice(vendor_address="420 Municipal Marg, New Block", grand_total=17600.0)
        corrected["line_items"][0]["amount"] = 10277.0

        saved = database.save_invoice_record(
            corrected,
            processing_status="Checks passed: ready for clerk review",
            review_status="Reviewed",
            reviewer_notes="Fixed OCR address and line total",
            reviewer_name="Priya Sharma",
            reviewer_id="ACCT-CLK-104",
            original_data=original,
            db_path=self.db_path,
        )
        fetched = database.get_invoice_by_record_id(saved["record_id"], db_path=self.db_path)
        self.assertEqual(fetched["reviewer_name"], "Priya Sharma")
        self.assertEqual(fetched["reviewer_id"], "ACCT-CLK-104")
        self.assertEqual(fetched["review_status"], "Reviewed")
        self.assertEqual(fetched["original_data"]["vendor_address"], "Old Addr")
        self.assertEqual(fetched["corrected_data"]["vendor_address"], "420 Municipal Marg, New Block")
        changed_fields = {c["field"] for c in fetched["change_log"]}
        self.assertIn("Vendor Address", changed_fields)
        self.assertIn("Grand Total", changed_fields)
        self.assertIn("Line Items", changed_fields)

        # Update to Requires Further Investigation with updated notes
        updated = database.update_review_status(
            saved["record_id"],
            review_status="Requires Further Investigation",
            reviewer_notes="Requested revised PDF from vendor",
            reviewer_name="Priya Sharma",
            reviewer_id="ACCT-CLK-104",
            corrected_data=corrected,
            db_path=self.db_path,
        )
        self.assertEqual(updated["review_status"], "Requires Further Investigation")
        self.assertIsNotNone(updated["reviewed_at"])

    def test_empty_db_returns_no_duplicate(self) -> None:
        res = duplicate_checker.check_duplicate(make_invoice(), db_path=self.db_path)
        self.assertEqual(res["status"], duplicate_checker.STATUS_NO_DUPLICATE)
        self.assertFalse(res["requires_clerk_block"])
        self.assertEqual(res["matches"], [])

    def test_confirmed_duplicate_normalized_vendor_and_invoice_number(self) -> None:
        saved = database.save_invoice_record(
            make_invoice(),
            processing_status="Checks passed: ready for clerk review",
            review_status="Approved",
            db_path=self.db_path,
        )
        incoming = make_invoice(
            vendor_name="CIVICROAD INFRASTRUCTURE LIMITED",
            invoice_number="inv 2026 / 0412",
        )
        res = duplicate_checker.check_duplicate(incoming, db_path=self.db_path)
        self.assertEqual(res["status"], duplicate_checker.STATUS_CONFIRMED_DUPLICATE)
        self.assertTrue(res["is_duplicate"])
        self.assertTrue(res["requires_clerk_block"])
        self.assertEqual(res["matches"][0]["record"]["record_id"], saved["record_id"])
        self.assertEqual(res["matches"][0]["confidence"], "High")

    def test_exclude_record_id_does_not_flag_self(self) -> None:
        saved = database.save_invoice_record(
            make_invoice(),
            processing_status="Checks passed: ready for clerk review",
            db_path=self.db_path,
        )
        res = duplicate_checker.check_duplicate(
            make_invoice(),
            exclude_record_id=saved["record_id"],
            db_path=self.db_path,
        )
        self.assertEqual(res["status"], duplicate_checker.STATUS_NO_DUPLICATE)

    def test_amount_alone_never_triggers_duplicate(self) -> None:
        database.save_invoice_record(
            make_invoice(),
            processing_status="Checks passed: ready for clerk review",
            db_path=self.db_path,
        )
        different_vendor_same_amount = make_invoice(
            vendor_name="MetroGrid Utilities Corp.",
            invoice_number="MG-99881",
            invoice_date="2026-12-05",
            grand_total=17523.0,
        )
        res = duplicate_checker.check_duplicate(different_vendor_same_amount, db_path=self.db_path)
        self.assertEqual(res["status"], duplicate_checker.STATUS_NO_DUPLICATE)
        self.assertFalse(res["requires_clerk_block"])

    def test_recurring_same_vendor_different_invoice_and_date_is_not_duplicate(self) -> None:
        database.save_invoice_record(
            make_invoice(),
            processing_status="Checks passed: ready for clerk review",
            db_path=self.db_path,
        )
        next_month = make_invoice(
            invoice_number="INV-2027-0105",
            invoice_date="2027-01-05",
            grand_total=17523.0,
        )
        res = duplicate_checker.check_duplicate(next_month, db_path=self.db_path)
        self.assertEqual(res["status"], duplicate_checker.STATUS_NO_DUPLICATE)

    def test_possible_duplicate_missing_or_unclear_invoice_number(self) -> None:
        saved = database.save_invoice_record(
            make_invoice(),
            processing_status="Checks passed: ready for clerk review",
            db_path=self.db_path,
        )
        unclear = make_invoice(invoice_number=None)
        res = duplicate_checker.check_duplicate(unclear, db_path=self.db_path)
        self.assertEqual(res["status"], duplicate_checker.STATUS_POSSIBLE_DUPLICATE)
        self.assertFalse(res["is_duplicate"])
        self.assertTrue(res["requires_clerk_block"])
        self.assertEqual(res["matches"][0]["record"]["record_id"], saved["record_id"])
        self.assertEqual(res["matches"][0]["confidence"], "Medium")

    def test_possible_duplicate_fuzzy_ocr_typo_in_invoice_number(self) -> None:
        database.save_invoice_record(
            make_invoice(),
            processing_status="Checks passed: ready for clerk review",
            db_path=self.db_path,
        )
        ocr_typo = make_invoice(invoice_number="INV-2026-04I2")  # 'I' instead of '1'
        res = duplicate_checker.check_duplicate(ocr_typo, db_path=self.db_path)
        self.assertEqual(res["status"], duplicate_checker.STATUS_POSSIBLE_DUPLICATE)
        self.assertTrue(res["requires_clerk_block"])
        self.assertIn("OCR", res["matches"][0]["reason"])

    def test_possible_duplicate_same_invoice_date_amount_different_vendor_ocr(self) -> None:
        database.save_invoice_record(
            make_invoice(),
            processing_status="Checks passed: ready for clerk review",
            db_path=self.db_path,
        )
        vendor_ocr = make_invoice(vendor_name="C1vicRoad lnfrastructure Pvt Ltd")
        res = duplicate_checker.check_duplicate(vendor_ocr, db_path=self.db_path)
        self.assertEqual(res["status"], duplicate_checker.STATUS_POSSIBLE_DUPLICATE)
        self.assertTrue(res["requires_clerk_block"])


if __name__ == "__main__":
    unittest.main()
