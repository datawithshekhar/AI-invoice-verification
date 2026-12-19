"""Additional automated unit tests for calculations, missing fields, and duplicates.

Complements tests/test_validator.py and tests/test_duplicate_checker.py.

Run all tests with:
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
import validator


def _check_status(result: dict, check_id: str) -> str:
    for chk in result["checks"]:
        if chk["id"] == check_id:
            return chk["status"]
    raise AssertionError(f"Missing check id: {check_id}")


class TestCalculationsEdgeCases(unittest.TestCase):
    def test_floating_point_precision_passes(self) -> None:
        invoice = {
            "vendor_name": "Civic Supplies Pvt. Ltd.",
            "vendor_address": "10 Main Rd, Pune",
            "invoice_number": "INV-FP-01",
            "invoice_date": "2026-12-01",
            "due_date": "2026-12-31",
            "currency": "INR",
            "line_items": [
                {"description": "Item A", "quantity": 1, "unit_price": 0.10, "amount": 0.10},
                {"description": "Item B", "quantity": 1, "unit_price": 0.20, "amount": 0.20},
            ],
            "subtotal": 0.30,
            "tax": 0.05,
            "grand_total": 0.35,
        }
        res = validator.validate_invoice(invoice)
        self.assertEqual(res["overall"], validator.STATUS_CHECKS_PASSED)
        self.assertFalse(res["auto_approved"])

    def test_fractional_quantity_and_tolerance_boundary(self) -> None:
        # 2.5 * 333.33 = 833.325 -> rounded 833.33 (within 0.01 tolerance)
        invoice = {
            "vendor_name": "Metro Fuel Co.",
            "vendor_address": "NH-44 Depot, Bengaluru",
            "invoice_number": "INV-FRAC-09",
            "invoice_date": "2026-12-02",
            "due_date": "2027-01-01",
            "currency": "INR",
            "line_items": [
                {"description": "Diesel (Litres)", "quantity": 2.5, "unit_price": 333.33, "amount": 833.33},
            ],
            "subtotal": 833.33,
            "tax": 0.0,
            "grand_total": 833.33,
        }
        res = validator.validate_invoice(invoice)
        self.assertEqual(_check_status(res, "line_items_math"), "PASS")

        # 0.05 error exceeds 0.01 tolerance -> Potential discrepancy
        invoice["line_items"][0]["amount"] = 833.38
        invoice["subtotal"] = 833.38
        invoice["grand_total"] = 833.38
        res_bad = validator.validate_invoice(invoice)
        self.assertEqual(_check_status(res_bad, "line_items_math"), "FAIL")
        self.assertEqual(res_bad["overall"], validator.STATUS_DISCREPANCY)

    def test_eight_line_item_municipal_gst_calculation(self) -> None:
        items = [
            {"description": "LED Streetlight Fixture 60W", "quantity": 20, "unit_price": 1850.0, "amount": 37000.0},
            {"description": "Galvanized Mounting Bracket", "quantity": 20, "unit_price": 420.0, "amount": 8400.0},
            {"description": "Weatherproof Junction Box", "quantity": 15, "unit_price": 310.0, "amount": 4650.0},
            {"description": "Armoured Copper Cable (m)", "quantity": 100, "unit_price": 95.0, "amount": 9500.0},
            {"description": "MCB Control Switch 32A", "quantity": 12, "unit_price": 650.0, "amount": 7800.0},
            {"description": "Installation Crew Labor", "quantity": 6, "unit_price": 2200.0, "amount": 13200.0},
            {"description": "Hydraulic Lift Rental", "quantity": 3, "unit_price": 4500.0, "amount": 13500.0},
            {"description": "Safety Cones & Barricade Tape", "quantity": 4, "unit_price": 750.0, "amount": 3000.0},
        ]
        invoice = {
            "vendor_name": "BrightCity Electricals Pvt. Ltd.",
            "vendor_address": "18 Industrial Estate, Bengaluru 560058",
            "invoice_number": "INV-2026-0891",
            "invoice_date": "2026-12-12",
            "due_date": "2027-01-11",
            "currency": "INR",
            "line_items": items,
            "subtotal": 97050.0,
            "tax": 17469.0,
            "grand_total": 114519.0,
        }
        res = validator.validate_invoice(invoice)
        self.assertEqual(res["overall"], validator.STATUS_CHECKS_PASSED)
        self.assertEqual(res["computed_subtotal"], 97050.0)

    def test_negative_quantity_triggers_warning(self) -> None:
        invoice = {
            "vendor_name": "BrightCity Electricals Pvt. Ltd.",
            "vendor_address": "18 Industrial Estate, Bengaluru 560058",
            "invoice_number": "INV-NEG-01",
            "invoice_date": "2026-12-12",
            "due_date": "2027-01-11",
            "currency": "INR",
            "line_items": [
                {"description": "Credit adjustment", "quantity": -1, "unit_price": 500.0, "amount": -500.0},
            ],
            "subtotal": -500.0,
            "tax": 0.0,
            "grand_total": -500.0,
        }
        res = validator.validate_invoice(invoice)
        self.assertEqual(_check_status(res, "line_items_math"), "WARN")
        self.assertEqual(res["overall"], validator.STATUS_NEEDS_REVIEW)


class TestMissingFieldsEdgeCases(unittest.TestCase):
    def test_completely_empty_invoice_returns_needs_review_with_reasons(self) -> None:
        res = validator.validate_invoice({})
        self.assertEqual(res["overall"], validator.STATUS_NEEDS_REVIEW)
        self.assertFalse(res["auto_approved"])
        self.assertEqual(_check_status(res, "vendor_info"), "WARN")
        self.assertEqual(_check_status(res, "invoice_number"), "WARN")
        self.assertEqual(_check_status(res, "invoice_date_present"), "WARN")
        self.assertEqual(_check_status(res, "line_items_complete"), "WARN")
        self.assertEqual(_check_status(res, "subtotal_check"), "WARN")
        self.assertEqual(_check_status(res, "grand_total_check"), "WARN")
        self.assertEqual(_check_status(res, "currency_present"), "WARN")
        self.assertGreaterEqual(len(res["warnings"]), 6)

    def test_missing_subtotal_tax_currency_still_detects_line_math_error(self) -> None:
        invoice = {
            "vendor_name": "MetroWater Testing Services",
            "vendor_address": None,
            "invoice_number": None,
            "invoice_date": "2026-12-14",
            "due_date": None,
            "currency": None,
            "line_items": [
                {"description": "Lab Test", "quantity": 2, "unit_price": 1250.0, "amount": 2600.0},  # wrong!
            ],
            "subtotal": None,
            "tax": None,
            "grand_total": 2600.0,
        }
        res = validator.validate_invoice(invoice)
        self.assertEqual(res["overall"], validator.STATUS_DISCREPANCY)
        self.assertEqual(_check_status(res, "line_items_math"), "FAIL")
        self.assertEqual(_check_status(res, "invoice_number"), "WARN")
        self.assertEqual(_check_status(res, "currency_present"), "WARN")


class TestDuplicateDetectionEdgeCases(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmpdir.name) / "edge_dup.db"
        database.init_db(self.db_path)

    def tearDown(self) -> None:
        self._tmpdir.cleanup()

    def test_same_vendor_different_invoice_different_currency_not_duplicate(self) -> None:
        database.save_invoice_record(
            {
                "vendor_name": "CivicRoad Infrastructure Pvt. Ltd.",
                "invoice_number": "INV-100",
                "invoice_date": "2026-12-05",
                "grand_total": 5000.0,
                "currency": "INR",
            },
            processing_status=validator.STATUS_CHECKS_PASSED,
            db_path=self.db_path,
        )
        incoming = {
            "vendor_name": "CivicRoad Infrastructure Pvt. Ltd.",
            "invoice_number": "INV-101",
            "invoice_date": "2026-12-05",
            "grand_total": 5000.0,
            "currency": "USD",
        }
        res = duplicate_checker.check_duplicate(incoming, db_path=self.db_path)
        self.assertEqual(res["status"], duplicate_checker.STATUS_NO_DUPLICATE)

    def test_unclear_question_mark_invoice_number_triggers_possible_duplicate(self) -> None:
        database.save_invoice_record(
            {
                "vendor_name": "GreenPark Landscaping Services",
                "invoice_number": "GP-2026-771",
                "invoice_date": "2026-12-10",
                "grand_total": 4200.0,
                "currency": "INR",
            },
            processing_status=validator.STATUS_CHECKS_PASSED,
            db_path=self.db_path,
        )
        incoming = {
            "vendor_name": "GreenPark Landscaping Services Pvt. Ltd.",
            "invoice_number": "GP-2026-???",
            "invoice_date": "2026-12-10",
            "grand_total": 4200.0,
            "currency": "INR",
        }
        res = duplicate_checker.check_duplicate(incoming, db_path=self.db_path)
        self.assertEqual(res["status"], duplicate_checker.STATUS_POSSIBLE_DUPLICATE)
        self.assertTrue(res["requires_clerk_block"])


if __name__ == "__main__":
    unittest.main()
