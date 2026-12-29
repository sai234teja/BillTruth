import shutil
import tempfile
import unittest
from pathlib import Path

from comparison_service import (
    billing_periods_overlap,
    compare_saved_bill_safe,
    detect_soft_duplicates,
)
from database import (
    DATABASE_PATH,
    AlreadySupersededError,
    AssociationMismatchError,
    EntityNotFoundError,
    create_customer,
    create_service_connection,
    get_all_bills,
    get_bill_by_id,
    get_connection,
    initialize_database,
    save_bill,
)
from document_service import parse_iso_date_str


class Ux6BillingDatesAndRevisionsTests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.test_db = Path(self.tmpdir.name) / "test_ux6.db"
        # Copy pre-UX-6 DB backup to verify Migration 2 cleanly
        backup_dirs = sorted((DATABASE_PATH.parent.parent / "backups").glob("ux6_pre_*"))
        src = (backup_dirs[-1] / "backend" / "billtruth.db") if backup_dirs else DATABASE_PATH
        shutil.copy2(src, self.test_db)

    def tearDown(self):
        self.tmpdir.cleanup()

    def test_migration_002_idempotent_and_preserves_existing_rows(self):
        first = initialize_database(self.test_db)
        self.assertIn(2, first)

        second = initialize_database(self.test_db)
        self.assertEqual(second, [])

        with get_connection(self.test_db) as conn:
            versions = [
                r[0]
                for r in conn.execute(
                    "SELECT version FROM schema_migrations ORDER BY version"
                )
            ]
            rows = {
                r["id"]: dict(r)
                for r in conn.execute("SELECT * FROM bills ORDER BY id")
            }

        self.assertEqual(versions, [1, 2, 3])
        self.assertEqual(sorted(rows.keys()), [3, 4, 5, 6, 7])
        for bill_id, row in rows.items():
            self.assertIsNone(row["supersedes_bill_id"], f"id={bill_id}")
            self.assertEqual(row["is_superseded"], 0, f"id={bill_id}")
            self.assertIsNone(row["revision_reason"], f"id={bill_id}")

    def test_parse_iso_date_str_strict_and_never_infers(self):
        self.assertEqual(parse_iso_date_str("2026-01-31"), "2026-01-31")
        self.assertEqual(parse_iso_date_str("2026-02-28T12:00:00Z"), "2026-02-28")
        self.assertIsNone(parse_iso_date_str(""))
        self.assertIsNone(parse_iso_date_str("   "))
        self.assertIsNone(parse_iso_date_str(None))
        self.assertIsNone(parse_iso_date_str("2026-02-30"))
        self.assertIsNone(parse_iso_date_str("not-a-date"))

    def test_partial_period_overlap_detection(self):
        a = {"billing_period_start": None, "billing_period_end": "2026-01-31"}
        b = {"billing_period_start": "2026-01-01", "billing_period_end": "2026-01-31"}
        c = {"billing_period_start": "2026-02-01", "billing_period_end": "2026-02-28"}
        self.assertTrue(billing_periods_overlap(a, b))
        self.assertFalse(billing_periods_overlap(a, c))

    def test_revised_bill_supersedes_safely_and_preserves_history(self):
        initialize_database(self.test_db)

        cust = create_customer("Suresh", db_path=self.test_db)
        conn_home = create_service_connection(
            cust["id"], "Home", provider="TGSPDCL",
            service_connection_number="H-900", db_path=self.test_db,
        )

        # Previous month (Jan)
        b_jan = save_bill(
            extracted_fields={"bill_id": "JAN-1", "total_units": 100, "bill_amount": 400},
            filename="jan.pdf",
            customer_id=cust["id"],
            service_connection_id=conn_home["id"],
            billing_period_start="2026-01-01",
            billing_period_end="2026-01-31",
            db_path=self.test_db,
        )
        # Original Feb bill
        b_feb_orig = save_bill(
            extracted_fields={"bill_id": "FEB-1", "total_units": 200, "bill_amount": 900},
            filename="feb_orig.pdf",
            customer_id=cust["id"],
            service_connection_id=conn_home["id"],
            billing_period_start="2026-02-01",
            billing_period_end="2026-02-28",
            db_path=self.test_db,
        )

        # Revised Feb bill explicitly superseding original Feb bill
        b_feb_rev = save_bill(
            extracted_fields={"bill_id": "FEB-1-REV", "total_units": 160, "bill_amount": 700},
            filename="feb_revised.pdf",
            customer_id=cust["id"],
            service_connection_id=conn_home["id"],
            billing_period_start="2026-02-01",
            billing_period_end="2026-02-28",
            supersedes_bill_id=b_feb_orig["id"],
            revision_reason="Utility issued corrected meter bill",
            db_path=self.test_db,
        )

        # Original bill preserved verbatim for audit, marked superseded
        orig_after = get_bill_by_id(b_feb_orig["id"], db_path=self.test_db)
        self.assertEqual(orig_after["total_units"], 200)
        self.assertEqual(orig_after["bill_amount"], 900)
        self.assertEqual(orig_after["is_superseded"], 1)

        # Revised bill tracks supersedes_bill_id and revision_reason
        self.assertEqual(b_feb_rev["supersedes_bill_id"], b_feb_orig["id"])
        self.assertEqual(b_feb_rev["is_superseded"], 0)
        self.assertEqual(
            b_feb_rev["revision_reason"], "Utility issued corrected meter bill"
        )

        # Analytics query excludes superseded original (no double-counting!)
        active_bills = get_all_bills(
            customer_id=cust["id"],
            service_connection_id=conn_home["id"],
            include_superseded=False,
            db_path=self.test_db,
        )
        self.assertEqual({b["id"] for b in active_bills}, {b_jan["id"], b_feb_rev["id"]})

        # Full audit history still contains all 3 records
        all_bills = get_all_bills(
            customer_id=cust["id"],
            service_connection_id=conn_home["id"],
            include_superseded=True,
            db_path=self.test_db,
        )
        self.assertEqual(len(all_bills), 3)

        # Revised Feb bill compares cleanly against Jan (NOT superseded Feb original!)
        comp = compare_saved_bill_safe(b_feb_rev["id"], db_path=self.test_db)
        self.assertEqual(comp["comparison_status"], "compared")
        self.assertEqual(comp["previous_bill"]["id"], b_jan["id"])

        # Manual attempt to compare revised bill against its superseded original is blocked
        blocked = compare_saved_bill_safe(
            b_feb_rev["id"],
            previous_bill_id=b_feb_orig["id"],
            db_path=self.test_db,
        )
        self.assertEqual(blocked["comparison_status"], "invalid_selection")
        self.assertFalse(blocked["comparison_available"])

        # Superseded bill is excluded from soft duplicate detection for future bills
        dupes = detect_soft_duplicates(
            customer_id=cust["id"],
            service_connection_id=conn_home["id"],
            bill_id="FEB-1",
            billing_period_start="2026-02-01",
            billing_period_end="2026-02-28",
            db_path=self.test_db,
        )
        self.assertEqual([d["bill"]["id"] for d in dupes], [b_feb_rev["id"]])

    def test_cross_connection_and_legacy_supersede_blocked(self):
        initialize_database(self.test_db)
        c1 = create_customer("A", db_path=self.test_db)
        c2 = create_customer("B", db_path=self.test_db)
        c1_conn = create_service_connection(c1["id"], "Home", db_path=self.test_db)
        c2_conn = create_service_connection(c2["id"], "Home", db_path=self.test_db)

        b_c2 = save_bill(
            extracted_fields={"total_units": 100, "bill_amount": 400},
            filename="c2.pdf",
            customer_id=c2["id"],
            service_connection_id=c2_conn["id"],
            db_path=self.test_db,
        )

        # Cross-connection supersede rejected
        with self.assertRaises(AssociationMismatchError):
            save_bill(
                extracted_fields={"total_units": 110, "bill_amount": 450},
                filename="cross.pdf",
                customer_id=c1["id"],
                service_connection_id=c1_conn["id"],
                supersedes_bill_id=b_c2["id"],
                db_path=self.test_db,
            )

        # Legacy bill supersede rejected
        with self.assertRaises(AssociationMismatchError):
            save_bill(
                extracted_fields={"total_units": 150, "bill_amount": 0},
                filename="legacy_rev.pdf",
                customer_id=c1["id"],
                service_connection_id=c1_conn["id"],
                supersedes_bill_id=4,
                db_path=self.test_db,
            )

        # Verify no revised bill was inserted after failed validations
        self.assertEqual(
            get_all_bills(
                customer_id=c1["id"],
                service_connection_id=c1_conn["id"],
                include_superseded=True,
                db_path=self.test_db,
            ),
            [],
        )

    def test_already_superseded_nonexistent_and_invalid_id_rejected(self):
        initialize_database(self.test_db)
        cust = create_customer("Hardening User", db_path=self.test_db)
        conn = create_service_connection(cust["id"], "Home", db_path=self.test_db)

        orig = save_bill(
            extracted_fields={"bill_id": "H-1", "total_units": 100, "bill_amount": 400},
            filename="orig.pdf",
            customer_id=cust["id"],
            service_connection_id=conn["id"],
            db_path=self.test_db,
        )
        # First revision succeeds
        save_bill(
            extracted_fields={"bill_id": "H-1-REV1", "total_units": 110, "bill_amount": 450},
            filename="rev1.pdf",
            customer_id=cust["id"],
            service_connection_id=conn["id"],
            supersedes_bill_id=orig["id"],
            db_path=self.test_db,
        )

        count_before = len(
            get_all_bills(
                customer_id=cust["id"],
                service_connection_id=conn["id"],
                include_superseded=True,
                db_path=self.test_db,
            )
        )
        self.assertEqual(count_before, 2)

        # Re-superseding an already-superseded bill MUST fail atomically
        with self.assertRaises(AlreadySupersededError):
            save_bill(
                extracted_fields={"bill_id": "H-1-REV2", "total_units": 120, "bill_amount": 500},
                filename="rev2.pdf",
                customer_id=cust["id"],
                service_connection_id=conn["id"],
                supersedes_bill_id=orig["id"],
                db_path=self.test_db,
            )

        # Nonexistent original bill MUST fail
        with self.assertRaises(EntityNotFoundError):
            save_bill(
                extracted_fields={"bill_id": "H-GHOST", "total_units": 90, "bill_amount": 350},
                filename="ghost.pdf",
                customer_id=cust["id"],
                service_connection_id=conn["id"],
                supersedes_bill_id=999999,
                db_path=self.test_db,
            )

        # Non-positive ID (invalid/self-placeholder) MUST fail
        with self.assertRaises(ValueError):
            save_bill(
                extracted_fields={"bill_id": "H-ZERO", "total_units": 90, "bill_amount": 350},
                filename="zero.pdf",
                customer_id=cust["id"],
                service_connection_id=conn["id"],
                supersedes_bill_id=0,
                db_path=self.test_db,
            )

        # Atomic check: no rows inserted and original remains unchanged
        count_after = len(
            get_all_bills(
                customer_id=cust["id"],
                service_connection_id=conn["id"],
                include_superseded=True,
                db_path=self.test_db,
            )
        )
        self.assertEqual(count_after, count_before)
        orig_after = get_bill_by_id(orig["id"], db_path=self.test_db)
        self.assertEqual(orig_after["is_superseded"], 1)
        self.assertEqual(orig_after["total_units"], 100)
        self.assertEqual(orig_after["bill_amount"], 400)


if __name__ == "__main__":
    unittest.main()
