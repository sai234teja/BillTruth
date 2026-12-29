import shutil
import tempfile
import unittest
from pathlib import Path

from connection_matcher import (
    match_service_connection,
    normalize_identifier,
    normalize_provider,
)
from database import (
    DATABASE_PATH,
    DuplicateConnectionError,
    create_customer,
    create_service_connection,
    get_previous_bill,
    initialize_database,
    save_bill,
)


class Ux4ConnectionMatchingTests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.test_db = Path(self.tmpdir.name) / "test_ux4.db"
        shutil.copy2(DATABASE_PATH, self.test_db)
        initialize_database(self.test_db)

    def tearDown(self):
        self.tmpdir.cleanup()

    def test_normalization_preserves_provider_aliases(self):
        self.assertEqual(normalize_provider("tsnpdcl"), "TGNPDCL")
        self.assertEqual(normalize_provider("TGNPDCL"), "TGNPDCL")
        self.assertEqual(normalize_provider("TSSPDCL"), "TGSPDCL")
        self.assertEqual(normalize_provider("  tg-spdcl "), "TGSPDCL")
        self.assertIsNone(normalize_provider("   "))
        self.assertIsNone(normalize_provider(None))

        self.assertEqual(normalize_identifier("usc-101 234/A"), "USC101234A")
        self.assertEqual(normalize_identifier("  101_234 "), "101234")
        self.assertIsNone(normalize_identifier(""))

    def test_exact_match_with_alias_and_punctuation_normalization(self):
        cust = create_customer("Ravi Household", db_path=self.test_db)
        conn = create_service_connection(
            customer_id=cust["id"],
            connection_label="Home",
            provider="TSNPDCL",
            service_connection_number="USC-100 200",
            connection_type="Domestic",
            db_path=self.test_db,
        )

        result = match_service_connection(
            usc_number="usc100200",
            provider="TGNPDCL",
            db_path=self.test_db,
        )

        self.assertEqual(result["status"], "exact_match")
        self.assertEqual(result["confidence"], "high")
        self.assertTrue(result["requires_confirmation"])
        self.assertIsNotNone(result["suggested_connection"])
        self.assertEqual(result["suggested_connection"]["connection_id"], conn["id"])
        # Raw values preserved separately from normalized values
        self.assertEqual(result["raw_identifiers"]["provider"], "TGNPDCL")
        self.assertEqual(result["raw_identifiers"]["usc_number"], "usc100200")
        self.assertEqual(result["suggested_connection"]["provider_raw"], "TSNPDCL")
        self.assertEqual(result["suggested_connection"]["provider_normalized"], "TGNPDCL")

    def test_provider_mismatch_never_auto_suggests(self):
        cust = create_customer("Anil", db_path=self.test_db)
        create_service_connection(
            customer_id=cust["id"],
            connection_label="Home",
            provider="TGNPDCL",
            service_connection_number="SC-5555",
            db_path=self.test_db,
        )

        result = match_service_connection(
            service_connection_number="SC5555",
            provider="TGSPDCL",
            db_path=self.test_db,
        )

        self.assertEqual(result["status"], "provider_mismatch")
        self.assertEqual(result["confidence"], "low")
        self.assertIsNone(result["suggested_connection"])
        self.assertEqual(len(result["candidates"]), 1)
        self.assertEqual(result["candidates"][0]["provider_status"], "mismatch")

    def test_missing_identifier_never_matches_by_provider(self):
        cust = create_customer("Lakshmi", db_path=self.test_db)
        create_service_connection(
            customer_id=cust["id"],
            connection_label="Home",
            provider="TGSPDCL",
            service_connection_number="998877",
            db_path=self.test_db,
        )

        result = match_service_connection(
            usc_number=None,
            service_connection_number="   ",
            provider="TGSPDCL",
            db_path=self.test_db,
        )

        self.assertEqual(result["status"], "missing_identifier")
        self.assertEqual(result["confidence"], "none")
        self.assertIsNone(result["suggested_connection"])
        self.assertEqual(result["candidates"], [])

    def test_missing_provider_marks_ambiguous_not_exact(self):
        cust = create_customer("Kiran", db_path=self.test_db)
        create_service_connection(
            customer_id=cust["id"],
            connection_label="Office",
            provider=None,
            service_connection_number="OFF-777",
            db_path=self.test_db,
        )

        result = match_service_connection(
            service_connection_number="OFF-777",
            provider="TGSPDCL",
            db_path=self.test_db,
        )

        self.assertEqual(result["status"], "ambiguous_match")
        self.assertEqual(result["confidence"], "medium")
        self.assertIsNone(result["suggested_connection"])
        self.assertEqual(len(result["candidates"]), 1)
        self.assertEqual(result["candidates"][0]["provider_status"], "unverified")

    def test_multiple_customers_same_identifier_requires_choice(self):
        c1 = create_customer("Customer One", db_path=self.test_db)
        c2 = create_customer("Customer Two", db_path=self.test_db)

        create_service_connection(
            c1["id"], "Flat A", provider="TGSPDCL",
            service_connection_number="DUP-1234", db_path=self.test_db,
        )
        create_service_connection(
            c2["id"], "Flat B", provider="TGSPDCL",
            service_connection_number="DUP-1234", db_path=self.test_db,
        )

        result = match_service_connection(
            usc_number="DUP-1234",
            provider="TGSPDCL",
            db_path=self.test_db,
        )

        self.assertEqual(result["status"], "ambiguous_match")
        self.assertIsNone(result["suggested_connection"])
        self.assertEqual(len(result["candidates"]), 2)

    def test_duplicate_connection_prevention(self):
        cust = create_customer("Meena", db_path=self.test_db)
        create_service_connection(
            cust["id"], "Home", provider="TGNPDCL",
            service_connection_number="SC-111", db_path=self.test_db,
        )
        with self.assertRaises(DuplicateConnectionError):
            create_service_connection(
                cust["id"], "Home Copy", provider="TGNPDCL",
                service_connection_number="SC-111", db_path=self.test_db,
            )

    def test_same_customer_multiple_connections_and_no_cross_compare(self):
        cust = create_customer("Prakash", db_path=self.test_db)
        home = create_service_connection(
            cust["id"], "Home", provider="TGSPDCL",
            service_connection_number="HOME-01", db_path=self.test_db,
        )
        shop = create_service_connection(
            cust["id"], "Shop", provider="TGSPDCL",
            service_connection_number="SHOP-02", db_path=self.test_db,
        )

        match_shop = match_service_connection(
            usc_number="SHOP-02", provider="TGSPDCL", db_path=self.test_db
        )
        self.assertEqual(match_shop["status"], "exact_match")
        self.assertEqual(match_shop["suggested_connection"]["connection_id"], shop["id"])

        b_home = save_bill(
            extracted_fields={"total_units": 120, "bill_amount": 500},
            filename="home.pdf",
            customer_id=cust["id"],
            service_connection_id=home["id"],
            db_path=self.test_db,
        )
        b_shop = save_bill(
            extracted_fields={"total_units": 600, "bill_amount": 5000},
            filename="shop.pdf",
            customer_id=cust["id"],
            service_connection_id=shop["id"],
            db_path=self.test_db,
        )
        self.assertIsNone(get_previous_bill(b_home["id"], self.test_db))
        self.assertIsNone(get_previous_bill(b_shop["id"], self.test_db))

    def test_legacy_unassigned_bills_excluded_and_unmodified(self):
        self.assertIsNone(get_previous_bill(3, self.test_db))
        self.assertIsNone(get_previous_bill(4, self.test_db))
        self.assertIsNone(get_previous_bill(5, self.test_db))

        # No match for unknown ID even with same provider as legacy bill #4 (TSNPDCL)
        result = match_service_connection(
            service_connection_number="37",
            provider="TSNPDCL",
            db_path=self.test_db,
        )
        self.assertEqual(result["status"], "no_match")
        self.assertIsNone(result["suggested_connection"])


if __name__ == "__main__":
    unittest.main()
