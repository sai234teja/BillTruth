import shutil
import tempfile
import unittest
from pathlib import Path

from calculator import compare_bills
from comparison_service import (
    FIRST_BILL_MESSAGE,
    compare_saved_bill_safe,
    detect_soft_duplicates,
)
from database import (
    DATABASE_PATH,
    DuplicateBillError,
    create_customer,
    create_service_connection,
    initialize_database,
    save_bill,
)
from schemas import BillComparisonRequest, ElectricityBill


class Ux5ComparisonWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.test_db = Path(self.tmpdir.name) / "test_ux5.db"
        shutil.copy2(DATABASE_PATH, self.test_db)
        initialize_database(self.test_db)

        self.c1 = create_customer("Ravi", db_path=self.test_db)
        self.c2 = create_customer("Sita", db_path=self.test_db)
        self.c1_home = create_service_connection(
            self.c1["id"], "Home", provider="TGSPDCL",
            service_connection_number="H-101", db_path=self.test_db,
        )
        self.c1_shop = create_service_connection(
            self.c1["id"], "Shop", provider="TGSPDCL",
            service_connection_number="S-202", db_path=self.test_db,
        )
        self.c2_home = create_service_connection(
            self.c2["id"], "Flat", provider="TGNPDCL",
            service_connection_number="F-303", db_path=self.test_db,
        )

    def tearDown(self):
        self.tmpdir.cleanup()

    def test_first_bill_saved_with_no_comparison(self):
        b1 = save_bill(
            extracted_fields={"total_units": 120, "bill_amount": 500, "billing_days": 30},
            filename="jan.pdf",
            customer_id=self.c1["id"],
            service_connection_id=self.c1_home["id"],
            billing_period_start="2026-01-01",
            billing_period_end="2026-01-31",
            db_path=self.test_db,
        )
        res = compare_saved_bill_safe(b1["id"], db_path=self.test_db)
        self.assertEqual(res["comparison_status"], "first_bill")
        self.assertFalse(res["comparison_available"])
        self.assertEqual(res["message"], FIRST_BILL_MESSAGE)
        self.assertIsNone(res["comparison"])
        self.assertIsNone(res["previous_bill"])

    def test_second_bill_compares_with_correct_previous_and_meter_delta(self):
        b1 = save_bill(
            extracted_fields={
                "total_units": 100,
                "bill_amount": 400,
                "billing_days": 30,
                "meter_reading_start": 1000,
                "meter_reading_end": 1100,
                "provider": "TGSPDCL",
            },
            filename="jan.pdf",
            customer_id=self.c1["id"],
            service_connection_id=self.c1_home["id"],
            billing_period_start="2026-01-01",
            billing_period_end="2026-01-31",
            db_path=self.test_db,
        )
        b2 = save_bill(
            extracted_fields={
                "total_units": 150,
                "bill_amount": 600,
                "billing_days": 28,
                "meter_reading_start": 1100,
                "meter_reading_end": 1250,
                "provider": "TGSPDCL",
            },
            filename="feb.pdf",
            customer_id=self.c1["id"],
            service_connection_id=self.c1_home["id"],
            billing_period_start="2026-02-01",
            billing_period_end="2026-02-28",
            db_path=self.test_db,
        )
        res = compare_saved_bill_safe(b2["id"], db_path=self.test_db)
        self.assertEqual(res["comparison_status"], "compared")
        self.assertTrue(res["comparison_available"])
        self.assertEqual(res["previous_bill"]["id"], b1["id"])
        comp = res["comparison"]
        self.assertEqual(comp["total_units_change"], 50)
        self.assertEqual(comp["total_units_change_percent"], 50.0)
        self.assertEqual(comp["bill_amount_change"], 200)
        self.assertEqual(comp["bill_amount_change_percent"], 50.0)
        self.assertEqual(comp["billing_days_change"], -2)
        self.assertEqual(comp["previous_meter_delta"], 100)
        self.assertEqual(comp["current_meter_delta"], 150)
        self.assertEqual(comp["meter_delta_change"], 50)
        self.assertEqual(comp["previous_billing_period"], "2026-01-01 to 2026-01-31")
        self.assertEqual(comp["current_billing_period"], "2026-02-01 to 2026-02-28")

    def test_out_of_order_uploads_compare_by_billing_date(self):
        b_mar = save_bill(
            extracted_fields={"total_units": 200, "bill_amount": 900},
            filename="mar.pdf",
            customer_id=self.c1["id"],
            service_connection_id=self.c1_home["id"],
            billing_period_start="2026-03-01",
            billing_period_end="2026-03-31",
            db_path=self.test_db,
        )
        b_jan = save_bill(
            extracted_fields={"total_units": 100, "bill_amount": 400},
            filename="jan.pdf",
            customer_id=self.c1["id"],
            service_connection_id=self.c1_home["id"],
            billing_period_start="2026-01-01",
            billing_period_end="2026-01-31",
            db_path=self.test_db,
        )
        b_feb = save_bill(
            extracted_fields={"total_units": 140, "bill_amount": 600},
            filename="feb.pdf",
            customer_id=self.c1["id"],
            service_connection_id=self.c1_home["id"],
            billing_period_start="2026-02-01",
            billing_period_end="2026-02-28",
            db_path=self.test_db,
        )

        # Feb MUST compare against Jan (even though Mar has an earlier id!)
        res_feb = compare_saved_bill_safe(b_feb["id"], db_path=self.test_db)
        self.assertEqual(res_feb["previous_bill"]["id"], b_jan["id"])

        # Mar MUST compare against Feb (most recent strictly earlier date)
        res_mar = compare_saved_bill_safe(b_mar["id"], db_path=self.test_db)
        self.assertEqual(res_mar["previous_bill"]["id"], b_feb["id"])

    def test_missing_billing_dates_never_guess(self):
        b1 = save_bill(
            extracted_fields={"total_units": 100, "bill_amount": 400},
            filename="undated1.pdf",
            customer_id=self.c1["id"],
            service_connection_id=self.c1_home["id"],
            db_path=self.test_db,
        )
        b2 = save_bill(
            extracted_fields={"total_units": 150, "bill_amount": 600},
            filename="undated2.pdf",
            customer_id=self.c1["id"],
            service_connection_id=self.c1_home["id"],
            db_path=self.test_db,
        )
        res = compare_saved_bill_safe(b2["id"], db_path=self.test_db)
        self.assertEqual(res["comparison_status"], "uncertain_order")
        self.assertFalse(res["comparison_available"])
        self.assertEqual([c["id"] for c in res["candidate_bills"]], [b1["id"]])

        # Explicit user selection works cleanly
        manual = compare_saved_bill_safe(
            b2["id"], previous_bill_id=b1["id"], db_path=self.test_db
        )
        self.assertEqual(manual["comparison_status"], "compared")
        self.assertTrue(manual["comparison_available"])
        self.assertEqual(manual["previous_bill"]["id"], b1["id"])

    def test_self_comparison_and_cross_connection_rejected(self):
        b_home = save_bill(
            extracted_fields={"total_units": 100, "bill_amount": 400},
            filename="home.pdf",
            customer_id=self.c1["id"],
            service_connection_id=self.c1_home["id"],
            billing_period_start="2026-01-01",
            billing_period_end="2026-01-31",
            db_path=self.test_db,
        )
        b_home2 = save_bill(
            extracted_fields={"total_units": 120, "bill_amount": 500},
            filename="home2.pdf",
            customer_id=self.c1["id"],
            service_connection_id=self.c1_home["id"],
            billing_period_start="2026-02-01",
            billing_period_end="2026-02-28",
            db_path=self.test_db,
        )
        b_shop = save_bill(
            extracted_fields={"total_units": 600, "bill_amount": 4800},
            filename="shop.pdf",
            customer_id=self.c1["id"],
            service_connection_id=self.c1_shop["id"],
            billing_period_start="2026-01-01",
            billing_period_end="2026-01-31",
            db_path=self.test_db,
        )

        # Self-compare blocked
        self_res = compare_saved_bill_safe(
            b_home2["id"], previous_bill_id=b_home2["id"], db_path=self.test_db
        )
        self.assertEqual(self_res["comparison_status"], "invalid_selection")
        self.assertFalse(self_res["comparison_available"])

        # Cross-connection explicit compare blocked
        cross_res = compare_saved_bill_safe(
            b_home2["id"], previous_bill_id=b_shop["id"], db_path=self.test_db
        )
        self.assertEqual(cross_res["comparison_status"], "invalid_selection")
        self.assertFalse(cross_res["comparison_available"])

    def test_duplicate_overlap_and_revised_bill_handling(self):
        save_bill(
            extracted_fields={"bill_id": "INV-001", "total_units": 100, "bill_amount": 400},
            filename="jan.pdf",
            extraction_job_id="job-jan-1",
            customer_id=self.c1["id"],
            service_connection_id=self.c1_home["id"],
            billing_period_start="2026-01-01",
            billing_period_end="2026-01-31",
            db_path=self.test_db,
        )

        # Hard duplicate by extraction_job_id blocked
        with self.assertRaises(DuplicateBillError):
            save_bill(
                extracted_fields={"bill_id": "INV-001", "total_units": 100, "bill_amount": 400},
                filename="jan.pdf",
                extraction_job_id="job-jan-1",
                customer_id=self.c1["id"],
                service_connection_id=self.c1_home["id"],
                db_path=self.test_db,
            )

        # Soft duplicate detected by same bill_id and overlapping period
        dupes = detect_soft_duplicates(
            customer_id=self.c1["id"],
            service_connection_id=self.c1_home["id"],
            bill_id="inv-001",
            billing_period_start="2026-01-15",
            billing_period_end="2026-02-05",
            db_path=self.test_db,
        )
        self.assertEqual(len(dupes), 1)
        self.assertEqual(
            set(dupes[0]["reasons"]),
            {"same_bill_id", "overlapping_billing_period"},
        )

        # Revised bill with new job ID saves cleanly when allowed & flags overlap on compare
        b_rev = save_bill(
            extracted_fields={"bill_id": "INV-001-REV", "total_units": 110, "bill_amount": 450},
            filename="jan_revised.pdf",
            extraction_job_id="job-jan-rev",
            customer_id=self.c1["id"],
            service_connection_id=self.c1_home["id"],
            billing_period_start="2026-01-01",
            billing_period_end="2026-01-31",
            db_path=self.test_db,
        )
        overlap_res = compare_saved_bill_safe(b_rev["id"], db_path=self.test_db)
        self.assertEqual(overlap_res["comparison_status"], "overlap_detected")
        self.assertFalse(overlap_res["comparison_available"])

        # Same bill_id on DIFFERENT connection is NOT a duplicate
        other_dupes = detect_soft_duplicates(
            customer_id=self.c2["id"],
            service_connection_id=self.c2_home["id"],
            bill_id="INV-001",
            billing_period_start="2026-01-01",
            billing_period_end="2026-01-31",
            db_path=self.test_db,
        )
        self.assertEqual(other_dupes, [])

    def test_zero_previous_amount_and_null_vs_zero(self):
        comp = compare_bills(
            BillComparisonRequest(
                previous_bill=ElectricityBill(total_units=0, bill_amount=0, billing_days=30),
                current_bill=ElectricityBill(total_units=120, bill_amount=500, billing_days=30),
            )
        )
        self.assertEqual(comp.total_units_change, 120)
        self.assertIsNone(comp.total_units_change_percent)
        self.assertEqual(comp.bill_amount_change, 500)
        self.assertIsNone(comp.bill_amount_change_percent)
        self.assertIn("ZERO_PREVIOUS_AMOUNT_PERCENT_UNAVAILABLE", comp.verification_flags)
        self.assertIn("ZERO_PREVIOUS_UNITS_PERCENT_UNAVAILABLE", comp.verification_flags)

        comp_null = compare_bills(
            BillComparisonRequest(
                previous_bill=ElectricityBill(total_units=None, bill_amount=None),
                current_bill=ElectricityBill(total_units=0, bill_amount=0),
            )
        )
        self.assertIsNone(comp_null.total_units_change)
        self.assertIsNone(comp_null.bill_amount_change)
        self.assertIn("UNITS_DATA_MISSING", comp_null.verification_flags)
        self.assertIn("BILL_AMOUNT_DATA_MISSING", comp_null.verification_flags)


if __name__ == "__main__":
    unittest.main()
