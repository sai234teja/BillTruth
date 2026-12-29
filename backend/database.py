import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Optional

from migrations import run_migrations

DATABASE_PATH = Path(__file__).resolve().parent / "billtruth.db"


class DuplicateBillError(Exception):
    pass


class DuplicateConnectionError(Exception):
    pass


class EntityNotFoundError(Exception):
    pass


class AssociationMismatchError(Exception):
    pass


class AlreadySupersededError(Exception):
    pass


class BillSupersededEditError(Exception):
    pass


class StaleBillUpdateError(Exception):
    pass


class DuplicateBillIdentifierError(Exception):
    def __init__(self, message: str, conflicting_bill_ids: list[int]):
        super().__init__(message)
        self.conflicting_bill_ids = conflicting_bill_ids


MAX_BILL_ID_LENGTH = 80
EDITABLE_BILL_FIELDS = {
    "bill_id",
    "billing_days",
    "total_units",
    "bill_amount",
    "meter_reading_start",
    "meter_reading_end",
    "billing_period_start",
    "billing_period_end",
    "bill_date",
    "due_date",
}
IMMUTABLE_BILL_FIELDS = {
    "provider",
    "customer_id",
    "service_connection_id",
    "filename",
    "extraction_job_id",
    "created_at",
    "verification_status",
    "supersedes_bill_id",
    "is_superseded",
    "revision_reason",
    "row_version",
    "updated_at",
}


@contextmanager
def get_connection(db_path: Optional[Path] = None) -> Iterator[sqlite3.Connection]:
    target = Path(db_path) if db_path is not None else DATABASE_PATH
    connection = sqlite3.connect(target)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def initialize_database(db_path: Optional[Path] = None) -> list[int]:
    with get_connection(db_path) as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS bills (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                bill_id TEXT,
                provider TEXT,
                billing_days INTEGER,
                total_units REAL,
                bill_amount REAL,
                meter_reading_start REAL,
                meter_reading_end REAL,
                filename TEXT,
                extraction_job_id TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
            """
        )

        connection.execute(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS
            unique_extraction_job_id
            ON bills(extraction_job_id)
            WHERE extraction_job_id IS NOT NULL
            """
        )

        return run_migrations(connection)


# ---------------------------------------------------------------------------
# Customers
# ---------------------------------------------------------------------------


def create_customer(
    display_name: str,
    notes: Optional[str] = None,
    db_path: Optional[Path] = None,
) -> dict:
    cleaned_name = display_name.strip()
    if not cleaned_name:
        raise ValueError("Customer display name cannot be empty.")

    cleaned_notes = notes.strip() if isinstance(notes, str) and notes.strip() else None

    with get_connection(db_path) as connection:
        cursor = connection.execute(
            """
            INSERT INTO customers (display_name, notes)
            VALUES (?, ?)
            """,
            (cleaned_name, cleaned_notes),
        )
        row = connection.execute(
            """
            SELECT c.*, 0 AS connection_count, 0 AS bill_count
            FROM customers c
            WHERE c.id = ?
            """,
            (cursor.lastrowid,),
        ).fetchone()
        return dict(row)


def list_customers(db_path: Optional[Path] = None) -> list[dict]:
    with get_connection(db_path) as connection:
        rows = connection.execute(
            """
            SELECT
                c.*,
                (
                    SELECT COUNT(*) FROM service_connections sc
                    WHERE sc.customer_id = c.id
                ) AS connection_count,
                (
                    SELECT COUNT(*) FROM bills b
                    WHERE b.customer_id = c.id
                ) AS bill_count
            FROM customers c
            ORDER BY c.created_at DESC, c.id DESC
            """
        ).fetchall()
        return [dict(row) for row in rows]


def get_customer(
    customer_id: int,
    db_path: Optional[Path] = None,
) -> Optional[dict]:
    with get_connection(db_path) as connection:
        row = connection.execute(
            """
            SELECT
                c.*,
                (
                    SELECT COUNT(*) FROM service_connections sc
                    WHERE sc.customer_id = c.id
                ) AS connection_count,
                (
                    SELECT COUNT(*) FROM bills b
                    WHERE b.customer_id = c.id
                ) AS bill_count
            FROM customers c
            WHERE c.id = ?
            """,
            (customer_id,),
        ).fetchone()
        return dict(row) if row else None


def update_customer(
    customer_id: int,
    display_name: Optional[str] = None,
    notes: Optional[str] = None,
    update_notes: bool = False,
    db_path: Optional[Path] = None,
) -> dict:
    with get_connection(db_path) as connection:
        existing = connection.execute(
            "SELECT * FROM customers WHERE id = ?",
            (customer_id,),
        ).fetchone()
        if not existing:
            raise EntityNotFoundError(f"Customer {customer_id} not found.")

        new_name = (
            display_name.strip()
            if display_name is not None
            else existing["display_name"]
        )
        if not new_name:
            raise ValueError("Customer display name cannot be empty.")

        if update_notes:
            new_notes = (
                notes.strip()
                if isinstance(notes, str) and notes.strip()
                else None
            )
        else:
            new_notes = existing["notes"]

        connection.execute(
            """
            UPDATE customers
            SET display_name = ?,
                notes = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (new_name, new_notes, customer_id),
        )

        row = connection.execute(
            """
            SELECT
                c.*,
                (
                    SELECT COUNT(*) FROM service_connections sc
                    WHERE sc.customer_id = c.id
                ) AS connection_count,
                (
                    SELECT COUNT(*) FROM bills b
                    WHERE b.customer_id = c.id
                ) AS bill_count
            FROM customers c
            WHERE c.id = ?
            """,
            (customer_id,),
        ).fetchone()
        return dict(row)


# ---------------------------------------------------------------------------
# Service Connections
# ---------------------------------------------------------------------------


def _clean_optional_text(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned if cleaned else None


def create_service_connection(
    customer_id: int,
    connection_label: str,
    provider: Optional[str] = None,
    service_connection_number: Optional[str] = None,
    connection_type: Optional[str] = None,
    db_path: Optional[Path] = None,
) -> dict:
    cleaned_label = connection_label.strip()
    if not cleaned_label:
        raise ValueError("Connection label cannot be empty.")

    cleaned_provider = _clean_optional_text(provider)
    cleaned_number = _clean_optional_text(service_connection_number)
    cleaned_type = _clean_optional_text(connection_type)

    with get_connection(db_path) as connection:
        customer = connection.execute(
            "SELECT id FROM customers WHERE id = ?",
            (customer_id,),
        ).fetchone()
        if not customer:
            raise EntityNotFoundError(f"Customer {customer_id} not found.")

        try:
            cursor = connection.execute(
                """
                INSERT INTO service_connections (
                    customer_id,
                    provider,
                    service_connection_number,
                    connection_label,
                    connection_type
                )
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    customer_id,
                    cleaned_provider,
                    cleaned_number,
                    cleaned_label,
                    cleaned_type,
                ),
            )
        except sqlite3.IntegrityError as exc:
            if "UNIQUE constraint failed" in str(exc):
                raise DuplicateConnectionError(
                    "A connection with this provider and service number "
                    "already exists for this customer."
                ) from exc
            raise

        row = connection.execute(
            """
            SELECT sc.*, 0 AS bill_count
            FROM service_connections sc
            WHERE sc.id = ?
            """,
            (cursor.lastrowid,),
        ).fetchone()
        return dict(row)


def list_service_connections(
    customer_id: int,
    db_path: Optional[Path] = None,
) -> list[dict]:
    with get_connection(db_path) as connection:
        customer = connection.execute(
            "SELECT id FROM customers WHERE id = ?",
            (customer_id,),
        ).fetchone()
        if not customer:
            raise EntityNotFoundError(f"Customer {customer_id} not found.")

        rows = connection.execute(
            """
            SELECT
                sc.*,
                (
                    SELECT COUNT(*) FROM bills b
                    WHERE b.service_connection_id = sc.id
                ) AS bill_count
            FROM service_connections sc
            WHERE sc.customer_id = ?
            ORDER BY sc.created_at DESC, sc.id DESC
            """,
            (customer_id,),
        ).fetchall()
        return [dict(row) for row in rows]


def get_service_connection(
    connection_id: int,
    db_path: Optional[Path] = None,
) -> Optional[dict]:
    with get_connection(db_path) as connection:
        row = connection.execute(
            """
            SELECT
                sc.*,
                (
                    SELECT COUNT(*) FROM bills b
                    WHERE b.service_connection_id = sc.id
                ) AS bill_count
            FROM service_connections sc
            WHERE sc.id = ?
            """,
            (connection_id,),
        ).fetchone()
        return dict(row) if row else None


def update_service_connection(
    connection_id: int,
    fields_to_update: dict,
    db_path: Optional[Path] = None,
) -> dict:
    with get_connection(db_path) as connection:
        existing = connection.execute(
            "SELECT * FROM service_connections WHERE id = ?",
            (connection_id,),
        ).fetchone()
        if not existing:
            raise EntityNotFoundError(
                f"Service connection {connection_id} not found."
            )

        if "connection_label" in fields_to_update:
            new_label = (fields_to_update["connection_label"] or "").strip()
            if not new_label:
                raise ValueError("Connection label cannot be empty.")
        else:
            new_label = existing["connection_label"]

        new_provider = (
            _clean_optional_text(fields_to_update["provider"])
            if "provider" in fields_to_update
            else existing["provider"]
        )
        new_number = (
            _clean_optional_text(fields_to_update["service_connection_number"])
            if "service_connection_number" in fields_to_update
            else existing["service_connection_number"]
        )
        new_type = (
            _clean_optional_text(fields_to_update["connection_type"])
            if "connection_type" in fields_to_update
            else existing["connection_type"]
        )

        try:
            connection.execute(
                """
                UPDATE service_connections
                SET provider = ?,
                    service_connection_number = ?,
                    connection_label = ?,
                    connection_type = ?,
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (
                    new_provider,
                    new_number,
                    new_label,
                    new_type,
                    connection_id,
                ),
            )
        except sqlite3.IntegrityError as exc:
            if "UNIQUE constraint failed" in str(exc):
                raise DuplicateConnectionError(
                    "A connection with this provider and service number "
                    "already exists for this customer."
                ) from exc
            raise

        row = connection.execute(
            """
            SELECT
                sc.*,
                (
                    SELECT COUNT(*) FROM bills b
                    WHERE b.service_connection_id = sc.id
                ) AS bill_count
            FROM service_connections sc
            WHERE sc.id = ?
            """,
            (connection_id,),
        ).fetchone()
        return dict(row)


# ---------------------------------------------------------------------------
# Bills
# ---------------------------------------------------------------------------


def validate_bill_association(
    connection: sqlite3.Connection,
    customer_id: Optional[int],
    service_connection_id: Optional[int],
) -> None:
    if service_connection_id is not None and customer_id is None:
        raise AssociationMismatchError(
            "A customer must be explicitly selected when assigning a bill "
            "to a service connection."
        )

    if customer_id is not None:
        customer = connection.execute(
            "SELECT id FROM customers WHERE id = ?",
            (customer_id,),
        ).fetchone()
        if not customer:
            raise EntityNotFoundError(f"Customer {customer_id} not found.")

    if service_connection_id is not None:
        svc = connection.execute(
            "SELECT id, customer_id FROM service_connections WHERE id = ?",
            (service_connection_id,),
        ).fetchone()
        if not svc:
            raise EntityNotFoundError(
                f"Service connection {service_connection_id} not found."
            )
        if svc["customer_id"] != customer_id:
            raise AssociationMismatchError(
                "The selected service connection does not belong to "
                "the selected customer."
            )


def save_bill(
    extracted_fields: dict,
    filename: str,
    extraction_job_id: Optional[str] = None,
    customer_id: Optional[int] = None,
    service_connection_id: Optional[int] = None,
    billing_period_start: Optional[str] = None,
    billing_period_end: Optional[str] = None,
    bill_date: Optional[str] = None,
    due_date: Optional[str] = None,
    verification_status: Optional[str] = None,
    supersedes_bill_id: Optional[int] = None,
    revision_reason: Optional[str] = None,
    db_path: Optional[Path] = None,
) -> dict:
    with get_connection(db_path) as connection:
        validate_bill_association(
            connection, customer_id, service_connection_id
        )

        if supersedes_bill_id is not None:
            if supersedes_bill_id <= 0:
                raise ValueError("supersedes_bill_id must be a positive bill ID.")
            if customer_id is None or service_connection_id is None:
                raise AssociationMismatchError(
                    "Customer and service connection must be selected when "
                    "saving a revised bill."
                )
            orig = connection.execute(
                """
                SELECT
                    id,
                    customer_id,
                    service_connection_id,
                    verification_status,
                    COALESCE(is_superseded, 0) AS is_superseded
                FROM bills
                WHERE id = ?
                """,
                (supersedes_bill_id,),
            ).fetchone()
            if orig is None:
                raise EntityNotFoundError(
                    f"Original bill {supersedes_bill_id} to supersede was not found."
                )
            if (
                orig["verification_status"] == "legacy_unassigned"
                or orig["customer_id"] != customer_id
                or orig["service_connection_id"] != service_connection_id
            ):
                raise AssociationMismatchError(
                    "A revised bill can only supersede a bill belonging to the "
                    "same customer and service connection."
                )
            if orig["is_superseded"] == 1:
                raise AlreadySupersededError(
                    f"Original bill {supersedes_bill_id} has already been "
                    "superseded and cannot be superseded again."
                )

        if extraction_job_id:
            existing = connection.execute(
                """
                SELECT id FROM bills
                WHERE extraction_job_id = ?
                """,
                (extraction_job_id,),
            ).fetchone()

            if existing:
                raise DuplicateBillError(
                    "This extracted bill has already been saved."
                )

        if verification_status is None:
            resolved_status = (
                "unverified"
                if (customer_id is not None and service_connection_id is not None)
                else "unassigned"
            )
        else:
            resolved_status = verification_status

        cleaned_reason = (
            revision_reason.strip()
            if isinstance(revision_reason, str) and revision_reason.strip()
            else None
        )

        cursor = connection.execute(
            """
            INSERT INTO bills (
                bill_id,
                provider,
                billing_days,
                total_units,
                bill_amount,
                meter_reading_start,
                meter_reading_end,
                filename,
                extraction_job_id,
                customer_id,
                service_connection_id,
                billing_period_start,
                billing_period_end,
                bill_date,
                due_date,
                verification_status,
                supersedes_bill_id,
                is_superseded,
                revision_reason
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?)
            """,
            (
                extracted_fields.get("bill_id"),
                extracted_fields.get("provider"),
                extracted_fields.get("billing_days"),
                extracted_fields.get("total_units"),
                extracted_fields.get("bill_amount"),
                extracted_fields.get("meter_reading_start"),
                extracted_fields.get("meter_reading_end"),
                filename,
                extraction_job_id,
                customer_id,
                service_connection_id,
                billing_period_start,
                billing_period_end,
                bill_date,
                due_date,
                resolved_status,
                supersedes_bill_id,
                cleaned_reason,
            ),
        )

        if supersedes_bill_id is not None:
            # Mark original bill superseded ONLY after explicit user confirmation.
            # Original row and all its extracted values remain intact for audit.
            connection.execute(
                """
                UPDATE bills
                SET is_superseded = 1
                WHERE id = ?
                """,
                (supersedes_bill_id,),
            )

        saved = connection.execute(
            "SELECT * FROM bills WHERE id = ?",
            (cursor.lastrowid,),
        ).fetchone()

        return dict(saved)


def update_saved_bill(
    bill_id: int,
    customer_id: int,
    service_connection_id: int,
    expected_row_version: int,
    fields_to_update: dict,
    db_path: Optional[Path] = None,
) -> dict:
    """
    Safely edit allowed fields of an active (non-legacy, non-superseded)
    saved bill using atomic optimistic concurrency (row_version CAS).

    - Provider and ownership/audit fields are strictly immutable.
    - Omitted fields are preserved; explicit None clears the column to NULL.
    - Duplicate bill_id check runs within the same customer & connection,
      excluding legacy_unassigned, superseded bills, and the bill itself.
    - NOTE: customer_id / service_connection_id checks prevent accidental
      cross-connection corruption in local single-user mode and do NOT
      substitute for server-side authentication/authorization.
    """
    import datetime

    forbidden = [k for k in fields_to_update if k in IMMUTABLE_BILL_FIELDS]
    if forbidden:
        raise ValueError(
            f"Field(s) cannot be modified via edit endpoint: {', '.join(sorted(forbidden))}."
        )

    unknown = [k for k in fields_to_update if k not in EDITABLE_BILL_FIELDS]
    if unknown:
        raise ValueError(
            f"Unsupported field(s) in update payload: {', '.join(sorted(unknown))}."
        )

    def _check_iso_date(label: str, raw_val):
        if raw_val is None:
            return None
        if not isinstance(raw_val, str):
            raise ValueError(f"{label} must be an ISO date string (YYYY-MM-DD) or null.")
        cleaned = raw_val.strip()
        if cleaned == "":
            return None
        if len(cleaned) != 10:
            raise ValueError(f"{label} must be in YYYY-MM-DD format.")
        try:
            return datetime.date.fromisoformat(cleaned).isoformat()
        except ValueError as exc:
            raise ValueError(f"{label} must be a valid calendar date (YYYY-MM-DD).") from exc

    with get_connection(db_path) as connection:
        existing_row = connection.execute(
            "SELECT * FROM bills WHERE id = ?",
            (bill_id,),
        ).fetchone()
        if existing_row is None:
            raise EntityNotFoundError(f"Saved bill {bill_id} not found.")

        existing = dict(existing_row)

        if (
            existing.get("verification_status") == "legacy_unassigned"
            or existing.get("customer_id") is None
            or existing.get("service_connection_id") is None
        ):
            raise AssociationMismatchError(
                "Legacy unassigned bills cannot be edited here."
            )

        if (
            existing["customer_id"] != customer_id
            or existing["service_connection_id"] != service_connection_id
        ):
            raise AssociationMismatchError(
                "This bill does not belong to the selected customer and "
                "service connection."
            )

        if (existing.get("is_superseded") or 0) == 1:
            raise BillSupersededEditError(
                "Superseded bills are read-only for audit history."
            )

        current_version = existing.get("row_version") or 1
        if current_version != expected_row_version:
            raise StaleBillUpdateError(
                "This bill was updated elsewhere. Refresh and try again."
            )

        merged = {field: existing.get(field) for field in EDITABLE_BILL_FIELDS}

        # Validate and apply provided fields
        if "bill_id" in fields_to_update:
            raw_bid = fields_to_update["bill_id"]
            if raw_bid is None:
                merged["bill_id"] = None
            elif not isinstance(raw_bid, str):
                raise ValueError("bill_id must be a string or null.")
            else:
                trimmed = raw_bid.strip()
                if not trimmed:
                    raise ValueError(
                        "bill_id cannot be empty. Omit the field to keep it "
                        "unchanged or send null to clear it."
                    )
                if len(trimmed) > MAX_BILL_ID_LENGTH:
                    raise ValueError(
                        f"bill_id cannot exceed {MAX_BILL_ID_LENGTH} characters."
                    )
                dup_rows = connection.execute(
                    """
                    SELECT id FROM bills
                    WHERE customer_id = ?
                      AND service_connection_id = ?
                      AND id != ?
                      AND verification_status != 'legacy_unassigned'
                      AND COALESCE(is_superseded, 0) = 0
                      AND bill_id IS NOT NULL
                      AND UPPER(TRIM(bill_id)) = UPPER(?)
                    ORDER BY id ASC
                    """,
                    (customer_id, service_connection_id, bill_id, trimmed),
                ).fetchall()
                if dup_rows:
                    conflict_ids = [r["id"] for r in dup_rows]
                    raise DuplicateBillIdentifierError(
                        f"Another active bill on this service connection "
                        f"already uses bill_id '{trimmed}'.",
                        conflicting_bill_ids=conflict_ids,
                    )
                merged["bill_id"] = trimmed

        for num_field in (
            "billing_days",
            "total_units",
            "bill_amount",
            "meter_reading_start",
            "meter_reading_end",
        ):
            if num_field in fields_to_update:
                val = fields_to_update[num_field]
                if val is not None:
                    if num_field == "billing_days":
                        if not isinstance(val, int) or isinstance(val, bool) or val <= 0:
                            raise ValueError("billing_days must be a positive whole number or null.")
                    else:
                        if not isinstance(val, (int, float)) or isinstance(val, bool) or val < 0:
                            raise ValueError(f"{num_field} must be a non-negative number or null.")
                merged[num_field] = val

        for date_field in (
            "billing_period_start",
            "billing_period_end",
            "bill_date",
            "due_date",
        ):
            if date_field in fields_to_update:
                merged[date_field] = _check_iso_date(
                    date_field, fields_to_update[date_field]
                )

        if merged["total_units"] is None and merged["bill_amount"] is None:
            raise ValueError(
                "At least total_units or bill_amount must remain set."
            )

        if merged["billing_period_start"] and merged["billing_period_end"]:
            if merged["billing_period_end"] < merged["billing_period_start"]:
                raise ValueError(
                    "billing_period_end cannot be earlier than billing_period_start."
                )

        cursor = connection.execute(
            """
            UPDATE bills
            SET bill_id = ?,
                billing_days = ?,
                total_units = ?,
                bill_amount = ?,
                meter_reading_start = ?,
                meter_reading_end = ?,
                billing_period_start = ?,
                billing_period_end = ?,
                bill_date = ?,
                due_date = ?,
                row_version = row_version + 1,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
              AND customer_id = ?
              AND service_connection_id = ?
              AND COALESCE(is_superseded, 0) = 0
              AND row_version = ?
            """,
            (
                merged["bill_id"],
                merged["billing_days"],
                merged["total_units"],
                merged["bill_amount"],
                merged["meter_reading_start"],
                merged["meter_reading_end"],
                merged["billing_period_start"],
                merged["billing_period_end"],
                merged["bill_date"],
                merged["due_date"],
                bill_id,
                customer_id,
                service_connection_id,
                expected_row_version,
            ),
        )

        if cursor.rowcount == 0:
            raise StaleBillUpdateError(
                "This bill was updated elsewhere. Refresh and try again."
            )

        updated = connection.execute(
            "SELECT * FROM bills WHERE id = ?",
            (bill_id,),
        ).fetchone()
        return dict(updated)


def get_bill_by_id(
    bill_id: int,
    db_path: Optional[Path] = None,
) -> Optional[dict]:
    with get_connection(db_path) as connection:
        row = connection.execute(
            "SELECT * FROM bills WHERE id = ?",
            (bill_id,),
        ).fetchone()
        return dict(row) if row else None


def get_all_bills(
    customer_id: Optional[int] = None,
    service_connection_id: Optional[int] = None,
    legacy_only: bool = False,
    include_superseded: bool = True,
    db_path: Optional[Path] = None,
) -> list[dict]:
    with get_connection(db_path) as connection:
        clauses: list[str] = []
        params: list = []

        if legacy_only:
            clauses.append(
                "(verification_status = 'legacy_unassigned' "
                "OR service_connection_id IS NULL)"
            )
        else:
            if customer_id is not None:
                clauses.append("customer_id = ?")
                params.append(customer_id)
            if service_connection_id is not None:
                clauses.append("service_connection_id = ?")
                params.append(service_connection_id)
            if not include_superseded:
                clauses.append("COALESCE(is_superseded, 0) = 0")

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = connection.execute(
            f"""
            SELECT * FROM bills
            {where_sql}
            ORDER BY created_at DESC, id DESC
            """,
            params,
        ).fetchall()

        return [dict(row) for row in rows]


def get_latest_bill(
    service_connection_id: Optional[int] = None,
    db_path: Optional[Path] = None,
) -> Optional[dict]:
    with get_connection(db_path) as connection:
        if service_connection_id is not None:
            row = connection.execute(
                """
                SELECT * FROM bills
                WHERE service_connection_id = ?
                  AND verification_status != 'legacy_unassigned'
                ORDER BY created_at DESC, id DESC
                LIMIT 1
                """,
                (service_connection_id,),
            ).fetchone()
        else:
            row = connection.execute(
                """
                SELECT * FROM bills
                ORDER BY created_at DESC, id DESC
                LIMIT 1
                """
            ).fetchone()

        return dict(row) if row else None


def get_previous_bill(
    current_database_id: int,
    db_path: Optional[Path] = None,
) -> Optional[dict]:
    """
    Return the immediately preceding bill belonging strictly to the SAME
    customer_id AND service_connection_id. Returns None for legacy/unassigned
    bills or when no earlier bill exists for that connection.
    """
    with get_connection(db_path) as connection:
        current = connection.execute(
            """
            SELECT id, customer_id, service_connection_id, verification_status
            FROM bills
            WHERE id = ?
            """,
            (current_database_id,),
        ).fetchone()

        if not current:
            return None

        if (
            current["customer_id"] is None
            or current["service_connection_id"] is None
            or current["verification_status"] == "legacy_unassigned"
        ):
            return None

        row = connection.execute(
            """
            SELECT * FROM bills
            WHERE id < ?
              AND customer_id = ?
              AND service_connection_id = ?
              AND verification_status != 'legacy_unassigned'
            ORDER BY id DESC
            LIMIT 1
            """,
            (
                current_database_id,
                current["customer_id"],
                current["service_connection_id"],
            ),
        ).fetchone()

        return dict(row) if row else None
