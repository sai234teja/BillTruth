import shutil
import tempfile
import unittest
from pathlib import Path

from analytics import get_monthly_analytics
from database import (
    DATABASE_PATH,
    AssociationMismatchError,
    create_customer,
    create_service_connection,
    initialize_database,
    save_bill,
)


class Ux7MonthlyAnalyticsTests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.test_db = Path(self.tmpdir.name) / "test_ux7.db"
        shutil.copy2(DATABASE_PATH, self.test_db)
        initialize_database(self.test_db)

        self.c1 = create_customer("Ravi", db_path=self.test_db)
        self.c2 = create_customer("Sita", db_path=self.test_db)
        self.c1_home = create_service_connection(
            self.c1["id"], "Home", provider="TGSPDCL",
            service_connection_number="H-100", db_path=self.test_db,
        )
        self.c1_shop = create_service_connection(
            self.c1["id"], "Shop", provider="TGSPDCL",
            service_connection_number="S-200", db_path=self.test_db,
        )
        self.c2_home = create_service_connection(
            self.c2["id"], "Flat", provider="TGNPDCL",
            service_connection_number="F-300", db_path=self.test_db,
        )

    def tearDown(self):
        self.tmpdir.cleanup()

    def test_complete_periods_mom_high_low_trends_and_genuine_zero(self):
        # Jan: genuine zero bill (₹0, 0 units)
        save_bill(
            {"total_units": 0, "bill_amount": 0, "billing_days": 31},
            "jan.pdf", customer_id=self.c1["id"], service_connection_id=self.c1_home["id"],
            billing_period_start="2026-01-01", billing_period_end="2026-01-31",
            db_path=self.test_db,
        )
        # Feb: 100 units, ₹400
        save_bill(
            {"total_units": 100, "bill_amount": 400, "billing_days": 28},
            "feb.pdf", customer_id=self.c1["id"], service_connection_id=self.c1_home["id"],
            billing_period_start="2026-02-01", billing_period_end="2026-02-28",
            db_path=self.test_db,
        )
        # Mar: 150 units, ₹650 (missing billing_days -> daily_avg must be None)
        save_bill(
            {"total_units": 150, "bill_amount": 650, "billing_days": None},
            "mar.pdf", customer_id=self.c1["id"], service_connection_id=self.c1_home["id"],
            billing_period_start="2026-03-01", billing_period_end="2026-03-31",
            db_path=self.test_db,
        )

        res = get_monthly_analytics(self.c1["id"], self.c1_home["id"], db_path=self.test_db)
        self.assertEqual(res["selected_year"], 2026)
        self.assertEqual(res["data_completeness"], "partial_year")
        self.assertTrue(res["yearly_summary"]["totals_reliable"])
        self.assertTrue(res["yearly_summary"]["is_partial_year"])
        self.assertEqual(res["yearly_summary"]["months_with_data"], 3)
        self.assertEqual(res["yearly_summary"]["months_missing"], 9)

        # Separate complete totals
        comp = res["yearly_summary"]["complete_period_totals"]
        self.assertEqual(comp["total_units"], 250)
        self.assertEqual(comp["total_bill_amount"], 1050)
        self.assertEqual(res["yearly_summary"]["incomplete_period_totals"]["months_with_data"], 0)

        # Jan (genuine zero) preserved
        jan = res["months"][0]
        self.assertTrue(jan["has_bill"])
        self.assertEqual(jan["total_units"], 0)
        self.assertEqual(jan["bill_amount"], 0)
        self.assertEqual(jan["daily_avg_units"], 0.0)

        # Feb MoM vs Jan (previous = 0 -> percent MUST be None!)
        feb = res["months"][1]
        self.assertEqual(feb["mom_units_change"], 100)
        self.assertIsNone(feb["mom_units_change_percent"])
        self.assertEqual(feb["mom_amount_change"], 400)
        self.assertIsNone(feb["mom_amount_change_percent"])

        # Mar daily_avg suppressed when billing_days is None; MoM vs Feb valid
        mar = res["months"][2]
        self.assertIsNone(mar["daily_avg_units"])
        self.assertEqual(mar["mom_units_change"], 50)
        self.assertEqual(mar["mom_units_change_percent"], 50.0)

        # Missing month (Apr) stays null (never 0)
        apr = res["months"][3]
        self.assertFalse(apr["has_bill"])
        self.assertIsNone(apr["total_units"])
        self.assertIsNone(apr["bill_amount"])

        # High / low & trends
        self.assertEqual(res["yearly_summary"]["highest_consumption_month"]["label"], "Mar")
        self.assertEqual(res["yearly_summary"]["lowest_consumption_month"]["label"], "Jan")
        self.assertEqual(res["yearly_summary"]["lowest_consumption_month"]["value"], 0)
        self.assertTrue(res["trends"]["available"])
        self.assertEqual(res["trends"]["units_direction"], "increasing")
        self.assertEqual(res["trends"]["amount_direction"], "increasing")

    def test_bill_date_only_and_undated_excluded_from_charts(self):
        # Bill-date-only record
        save_bill(
            {"total_units": 120, "bill_amount": 500},
            "bill_date_only.pdf", customer_id=self.c1["id"], service_connection_id=self.c1_home["id"],
            bill_date="2026-04-05", db_path=self.test_db,
        )
        # Completely undated record
        save_bill(
            {"total_units": 140, "bill_amount": 600},
            "undated.pdf", customer_id=self.c1["id"], service_connection_id=self.c1_home["id"],
            db_path=self.test_db,
        )

        res = get_monthly_analytics(self.c1["id"], self.c1_home["id"], db_path=self.test_db)
        self.assertEqual(res["data_completeness"], "insufficient_dates")
        self.assertIsNone(res["selected_year"])
        self.assertEqual(res["dated_bills_count"], 0)
        self.assertEqual(res["bill_date_only_count"], 1)
        self.assertEqual(res["undated_bills_count"], 1)
        self.assertFalse(res["trends"]["available"])

    def test_partial_period_separation_and_uncertainty(self):
        # Isolated partial period (end only) in Jan
        save_bill(
            {"total_units": 110, "bill_amount": 450},
            "jan_end_only.pdf", customer_id=self.c1["id"], service_connection_id=self.c1_home["id"],
            billing_period_end="2026-01-31", db_path=self.test_db,
        )
        # Distant complete period in Jun (not adjacent -> no overlap!)
        save_bill(
            {"total_units": 200, "bill_amount": 900, "billing_days": 30},
            "jun_complete.pdf", customer_id=self.c1["id"], service_connection_id=self.c1_home["id"],
            billing_period_start="2026-06-01", billing_period_end="2026-06-30",
            db_path=self.test_db,
        )
        res = get_monthly_analytics(self.c1["id"], self.c1_home["id"], db_path=self.test_db)
        self.assertTrue(res["yearly_summary"]["totals_reliable"])
        # Reported SEPARATELY — complete != incomplete!
        self.assertEqual(res["yearly_summary"]["complete_period_totals"]["total_units"], 200)
        self.assertEqual(res["yearly_summary"]["incomplete_period_totals"]["total_units"], 110)

        # Now add an ADJACENT bill in Feb -> partial Jan + Feb MUST trigger possible_overlap!
        save_bill(
            {"total_units": 130, "bill_amount": 550},
            "feb_complete.pdf", customer_id=self.c1["id"], service_connection_id=self.c1_home["id"],
            billing_period_start="2026-02-01", billing_period_end="2026-02-28",
            db_path=self.test_db,
        )
        res2 = get_monthly_analytics(self.c1["id"], self.c1_home["id"], db_path=self.test_db)
        self.assertFalse(res2["yearly_summary"]["totals_reliable"])
        self.assertTrue(any(o["overlap_type"] == "possible_overlap" for o in res2["global_overlaps"]))
        self.assertIsNone(res2["yearly_summary"]["complete_period_totals"]["total_units"])

    def test_cross_month_and_cross_year_overlap_marks_both_years_unreliable(self):
        b1 = save_bill(
            {"total_units": 150, "bill_amount": 600},
            "dec_jan.pdf", customer_id=self.c1["id"], service_connection_id=self.c1_home["id"],
            billing_period_start="2025-12-15", billing_period_end="2026-01-15",
            db_path=self.test_db,
        )
        b2 = save_bill(
            {"total_units": 180, "bill_amount": 750},
            "jan_feb.pdf", customer_id=self.c1["id"], service_connection_id=self.c1_home["id"],
            billing_period_start="2026-01-05", billing_period_end="2026-02-05",
            db_path=self.test_db,
        )

        # Check year 2026
        res_2026 = get_monthly_analytics(
            self.c1["id"], self.c1_home["id"], year=2026, db_path=self.test_db
        )
        self.assertEqual(sorted(res_2026["unreliable_years"]), [2025, 2026])
        self.assertFalse(res_2026["yearly_summary"]["totals_reliable"])
        self.assertEqual(res_2026["overlapping_bill_ids"], sorted([b1["id"], b2["id"]]))
        self.assertIsNone(res_2026["yearly_summary"]["complete_period_totals"]["total_units"])

        # Check year 2025 — MUST ALSO be unreliable!
        res_2025 = get_monthly_analytics(
            self.c1["id"], self.c1_home["id"], year=2025, db_path=self.test_db
        )
        self.assertFalse(res_2025["yearly_summary"]["totals_reliable"])

    def test_superseded_bill_excluded_and_isolation_enforced(self):
        orig = save_bill(
            {"bill_id": "M-1", "total_units": 200, "bill_amount": 900},
            "jan_orig.pdf", customer_id=self.c1["id"], service_connection_id=self.c1_home["id"],
            billing_period_start="2026-01-01", billing_period_end="2026-01-31",
            db_path=self.test_db,
        )
        save_bill(
            {"bill_id": "M-1-REV", "total_units": 160, "bill_amount": 700},
            "jan_rev.pdf", customer_id=self.c1["id"], service_connection_id=self.c1_home["id"],
            billing_period_start="2026-01-01", billing_period_end="2026-01-31",
            supersedes_bill_id=orig["id"], revision_reason="Corrected",
            db_path=self.test_db,
        )
        # Other connection has overlapping dates -> must NOT affect c1_home!
        save_bill(
            {"bill_id": "SHOP-1", "total_units": 900, "bill_amount": 7500},
            "shop_jan.pdf", customer_id=self.c1["id"], service_connection_id=self.c1_shop["id"],
            billing_period_start="2026-01-01", billing_period_end="2026-01-31",
            db_path=self.test_db,
        )

        res = get_monthly_analytics(self.c1["id"], self.c1_home["id"], db_path=self.test_db)
        self.assertEqual(res["excluded_superseded_count"], 1)
        self.assertTrue(res["yearly_summary"]["totals_reliable"])
        self.assertEqual(res["global_overlaps"], [])
        self.assertEqual(res["yearly_summary"]["complete_period_totals"]["total_units"], 160)
        self.assertEqual(res["yearly_summary"]["complete_period_totals"]["total_bill_amount"], 700)

        # Cross-customer mismatch rejected
        with self.assertRaises(AssociationMismatchError):
            get_monthly_analytics(self.c2["id"], self.c1_home["id"], db_path=self.test_db)

    def test_real_db_sai_house_reports_undated_without_guessing(self):
        # Customer 1 (sai), connection 1 (house) currently has 2 undated bills (6, 7)
        res = get_monthly_analytics(1, 1, db_path=self.test_db)
        self.assertEqual(res["total_active_bills"], 2)
        self.assertEqual(res["dated_bills_count"], 0)
        self.assertEqual(res["undated_bills_count"], 2)
        self.assertEqual(res["data_completeness"], "insufficient_dates")
        self.assertIsNone(res["selected_year"])


if __name__ == "__main__":
    unittest.main()
