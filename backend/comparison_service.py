from datetime import date
from pathlib import Path
from typing import Optional

from calculator import compare_bills
from database import get_connection
from schemas import BillComparisonRequest, ElectricityBill

FIRST_BILL_MESSAGE = "Your first bill is saved. Upload your next bill to compare."


def parse_iso_date(value: Optional[str]) -> Optional[date]:
    if not value:
        return None
    cleaned = str(value).strip()
    if len(cleaned) >= 10:
        cleaned = cleaned[:10]
    try:
        return date.fromisoformat(cleaned)
    except ValueError:
        return None


def get_bill_sort_date(bill: dict) -> Optional[date]:
    for key in ("billing_period_end", "bill_date", "billing_period_start"):
        parsed = parse_iso_date(bill.get(key))
        if parsed is not None:
            return parsed
    return None


def billing_periods_overlap(bill_a: dict, bill_b: dict) -> bool:
    a_start = parse_iso_date(bill_a.get("billing_period_start"))
    a_end = parse_iso_date(bill_a.get("billing_period_end"))
    b_start = parse_iso_date(bill_b.get("billing_period_start"))
    b_end = parse_iso_date(bill_b.get("billing_period_end"))

    if a_start and a_end and b_start and b_end:
        return a_start <= b_end and b_start <= a_end
    # Partial period fallback: exact matching endpoint on either side
    if a_end and b_end and a_end == b_end:
        return True
    if a_start and b_start and a_start == b_start:
        return True
    return False


def detect_soft_duplicates(
    customer_id: Optional[int],
    service_connection_id: Optional[int],
    bill_id: Optional[str] = None,
    billing_period_start: Optional[str] = None,
    billing_period_end: Optional[str] = None,
    db_path: Optional[Path] = None,
) -> list[dict]:
    """
    Detect potential duplicate or overlapping bills within the SAME
    customer_id and service_connection_id. Never flags legacy/unassigned bills
    or bills from other connections.
    """
    if customer_id is None or service_connection_id is None:
        return []

    norm_bill_id = bill_id.strip().upper() if isinstance(bill_id, str) and bill_id.strip() else None
    candidate_probe = {
        "billing_period_start": billing_period_start,
        "billing_period_end": billing_period_end,
    }

    with get_connection(db_path) as connection:
        rows = connection.execute(
            """
            SELECT * FROM bills
            WHERE customer_id = ?
              AND service_connection_id = ?
              AND verification_status != 'legacy_unassigned'
              AND COALESCE(is_superseded, 0) = 0
            ORDER BY id DESC
            """,
            (customer_id, service_connection_id),
        ).fetchall()

    matches: list[dict] = []
    for row in rows:
        item = dict(row)
        reasons: list[str] = []

        existing_bill_id = (
            item["bill_id"].strip().upper()
            if isinstance(item.get("bill_id"), str) and item["bill_id"].strip()
            else None
        )
        if norm_bill_id and existing_bill_id and norm_bill_id == existing_bill_id:
            reasons.append("same_bill_id")

        if billing_periods_overlap(item, candidate_probe):
            reasons.append("overlapping_billing_period")

        if reasons:
            matches.append({"bill": item, "reasons": reasons})

    return matches


def _to_electricity_bill(record: dict) -> ElectricityBill:
    return ElectricityBill(
        **{
            key: record.get(key)
            for key in ElectricityBill.model_fields
        }
    )


def compare_saved_bill_safe(
    current_bill_id: int,
    previous_bill_id: Optional[int] = None,
    db_path: Optional[Path] = None,
) -> dict:
    """
    Safely compare a saved bill against an eligible previous bill belonging
    strictly to the EXACT same customer_id AND service_connection_id.

    Ordering & safety rules:
    - Never compares legacy/unassigned bills.
    - Never compares a bill against itself.
    - First bill returns comparison_status='first_bill' and FIRST_BILL_MESSAGE.
    - Prefers billing period/date ordering (never blindly assumes latest DB id).
    - Flags overlapping billing periods for user confirmation.
    - When billing dates are missing or ordering is uncertain, returns
      comparison_status='uncertain_order' with candidate_bills instead of
      guessing.
    """
    with get_connection(db_path) as connection:
        current_row = connection.execute(
            "SELECT * FROM bills WHERE id = ?",
            (current_bill_id,),
        ).fetchone()

        if current_row is None:
            return {
                "found": False,
                "comparison_status": "not_found",
                "comparison_available": False,
                "message": "Saved bill not found.",
                "current_bill": None,
                "previous_bill": None,
                "candidate_bills": [],
                "comparison": None,
            }

        current_record = dict(current_row)

        if (
            current_record.get("verification_status") == "legacy_unassigned"
            or current_record.get("customer_id") is None
            or current_record.get("service_connection_id") is None
        ):
            return {
                "found": True,
                "comparison_status": "unassigned",
                "comparison_available": False,
                "message": (
                    "This bill is not assigned to a customer and service "
                    "connection, so it cannot be compared."
                ),
                "current_bill": current_record,
                "previous_bill": None,
                "candidate_bills": [],
                "comparison": None,
            }

        other_rows = connection.execute(
            """
            SELECT * FROM bills
            WHERE customer_id = ?
              AND service_connection_id = ?
              AND id != ?
              AND verification_status != 'legacy_unassigned'
              AND COALESCE(is_superseded, 0) = 0
            ORDER BY id DESC
            """,
            (
                current_record["customer_id"],
                current_record["service_connection_id"],
                current_bill_id,
            ),
        ).fetchall()

    # Never allow comparing a revised bill against its own superseded original
    superseded_target_id = current_record.get("supersedes_bill_id")
    other_bills = [
        dict(row)
        for row in other_rows
        if row["id"] != superseded_target_id
    ]

    # First bill for this connection — never compare, never explain
    if not other_bills:
        return {
            "found": True,
            "comparison_status": "first_bill",
            "comparison_available": False,
            "message": FIRST_BILL_MESSAGE,
            "current_bill": current_record,
            "previous_bill": None,
            "candidate_bills": [],
            "comparison": None,
        }

    # Explicit user-selected previous bill
    if previous_bill_id is not None:
        if previous_bill_id == current_bill_id:
            return {
                "found": True,
                "comparison_status": "invalid_selection",
                "comparison_available": False,
                "message": "A bill cannot be compared against itself.",
                "current_bill": current_record,
                "previous_bill": None,
                "candidate_bills": other_bills,
                "comparison": None,
            }

        if superseded_target_id is not None and previous_bill_id == superseded_target_id:
            return {
                "found": True,
                "comparison_status": "invalid_selection",
                "comparison_available": False,
                "message": "A revised bill cannot be compared against the bill it supersedes.",
                "current_bill": current_record,
                "previous_bill": None,
                "candidate_bills": other_bills,
                "comparison": None,
            }

        selected_prev = next(
            (b for b in other_bills if b["id"] == previous_bill_id),
            None,
        )
        if selected_prev is None:
            return {
                "found": True,
                "comparison_status": "invalid_selection",
                "comparison_available": False,
                "message": (
                    "The selected previous bill does not belong to the same "
                    "customer and service connection."
                ),
                "current_bill": current_record,
                "previous_bill": None,
                "candidate_bills": other_bills,
                "comparison": None,
            }

        comparison = compare_bills(
            BillComparisonRequest(
                previous_bill=_to_electricity_bill(selected_prev),
                current_bill=_to_electricity_bill(current_record),
            )
        )
        return {
            "found": True,
            "comparison_status": "compared",
            "comparison_available": True,
            "message": "Comparison completed for the same service connection.",
            "current_bill": current_record,
            "previous_bill": selected_prev,
            "candidate_bills": other_bills,
            "comparison": comparison.model_dump(),
        }

    # Detect overlapping billing periods before auto-selecting
    overlapping = [
        b for b in other_bills if billing_periods_overlap(current_record, b)
    ]
    if overlapping:
        return {
            "found": True,
            "comparison_status": "overlap_detected",
            "comparison_available": False,
            "message": (
                "An overlapping billing period was found on this connection. "
                "Please choose which bill to compare against."
            ),
            "current_bill": current_record,
            "previous_bill": None,
            "candidate_bills": other_bills,
            "comparison": None,
        }

    current_date = get_bill_sort_date(current_record)

    # Missing billing dates: NEVER guess using latest DB id
    if current_date is None:
        return {
            "found": True,
            "comparison_status": "uncertain_order",
            "comparison_available": False,
            "message": (
                "Billing dates are missing, so the previous bill order cannot "
                "be determined safely. Please select the previous bill to compare."
            ),
            "current_bill": current_record,
            "previous_bill": None,
            "candidate_bills": other_bills,
            "comparison": None,
        }

    earlier_dated = []
    undated_others = []
    for bill in other_bills:
        bill_date = get_bill_sort_date(bill)
        if bill_date is None:
            undated_others.append(bill)
        elif bill_date < current_date:
            earlier_dated.append((bill_date, bill["id"], bill))

    if not earlier_dated:
        if undated_others:
            return {
                "found": True,
                "comparison_status": "uncertain_order",
                "comparison_available": False,
                "message": (
                    "Earlier bills are missing billing dates. Please select "
                    "which bill to compare against."
                ),
                "current_bill": current_record,
                "previous_bill": None,
                "candidate_bills": other_bills,
                "comparison": None,
            }
        return {
            "found": True,
            "comparison_status": "no_earlier_bill",
            "comparison_available": False,
            "message": (
                "No earlier bill was found for this service connection. "
                "You can select another bill manually to compare if needed."
            ),
            "current_bill": current_record,
            "previous_bill": None,
            "candidate_bills": other_bills,
            "comparison": None,
        }

    # Pick the most recent strictly earlier bill by billing date
    earlier_dated.sort(key=lambda item: (item[0], item[1]), reverse=True)
    previous_record = earlier_dated[0][2]

    comparison = compare_bills(
        BillComparisonRequest(
            previous_bill=_to_electricity_bill(previous_record),
            current_bill=_to_electricity_bill(current_record),
        )
    )

    return {
        "found": True,
        "comparison_status": "compared",
        "comparison_available": True,
        "message": "Comparison completed using verified billing-date order.",
        "current_bill": current_record,
        "previous_bill": previous_record,
        "candidate_bills": other_bills,
        "comparison": comparison.model_dump(),
    }
