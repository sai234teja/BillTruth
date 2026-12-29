import shutil
import tempfile
import unittest
from pathlib import Path

from analytics import get_monthly_analytics
from database import (
    DATABASE_PATH,
    AssociationMismatchError,
    BillSupersededEditError,
    DuplicateBillIdentifierError,
    StaleBillUpdateError,
    create_customer,
    create_service_connection,
    get_bill_by_id,
    get_connection,
    initialize_database,
    save_bill,
    update_saved_bill,
)
from pydantic import ValidationError
from schemas import UpdateSavedBillRequest


class Ux8aSavedBillEditingTests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.test_db = Path(self.tmpdir.name) / "test_ux8a.db"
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

    def test_migration_003_idempotent_and_preserves_rows(self):
        second = initialize_database(self.test_db)
        self.assertEqual(second, [])
        with get_connection(self.test_db) as conn:
            versions = [
                r[0] for r in conn.execute("SELECT version FROM schema_migrations ORDER BY version")
            ]
            rows = [dict(r) for r in conn.execute("SELECT id, row_version, updated_at FROM bills ORDER BY id")]
        self.assertEqual(versions, [1, 2, 3])
        self.assertEqual([r["id"] for r in rows], [3, 4, 5, 6, 7])
        for row in rows:
            self.assertEqual(row["row_version"], 1)
            self.assertIsNotNone(row["updated_at"])

    def test_add_dates_to_undated_bill_updates_analytics(self):
        # Mimic an undated bill under c1/home
        b = save_bill(
            {"bill_id": "UND-1", "provider": "TGSPDCL", "total_units": 140, "bill_amount": 0, "billing_days": 30},
            "undated.pdf", customer_id=self.c1["id"], service_connection_id=self.c1_home["id"],
            db_path=self.test_db,
        )
        before_ana = get_monthly_analytics(self.c1["id"], self.c1_home["id"], db_path=self.test_db)
        self.assertEqual(before_ana["undated_bills_count"], 1)
        self.assertEqual(before_ana["dated_bills_count"], 0)

        updated = update_saved_bill(
            bill_id=b["id"],
            customer_id=self.c1["id"],
            service_connection_id=self.c1_home["id"],
            expected_row_version=1,
            fields_to_update={
                "billing_period_start": "2026-02-01",
                "billing_period_end": "2026-02-28",
            },
            db_path=self.test_db,
        )
        self.assertEqual(updated["row_version"], 2)
        self.assertEqual(updated["billing_period_start"], "2026-02-01")
        self.assertEqual(updated["billing_period_end"], "2026-02-28")
        # Omitted genuine zero preserved!
        self.assertEqual(updated["bill_amount"], 0)
        self.assertEqual(updated["total_units"], 140)

        after_ana = get_monthly_analytics(self.c1["id"], self.c1_home["id"], db_path=self.test_db)
        self.assertEqual(after_ana["undated_bills_count"], 0)
        self.assertEqual(after_ana["dated_bills_count"], 1)
        self.assertEqual(after_ana["yearly_summary"]["complete_period_totals"]["total_bill_amount"], 0)

    def test_clear_dates_to_null_never_zero(self):
        b = save_bill(
            {"total_units": 100, "bill_amount": 400},
            "dated.pdf", customer_id=self.c1["id"], service_connection_id=self.c1_home["id"],
            billing_period_start="2026-01-01", billing_period_end="2026-01-31",
            db_path=self.test_db,
        )
        updated = update_saved_bill(
            b["id"], self.c1["id"], self.c1_home["id"], 1,
            {"billing_period_start": None, "billing_period_end": None},
            db_path=self.test_db,
        )
        self.assertIsNone(updated["billing_period_start"])
        self.assertIsNone(updated["billing_period_end"])
        ana = get_monthly_analytics(self.c1["id"], self.c1_home["id"], db_path=self.test_db)
        self.assertEqual(ana["undated_bills_count"], 1)

    def test_invalid_date_and_range_leave_row_version_unchanged(self):
        b = save_bill(
            {"total_units": 100, "bill_amount": 400},
            "jan.pdf", customer_id=self.c1["id"], service_connection_id=self.c1_home["id"],
            billing_period_start="2026-01-01", billing_period_end="2026-01-31",
            db_path=self.test_db,
        )
        with self.assertRaises(ValueError):
            update_saved_bill(
                b["id"], self.c1["id"], self.c1_home["id"], 1,
                {"billing_period_end": "2026-02-30"},
                db_path=self.test_db,
            )
        with self.assertRaises(ValueError):
            update_saved_bill(
                b["id"], self.c1["id"], self.c1_home["id"], 1,
                {"billing_period_start": "2026-02-01", "billing_period_end": "2026-01-01"},
                db_path=self.test_db,
            )
        check = get_bill_by_id(b["id"], db_path=self.test_db)
        self.assertEqual(check["row_version"], 1)
        self.assertEqual(check["billing_period_start"], "2026-01-01")
        self.assertEqual(check["billing_period_end"], "2026-01-31")

    def test_provider_immutability_enforced(self):
        b = save_bill(
            {"provider": "TGSPDCL", "total_units": 100, "bill_amount": 400},
            "prov.pdf", customer_id=self.c1["id"], service_connection_id=self.c1_home["id"],
            db_path=self.test_db,
        )
        # Schema rejects provider via extra='forbid'
        with self.assertRaises(ValidationError):
            UpdateSavedBillRequest(
                customer_id=self.c1["id"],
                service_connection_id=self.c1_home["id"],
                expected_row_version=1,
                provider="TGNPDCL",
            )
        # DB helper also rejects provider
        with self.assertRaises(ValueError):
            update_saved_bill(
                b["id"], self.c1["id"], self.c1_home["id"], 1,
                {"provider": "TGNPDCL"},
                db_path=self.test_db,
            )
        check = get_bill_by_id(b["id"], db_path=self.test_db)
        self.assertEqual(check["provider"], "TGSPDCL")
        self.assertEqual(check["row_version"], 1)

    def test_bill_id_validation_and_duplicate_detection(self):
        b1 = save_bill(
            {"bill_id": "INV-100", "total_units": 100, "bill_amount": 400},
            "b1.pdf", customer_id=self.c1["id"], service_connection_id=self.c1_home["id"],
            db_path=self.test_db,
        )
        b2 = save_bill(
            {"bill_id": "INV-200", "total_units": 120, "bill_amount": 500},
            "b2.pdf", customer_id=self.c1["id"], service_connection_id=self.c1_home["id"],
            db_path=self.test_db,
        )
        # Same bill_id allowed on a DIFFERENT connection
        b_other = save_bill(
            {"bill_id": "INV-300", "total_units": 90, "bill_amount": 350},
            "other.pdf", customer_id=self.c2["id"], service_connection_id=self.c2_home["id"],
            db_path=self.test_db,
        )
        ok_other = update_saved_bill(
            b_other["id"], self.c2["id"], self.c2_home["id"], 1,
            {"bill_id": "INV-100"},
            db_path=self.test_db,
        )
        self.assertEqual(ok_other["bill_id"], "INV-100")

        # Empty / whitespace-only rejected
        with self.assertRaises(ValueError):
            update_saved_bill(
                b2["id"], self.c1["id"], self.c1_home["id"], 1,
                {"bill_id": "   "},
                db_path=self.test_db,
            )
        # Over-length (> 80 chars) rejected
        with self.assertRaises(ValueError):
            update_saved_bill(
                b2["id"], self.c1["id"], self.c1_home["id"], 1,
                {"bill_id": "X" * 81},
                db_path=self.test_db,
            )
        # Duplicate within SAME connection rejected (case-insensitive)
        with self.assertRaises(DuplicateBillIdentifierError) as ctx:
            update_saved_bill(
                b2["id"], self.c1["id"], self.c1_home["id"], 1,
                {"bill_id": " inv-100 "},
                db_path=self.test_db,
            )
        self.assertEqual(ctx.exception.conflicting_bill_ids, [b1["id"]])

        # Verify b2 and row_version remained untouched
        check = get_bill_by_id(b2["id"], db_path=self.test_db)
        self.assertEqual(check["bill_id"], "INV-200")
        self.assertEqual(check["row_version"], 1)

    def test_cross_connection_superseded_legacy_and_stale_updates_blocked(self):
        orig = save_bill(
            {"bill_id": "ORIG-1", "total_units": 100, "bill_amount": 400},
            "orig.pdf", customer_id=self.c1["id"], service_connection_id=self.c1_home["id"],
            db_path=self.test_db,
        )
        rev = save_bill(
            {"bill_id": "REV-1", "total_units": 110, "bill_amount": 450},
            "rev.pdf", customer_id=self.c1["id"], service_connection_id=self.c1_home["id"],
            supersedes_bill_id=orig["id"], db_path=self.test_db,
        )

        # Cross-connection blocked
        with self.assertRaises(AssociationMismatchError):
            update_saved_bill(
                rev["id"], self.c1["id"], self.c1_shop["id"], 1,
                {"total_units": 999}, db_path=self.test_db,
            )

        # Superseded bill read-only
        with self.assertRaises(BillSupersededEditError):
            update_saved_bill(
                orig["id"], self.c1["id"], self.c1_home["id"], 1,
                {"total_units": 999}, db_path=self.test_db,
            )

        # Legacy unassigned bill (#4) read-only
        with self.assertRaises(AssociationMismatchError):
            update_saved_bill(
                4, self.c1["id"], self.c1_home["id"], 1,
                {"billing_period_end": "2026-01-31"}, db_path=self.test_db,
            )

        # First valid edit bumps row_version to 2
        ok = update_saved_bill(
            rev["id"], self.c1["id"], self.c1_home["id"], 1,
            {"total_units": 115}, db_path=self.test_db,
        )
        self.assertEqual(ok["row_version"], 2)

        # Stale concurrent writer using old row_version=1 MUST fail
        with self.assertRaises(StaleBillUpdateError):
            update_saved_bill(
                rev["id"], self.c1["id"], self.c1_home["id"], 1,
                {"total_units": 500}, db_path=self.test_db,
            )
        check = get_bill_by_id(rev["id"], db_path=self.test_db)
        self.assertEqual(check["total_units"], 115)
        self.assertEqual(check["row_version"], 2)


if __name__ == "__main__":
    unittest.main()
