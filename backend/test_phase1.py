import shutil
import sqlite3
import tempfile
import unittest
from pathlib import Path

from database import (
    DATABASE_PATH,
    AssociationMismatchError,
    DuplicateConnectionError,
    EntityNotFoundError,
    create_customer,
    create_service_connection,
    get_all_bills,
    get_connection,
    get_previous_bill,
    initialize_database,
    list_customers,
    list_service_connections,
    save_bill,
    update_customer,
    update_service_connection,
)


class Phase1MigrationAndIsolationTests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.test_db = Path(self.tmpdir.name) / "test_billtruth.db"
        # Copy the pre-Phase-1 backup (or current db) to test migration safely
        backup_dir = DATABASE_PATH.parent / "backups"
        pre_phase1_backups = sorted(backup_dir.glob("billtruth_pre_phase1_*.db"))
        source_db = pre_phase1_backups[-1] if pre_phase1_backups else DATABASE_PATH
        shutil.copy2(source_db, self.test_db)

    def tearDown(self):
        self.tmpdir.cleanup()

    def test_migration_preserves_legacy_bills_and_is_idempotent(self):
        # Capture original rows before migration
        conn = sqlite3.connect(self.test_db)
        try:
            conn.row_factory = sqlite3.Row
            before = {
                row["id"]: dict(row)
                for row in conn.execute("SELECT * FROM bills ORDER BY id")
            }
        finally:
            conn.close()

        first_run = initialize_database(self.test_db)
        self.assertEqual(first_run, [1, 2, 3])

        # Second run must be a no-op
        second_run = initialize_database(self.test_db)
        self.assertEqual(second_run, [])

        # Verify all 3 legacy records preserved with exact original values
        with get_connection(self.test_db) as conn:
            rows = {
                row["id"]: dict(row)
                for row in conn.execute("SELECT * FROM bills ORDER BY id")
            }
            versions = [
                r[0]
                for r in conn.execute(
                    "SELECT version FROM schema_migrations ORDER BY version"
                )
            ]

        self.assertEqual(versions, [1, 2, 3])
        self.assertEqual(sorted(rows.keys()), [3, 4, 5])

        for bill_id, old_row in before.items():
            new_row = rows[bill_id]
            for col, val in old_row.items():
                self.assertEqual(new_row[col], val, f"Mismatch on id={bill_id} col={col}")
            self.assertIsNone(new_row["customer_id"])
            self.assertIsNone(new_row["service_connection_id"])
            self.assertEqual(new_row["verification_status"], "legacy_unassigned")

        # Explicitly verify genuine 0.0 on bill ID 4 is preserved
        self.assertEqual(rows[4]["bill_amount"], 0.0)

        # Legacy bills must never be compared
        self.assertIsNone(get_previous_bill(3, self.test_db))
        self.assertIsNone(get_previous_bill(4, self.test_db))
        self.assertIsNone(get_previous_bill(5, self.test_db))

    def test_foreign_key_enforcement_rejects_invalid_customer(self):
        initialize_database(self.test_db)

        with self.assertRaises(EntityNotFoundError):
            create_service_connection(
                customer_id=9999,
                connection_label="Ghost Home",
                provider="TGSPDCL",
                db_path=self.test_db,
            )

        # Also test direct SQLite FK enforcement at the DB level
        with get_connection(self.test_db) as conn:
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute(
                    """
                    INSERT INTO service_connections (customer_id, connection_label)
                    VALUES (?, ?)
                    """,
                    (9999, "Bypass Test"),
                )

    def test_customer_and_connection_crud_and_uniqueness(self):
        initialize_database(self.test_db)

        c1 = create_customer("Ravi Household", notes="Main account", db_path=self.test_db)
        self.assertEqual(c1["display_name"], "Ravi Household")

        c1_updated = update_customer(
            c1["id"], display_name="Ravi Family", db_path=self.test_db
        )
        self.assertEqual(c1_updated["display_name"], "Ravi Family")
        self.assertEqual(c1_updated["notes"], "Main account")

        conn1 = create_service_connection(
            customer_id=c1["id"],
            connection_label="Home",
            provider="TGSPDCL",
            service_connection_number="USC-1001",
            connection_type="Domestic",
            db_path=self.test_db,
        )
        # Duplicate number under same customer + provider rejected
        with self.assertRaises(DuplicateConnectionError):
            create_service_connection(
                customer_id=c1["id"],
                connection_label="Home Duplicate",
                provider="TGSPDCL",
                service_connection_number="USC-1001",
                db_path=self.test_db,
            )

        # Missing connection number is allowed for multiple connections
        conn2 = create_service_connection(
            customer_id=c1["id"],
            connection_label="Shop",
            provider="TGSPDCL",
            db_path=self.test_db,
        )
        conn3 = create_service_connection(
            customer_id=c1["id"],
            connection_label="Storage",
            provider="TGSPDCL",
            db_path=self.test_db,
        )
        self.assertNotEqual(conn2["id"], conn3["id"])

        updated_conn = update_service_connection(
            conn1["id"],
            {"connection_label": "Primary Home"},
            db_path=self.test_db,
        )
        self.assertEqual(updated_conn["connection_label"], "Primary Home")
        self.assertEqual(len(list_service_connections(c1["id"], self.test_db)), 3)
        self.assertEqual(len(list_customers(self.test_db)), 1)

    def test_bill_association_and_comparison_isolation(self):
        initialize_database(self.test_db)

        c1 = create_customer("Customer A", db_path=self.test_db)
        c2 = create_customer("Customer B", db_path=self.test_db)

        c1_home = create_service_connection(
            c1["id"], "Home", provider="TGSPDCL", db_path=self.test_db
        )
        c1_shop = create_service_connection(
            c1["id"], "Shop", provider="TGSPDCL", db_path=self.test_db
        )
        c2_home = create_service_connection(
            c2["id"], "Home", provider="TGNPDCL", db_path=self.test_db
        )

        # Bill cannot use another customer's connection
        with self.assertRaises(AssociationMismatchError):
            save_bill(
                extracted_fields={"total_units": 120, "bill_amount": 500},
                filename="mismatch.pdf",
                customer_id=c1["id"],
                service_connection_id=c2_home["id"],
                db_path=self.test_db,
            )

        # Bill cannot specify connection without customer
        with self.assertRaises(AssociationMismatchError):
            save_bill(
                extracted_fields={"total_units": 120, "bill_amount": 500},
                filename="no_customer.pdf",
                service_connection_id=c1_home["id"],
                db_path=self.test_db,
            )

        # Save bills across different connections
        b1 = save_bill(
            extracted_fields={"total_units": 150, "bill_amount": 600},
            filename="c1_home_jan.pdf",
            customer_id=c1["id"],
            service_connection_id=c1_home["id"],
            db_path=self.test_db,
        )
        b2 = save_bill(
            extracted_fields={"total_units": 400, "bill_amount": 3200},
            filename="c1_shop_jan.pdf",
            customer_id=c1["id"],
            service_connection_id=c1_shop["id"],
            db_path=self.test_db,
        )
        b3 = save_bill(
            extracted_fields={"total_units": 180, "bill_amount": 750},
            filename="c2_home_jan.pdf",
            customer_id=c2["id"],
            service_connection_id=c2_home["id"],
            db_path=self.test_db,
        )
        b4 = save_bill(
            extracted_fields={"total_units": 165, "bill_amount": 680},
            filename="c1_home_feb.pdf",
            customer_id=c1["id"],
            service_connection_id=c1_home["id"],
            db_path=self.test_db,
        )

        # Different connections must never compare
        self.assertIsNone(get_previous_bill(b1["id"], self.test_db))
        self.assertIsNone(get_previous_bill(b2["id"], self.test_db))
        self.assertIsNone(get_previous_bill(b3["id"], self.test_db))

        # Same customer AND same connection MUST compare to b1 (not b3 or b2)
        prev_for_b4 = get_previous_bill(b4["id"], self.test_db)
        self.assertIsNotNone(prev_for_b4)
        self.assertEqual(prev_for_b4["id"], b1["id"])

        # Filtered history excludes legacy bills and other connections
        c1_home_bills = get_all_bills(
            customer_id=c1["id"],
            service_connection_id=c1_home["id"],
            db_path=self.test_db,
        )
        self.assertEqual({b["id"] for b in c1_home_bills}, {b1["id"], b4["id"]})

        legacy_bills = get_all_bills(legacy_only=True, db_path=self.test_db)
        self.assertEqual({b["id"] for b in legacy_bills}, {3, 4, 5})


if __name__ == "__main__":
    unittest.main()
