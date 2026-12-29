import sqlite3
from typing import Callable


def _ensure_migrations_table(connection: sqlite3.Connection) -> None:
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """
    )


def _get_applied_versions(connection: sqlite3.Connection) -> set[int]:
    rows = connection.execute(
        "SELECT version FROM schema_migrations"
    ).fetchall()
    return {row[0] for row in rows}


def _get_table_columns(
    connection: sqlite3.Connection, table_name: str
) -> set[str]:
    rows = connection.execute(
        f"PRAGMA table_info({table_name})"
    ).fetchall()
    return {row[1] for row in rows}


def _migration_001_customers_and_connections(
    connection: sqlite3.Connection,
) -> None:
    """
    Phase 1:
    - Create customers table.
    - Create service_connections table with FK to customers(id).
    - Extend bills table with nullable customer/connection FKs, date fields,
      and verification_status.
    - Mark pre-existing unassigned bill rows as 'legacy_unassigned' without
      altering any of their extracted values.
    """
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS customers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            display_name TEXT NOT NULL,
            notes TEXT,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """
    )

    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS service_connections (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            customer_id INTEGER NOT NULL,
            provider TEXT,
            service_connection_number TEXT,
            connection_label TEXT NOT NULL,
            connection_type TEXT,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (customer_id) REFERENCES customers(id) ON DELETE RESTRICT
        )
        """
    )

    connection.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS
        unique_customer_provider_connection_no
        ON service_connections(customer_id, provider, service_connection_number)
        WHERE service_connection_number IS NOT NULL
          AND TRIM(service_connection_number) != ''
        """
    )

    connection.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_service_connections_customer_id
        ON service_connections(customer_id)
        """
    )

    existing_bill_cols = _get_table_columns(connection, "bills")

    new_columns = [
        (
            "customer_id",
            "INTEGER REFERENCES customers(id) ON DELETE RESTRICT",
        ),
        (
            "service_connection_id",
            "INTEGER REFERENCES service_connections(id) ON DELETE RESTRICT",
        ),
        ("billing_period_start", "TEXT"),
        ("billing_period_end", "TEXT"),
        ("bill_date", "TEXT"),
        ("due_date", "TEXT"),
        ("verification_status", "TEXT DEFAULT 'unverified'"),
    ]

    for col_name, col_def in new_columns:
        if col_name not in existing_bill_cols:
            connection.execute(
                f"ALTER TABLE bills ADD COLUMN {col_name} {col_def}"
            )

    connection.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_bills_customer_id
        ON bills(customer_id)
        """
    )

    connection.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_bills_service_connection_id
        ON bills(service_connection_id)
        """
    )

    # Preserve pre-existing bills as explicitly unassigned legacy records.
    # Never auto-assign them to any customer or connection.
    connection.execute(
        """
        UPDATE bills
        SET verification_status = 'legacy_unassigned'
        WHERE customer_id IS NULL
          AND service_connection_id IS NULL
        """
    )


def _migration_002_revised_bill_tracking(
    connection: sqlite3.Connection,
) -> None:
    """
    UX-6:
    - Add supersedes_bill_id (FK -> bills.id), is_superseded (0/1), and
      revision_reason to preserve full audit history for revised/corrected
      bills without ever deleting or overwriting original bills.
    - Does NOT modify or auto-supersede any existing records.
    """
    existing_bill_cols = _get_table_columns(connection, "bills")

    new_columns = [
        (
            "supersedes_bill_id",
            "INTEGER REFERENCES bills(id) ON DELETE RESTRICT",
        ),
        ("is_superseded", "INTEGER NOT NULL DEFAULT 0"),
        ("revision_reason", "TEXT"),
    ]

    for col_name, col_def in new_columns:
        if col_name not in existing_bill_cols:
            connection.execute(
                f"ALTER TABLE bills ADD COLUMN {col_name} {col_def}"
            )

    connection.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_bills_supersedes_bill_id
        ON bills(supersedes_bill_id)
        """
    )


def _migration_003_bill_optimistic_locking(
    connection: sqlite3.Connection,
) -> None:
    """
    UX-8A:
    - Add row_version (INTEGER NOT NULL DEFAULT 1) and updated_at (TEXT) for
      atomic optimistic concurrency protection on saved bill edits.
    - Backfill updated_at = created_at where NULL.
    - SQLite-safe: avoids ALTER TABLE ADD COLUMN ... DEFAULT CURRENT_TIMESTAMP.
    """
    existing_bill_cols = _get_table_columns(connection, "bills")

    if "row_version" not in existing_bill_cols:
        connection.execute(
            "ALTER TABLE bills ADD COLUMN row_version INTEGER NOT NULL DEFAULT 1"
        )

    if "updated_at" not in existing_bill_cols:
        connection.execute("ALTER TABLE bills ADD COLUMN updated_at TEXT")

    connection.execute(
        "UPDATE bills SET updated_at = created_at WHERE updated_at IS NULL"
    )


MIGRATIONS: list[tuple[int, str, Callable[[sqlite3.Connection], None]]] = [
    (
        1,
        "phase1_customers_connections_and_bill_fields",
        _migration_001_customers_and_connections,
    ),
    (
        2,
        "ux6_revised_bill_tracking",
        _migration_002_revised_bill_tracking,
    ),
    (
        3,
        "ux8a_bill_optimistic_locking",
        _migration_003_bill_optimistic_locking,
    ),
]


def run_migrations(connection: sqlite3.Connection) -> list[int]:
    """
    Apply all pending schema migrations transactionally and idempotently.
    Returns the list of migration versions applied during this run.
    """
    connection.execute("PRAGMA foreign_keys = ON")
    _ensure_migrations_table(connection)
    applied = _get_applied_versions(connection)
    newly_applied: list[int] = []

    for version, name, migration_fn in MIGRATIONS:
        if version in applied:
            continue

        with connection:
            migration_fn(connection)
            connection.execute(
                """
                INSERT INTO schema_migrations (version, name)
                VALUES (?, ?)
                """,
                (version, name),
            )
            newly_applied.append(version)

    return newly_applied
