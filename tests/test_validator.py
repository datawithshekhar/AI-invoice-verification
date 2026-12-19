"""Unit tests for validator.py invoice verification engine.

Run with:
    python -m unittest discover -s tests -v
"""

from __future__ import annotations

import copy
import sys
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import validator


def make_valid_invoice() -> dict:
    """Return a clean, fully balanced INR invoice matching Gemini output schema."""
    return {
        "vendor_name": "CivicRoad Infrastructure Pvt. Ltd.",
        "vendor_address": "420 Municipal Marg, Bengaluru 560001",
        "invoice_number": "INV-2026-0412",
        "invoice_date": "2026-12-05",
        "due_date": "2027-01-04",
        "purchase_order_number": "PO-PW-2026-118",
        "line_items": [
            {
                "description": "Asphalt Patching & Resurfacing",
                "quantity": 12.0,
                "unit_price": 850.0,
                "amount": 10200.0,
            },
            {
                "description": "Traffic Control Crew",
                "quantity": 5.0,
                "unit_price": 620.0,
                "amount": 3100.0,
            },
        ],
        "subtotal": 13300.0,
        "tax": 2394.0,
        "grand_total": 15694.0,
        "currency": "INR",
        "extraction_warnings": [],
    }


def get_check(result: dict, check_id: str) -> dict:
    for check in result["checks"]:
        if check["id"] == check_id:
            return check
    raise AssertionError(f"Check '{check_id}' not found in result.")


class TestValidatorEngine(unittest.TestCase):
    def test_valid_invoice_passes_never_auto_approved(self) -> None:
        result = validator.validate_invoice(make_valid_invoice())
        self.assertEqual(result["overall"], validator.STATUS_CHECKS_PASSED)
        self.assertEqual(result["overall_tone"], "green")
        self.assertFalse(result["auto_approved"])
        self.assertEqual(result["warnings"], [])
        self.assertEqual(result["discrepancies"], [])
        self.assertIn("never automatically approved", result["payment_note"].lower())

    def test_missing_vendor_name_and_address(self) -> None:
        inv = make_valid_invoice()
        inv["vendor_name"] = ""
        res = validator.validate_invoice(inv)
        self.assertEqual(get_check(res, "vendor_info")["status"], "WARN")
        self.assertEqual(res["overall"], validator.STATUS_NEEDS_REVIEW)
        self.assertTrue(any("Vendor name is missing" in w for w in res["warnings"]))

        inv2 = make_valid_invoice()
        inv2["vendor_address"] = None
        res2 = validator.validate_invoice(inv2)
        self.assertEqual(get_check(res2, "vendor_info")["status"], "WARN")
        self.assertIn("vendor address is missing", get_check(res2, "vendor_info")["detail"].lower())

    def test_missing_invoice_number(self) -> None:
        inv = make_valid_invoice()
        inv["invoice_number"] = None
        res = validator.validate_invoice(inv)
        self.assertEqual(get_check(res, "invoice_number")["status"], "WARN")
        self.assertEqual(res["overall"], validator.STATUS_NEEDS_REVIEW)

    def test_missing_invoice_date_and_due_date(self) -> None:
        inv = make_valid_invoice()
        inv["invoice_date"] = None
        inv["due_date"] = ""
        res = validator.validate_invoice(inv)
        self.assertEqual(get_check(res, "invoice_date_present")["status"], "WARN")
        self.assertEqual(get_check(res, "date_validity")["status"], "WARN")
        self.assertEqual(res["overall"], validator.STATUS_NEEDS_REVIEW)

    def test_invalid_date_format_and_date_ordering(self) -> None:
        inv = make_valid_invoice()
        inv["invoice_date"] = "05/12/2026"
        res = validator.validate_invoice(inv)
        self.assertEqual(get_check(res, "invoice_date_present")["status"], "FAIL")
        self.assertEqual(get_check(res, "date_validity")["status"], "FAIL")
        self.assertEqual(res["overall"], validator.STATUS_DISCREPANCY)

        inv2 = make_valid_invoice()
        inv2["invoice_date"] = "2026-12-20"
        inv2["due_date"] = "2026-12-10"
        res2 = validator.validate_invoice(inv2)
        self.assertEqual(get_check(res2, "date_validity")["status"], "FAIL")
        self.assertEqual(res2["overall"], validator.STATUS_DISCREPANCY)

    def test_missing_line_items_and_incomplete_row(self) -> None:
        inv = make_valid_invoice()
        inv["line_items"] = []
        res = validator.validate_invoice(inv)
        self.assertEqual(get_check(res, "line_items_complete")["status"], "WARN")
        self.assertEqual(res["overall"], validator.STATUS_NEEDS_REVIEW)

        inv2 = make_valid_invoice()
        inv2["line_items"][0]["description"] = ""
        inv2["line_items"][0]["unit_price"] = None
        res2 = validator.validate_invoice(inv2)
        chk = get_check(res2, "line_items_complete")
        self.assertEqual(chk["status"], "WARN")
        self.assertIn("description", chk["detail"])
        self.assertIn("unit price", chk["detail"])

    def test_incorrect_line_item_calculation(self) -> None:
        inv = make_valid_invoice()
        inv["line_items"][0]["amount"] = 10500.0  # Should be 10200.0
        res = validator.validate_invoice(inv)
        chk = get_check(res, "line_items_math")
        self.assertEqual(chk["status"], "FAIL")
        self.assertEqual(res["overall"], validator.STATUS_DISCREPANCY)
        self.assertIn("₹10,200.00", chk["detail"])
        self.assertIn("₹10,500.00", chk["detail"])

    def test_subtotal_mismatch_and_documented_rounding(self) -> None:
        inv = make_valid_invoice()
        inv["subtotal"] = 13500.0  # Lines sum to 13300.0
        res = validator.validate_invoice(inv)
        self.assertEqual(get_check(res, "subtotal_check")["status"], "FAIL")
        self.assertEqual(res["overall"], validator.STATUS_DISCREPANCY)

        # Documented rounding adjustment should reconcile subtotal cleanly
        inv_round = make_valid_invoice()
        inv_round["subtotal"] = 13300.40
        inv_round["rounding"] = 0.40
        inv_round["rounding_note"] = "Rounded to nearest 0.10"
        inv_round["grand_total"] = 15694.80  # 13300.40 + 2394.00 + 0.40
        res_round = validator.validate_invoice(inv_round)
        self.assertEqual(get_check(res_round, "subtotal_check")["status"], "PASS")
        self.assertIn("documented rounding", get_check(res_round, "subtotal_check")["detail"].lower())

        # Documented subtotal_adjustment should also reconcile
        inv_adj = make_valid_invoice()
        inv_adj["subtotal_adjustment"] = -300.0
        inv_adj["subtotal"] = 13000.0
        inv_adj["grand_total"] = 15394.0
        res_adj = validator.validate_invoice(inv_adj)
        self.assertEqual(get_check(res_adj, "subtotal_check")["status"], "PASS")

    def test_grand_total_with_other_charges_discount_and_rounding(self) -> None:
        inv = make_valid_invoice()
        inv["other_charges"] = 250.0
        inv["discount"] = 100.0
        inv["rounding"] = 0.50
        inv["grand_total"] = 15844.50  # 13300 + 2394 + 250 + 0.50 - 100
        res = validator.validate_invoice(inv)
        self.assertEqual(get_check(res, "grand_total_check")["status"], "PASS")
        self.assertEqual(res["overall"], validator.STATUS_CHECKS_PASSED)

        # Mismatched grand total triggers Potential discrepancy
        inv_bad = copy.deepcopy(inv)
        inv_bad["grand_total"] = 16000.0
        res_bad = validator.validate_invoice(inv_bad)
        self.assertEqual(get_check(res_bad, "grand_total_check")["status"], "FAIL")
        self.assertEqual(res_bad["overall"], validator.STATUS_DISCREPANCY)

    def test_missing_tax_with_gap_warns_for_review(self) -> None:
        inv = make_valid_invoice()
        inv["tax"] = None
        res = validator.validate_invoice(inv)
        self.assertEqual(get_check(res, "grand_total_check")["status"], "WARN")
        self.assertEqual(res["overall"], validator.STATUS_NEEDS_REVIEW)

    def test_missing_currency_warns(self) -> None:
        inv = make_valid_invoice()
        inv["currency"] = None
        res = validator.validate_invoice(inv)
        chk = get_check(res, "currency_present")
        self.assertEqual(chk["status"], "WARN")
        self.assertIn("INR", chk["detail"])
        self.assertEqual(res["overall"], validator.STATUS_NEEDS_REVIEW)

    def test_uncertain_and_unreadable_fields(self) -> None:
        inv = make_valid_invoice()
        inv["extraction_warnings"] = ["GSTIN character partially blurred in scan."]
        inv["line_items"][0]["description"] = "[unreadable]"
        res = validator.validate_invoice(inv)
        chk = get_check(res, "uncertain_fields")
        self.assertEqual(chk["status"], "WARN")
        self.assertIn("blurred", chk["detail"])
        self.assertIn("[unreadable]", chk["detail"])
        self.assertEqual(res["overall"], validator.STATUS_NEEDS_REVIEW)

    def test_ui_title_case_schema_compatibility(self) -> None:
        ui_invoice = {
            "vendor_name": "CivicRoad Infrastructure Pvt. Ltd.",
            "vendor_address": "420 Municipal Marg, Bengaluru",
            "invoice_number": "INV-2026-0500",
            "invoice_date": date(2026, 12, 1),
            "due_date": date(2026, 12, 31),
            "currency": "INR",
            "line_items": [
                {"Description": "Street Light Repair", "Quantity": 4.0, "Unit Price": 500.0, "Amount": 2000.0}
            ],
            "reported_subtotal": 2000.0,
            "reported_tax": 360.0,
            "reported_total": 2360.0,
        }
        res = validator.validate_invoice(ui_invoice)
        self.assertEqual(res["overall"], validator.STATUS_CHECKS_PASSED)
        self.assertFalse(res["auto_approved"])


if __name__ == "__main__":
    unittest.main()
