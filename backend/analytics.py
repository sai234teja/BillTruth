from datetime import date
from pathlib import Path
from typing import Optional

from comparison_service import parse_iso_date
from database import (
    AssociationMismatchError,
    EntityNotFoundError,
    get_connection,
)

MONTH_LABELS = [
    "Jan", "Feb", "Mar", "Apr", "May", "Jun",
    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
]


def _pct_change(previous: Optional[float], current: Optional[float]) -> Optional[float]:
    if previous is None or current is None or previous == 0:
        return None
    return round(((current - previous) / previous) * 100, 2)


def _bill_touched_years(item: dict) -> set[int]:
    years: set[int] = set()
    if item["start_date"] is not None:
        years.add(item["start_date"].year)
    if item["end_date"] is not None:
        years.add(item["end_date"].year)
    years.add(item["attribution_year"])
    return years


def _classify_bill_dates(row: dict) -> dict:
    """
    Classify a bill strictly by billing_period_start / billing_period_end.
    NEVER uses created_at, due_date, or bill_date for consumption-month
    attribution.
    """
    start_d = parse_iso_date(row.get("billing_period_start"))
    end_d = parse_iso_date(row.get("billing_period_end"))
    bill_d = parse_iso_date(row.get("bill_date"))

    if start_d and end_d:
        if end_d < start_d:
            return {
                "category": "invalid_period",
                "bill": row,
                "start_date": start_d,
                "end_date": end_d,
                "bill_date": bill_d,
            }
        return {
            "category": "attributed",
            "date_source": "billing_period_complete",
            "has_incomplete_period": False,
            "attribution_year": end_d.year,
            "attribution_month": end_d.month,
            "month_key": f"{end_d.year:04d}-{end_d.month:02d}",
            "bill": row,
            "start_date": start_d,
            "end_date": end_d,
            "bill_date": bill_d,
        }

    if end_d and not start_d:
        return {
            "category": "attributed",
            "date_source": "period_end_only",
            "has_incomplete_period": True,
            "attribution_year": end_d.year,
            "attribution_month": end_d.month,
            "month_key": f"{end_d.year:04d}-{end_d.month:02d}",
            "bill": row,
            "start_date": None,
            "end_date": end_d,
            "bill_date": bill_d,
        }

    if start_d and not end_d:
        return {
            "category": "attributed",
            "date_source": "period_start_only",
            "has_incomplete_period": True,
            "attribution_year": start_d.year,
            "attribution_month": start_d.month,
            "month_key": f"{start_d.year:04d}-{start_d.month:02d}",
            "bill": row,
            "start_date": start_d,
            "end_date": None,
            "bill_date": bill_d,
        }

    if bill_d:
        return {
            "category": "bill_date_only",
            "bill": row,
            "bill_date": bill_d,
        }

    return {
        "category": "undated",
        "bill": row,
    }


def _detect_pair_overlap(a: dict, b: dict) -> Optional[tuple[str, str]]:
    """
    Compare two attributed bills globally across all years.
    Returns (overlap_type, reason) or None.
      - overlap_type: "confirmed_overlap" | "possible_overlap"
    """
    a_s: Optional[date] = a["start_date"]
    a_e: Optional[date] = a["end_date"]
    b_s: Optional[date] = b["start_date"]
    b_e: Optional[date] = b["end_date"]

    # Case 1: Both complete intervals
    if a_s and a_e and b_s and b_e:
        if a_s <= b_e and b_s <= a_e:
            return ("confirmed_overlap", "overlapping_interval")
        return None

    # Case 2: Exact endpoint match when at least one is partial
    if a_e and b_e and a_e == b_e:
        return ("confirmed_overlap", "matching_period_end")
    if a_s and b_s and a_s == b_s:
        return ("confirmed_overlap", "matching_period_start")

    # Case 3: Known endpoint falls inside the other's complete interval
    if a_s and a_e:
        known = b_e or b_s
        if known and a_s <= known <= a_e:
            return ("confirmed_overlap", "endpoint_inside_interval")
    if b_s and b_e:
        known = a_e or a_s
        if known and b_s <= known <= b_e:
            return ("confirmed_overlap", "endpoint_inside_interval")

    # Case 4: Same attributed month with at least one partial period -> cannot prove non-overlap
    if a["month_key"] == b["month_key"]:
        return ("possible_overlap", "incomplete_period_same_month")

    # Case 5: Partial period has a missing endpoint that could overlap another
    # bill in the immediately adjacent month (e.g. end-only vs start-only or
    # missing bound facing the other bill).
    a_month_idx = a["attribution_year"] * 12 + a["attribution_month"]
    b_month_idx = b["attribution_year"] * 12 + b["attribution_month"]
    if abs(a_month_idx - b_month_idx) == 1:
        return ("possible_overlap", "incomplete_period_uncertainty")

    return None


def _summarize_period_group(items: list[dict]) -> dict:
    units_vals = [
        item["total_units"] for item in items if item["total_units"] is not None
    ]
    amount_vals = [
        item["bill_amount"] for item in items if item["bill_amount"] is not None
    ]
    return {
        "months_with_data": len(items),
        "total_units": round(sum(units_vals), 2) if units_vals else None,
        "total_bill_amount": round(sum(amount_vals), 2) if amount_vals else None,
        "avg_monthly_units": (
            round(sum(units_vals) / len(units_vals), 2) if units_vals else None
        ),
        "avg_monthly_bill_amount": (
            round(sum(amount_vals) / len(amount_vals), 2) if amount_vals else None
        ),
    }


def _compute_trend_direction(values: list[float]) -> Optional[str]:
    if len(values) < 2:
        return None
    deltas = [values[i] - values[i - 1] for i in range(1, len(values))]
    if all(d == 0 for d in deltas):
        return "stable"
    if all(d >= 0 for d in deltas) and any(d > 0 for d in deltas):
        return "increasing"
    if all(d <= 0 for d in deltas) and any(d < 0 for d in deltas):
        return "decreasing"
    return "mixed"


def _slim_excluded_bill(bill: dict) -> dict:
    return {
        "id": bill["id"],
        "filename": bill["filename"],
        "bill_id": bill.get("bill_id"),
        "bill_date": bill.get("bill_date"),
        "billing_period_start": bill.get("billing_period_start"),
        "billing_period_end": bill.get("billing_period_end"),
        "total_units": bill.get("total_units"),
        "bill_amount": bill.get("bill_amount"),
    }


def get_monthly_analytics(
    customer_id: int,
    service_connection_id: int,
    year: Optional[int] = None,
    db_path: Optional[Path] = None,
) -> dict:
    with get_connection(db_path) as connection:
        customer = connection.execute(
            "SELECT id FROM customers WHERE id = ?",
            (customer_id,),
        ).fetchone()
        if not customer:
            raise EntityNotFoundError(f"Customer {customer_id} not found.")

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

        rows = connection.execute(
            """
            SELECT * FROM bills
            WHERE customer_id = ?
              AND service_connection_id = ?
              AND verification_status != 'legacy_unassigned'
            ORDER BY id ASC
            """,
            (customer_id, service_connection_id),
        ).fetchall()

    all_rows = [dict(r) for r in rows]
    superseded_rows = [r for r in all_rows if (r.get("is_superseded") or 0) == 1]
    active_rows = [r for r in all_rows if (r.get("is_superseded") or 0) == 0]

    attributed: list[dict] = []
    bill_date_only_bills: list[dict] = []
    undated_bills: list[dict] = []
    invalid_period_bills: list[dict] = []

    for row in active_rows:
        classified = _classify_bill_dates(row)
        cat = classified["category"]
        if cat == "attributed":
            attributed.append(classified)
        elif cat == "bill_date_only":
            bill_date_only_bills.append(_slim_excluded_bill(row))
        elif cat == "invalid_period":
            invalid_period_bills.append(_slim_excluded_bill(row))
        else:
            undated_bills.append(_slim_excluded_bill(row))

    # Global pairwise overlap detection across ALL active attributed bills and ALL years
    global_overlaps: list[dict] = []
    confirmed_overlap_bill_ids: set[int] = set()
    possible_overlap_bill_ids: set[int] = set()
    bill_conflicts: dict[int, set[int]] = {}
    unreliable_years: set[int] = set()

    for i in range(len(attributed)):
        for j in range(i + 1, len(attributed)):
            a = attributed[i]
            b = attributed[j]
            hit = _detect_pair_overlap(a, b)
            if hit is None:
                continue
            overlap_type, reason = hit
            a_id = a["bill"]["id"]
            b_id = b["bill"]["id"]
            touched = sorted(_bill_touched_years(a) | _bill_touched_years(b))
            for yr in touched:
                unreliable_years.add(yr)

            global_overlaps.append(
                {
                    "bill_a_id": a_id,
                    "bill_b_id": b_id,
                    "overlap_type": overlap_type,
                    "reason": reason,
                    "affected_years": touched,
                }
            )
            bill_conflicts.setdefault(a_id, set()).add(b_id)
            bill_conflicts.setdefault(b_id, set()).add(a_id)
            if overlap_type == "confirmed_overlap":
                confirmed_overlap_bill_ids.update([a_id, b_id])
            else:
                possible_overlap_bill_ids.update([a_id, b_id])

    all_overlapping_bill_ids = sorted(
        confirmed_overlap_bill_ids | possible_overlap_bill_ids
    )

    available_years = sorted(
        {item["attribution_year"] for item in attributed},
        reverse=True,
    )
    selected_year = (
        year if year is not None else (available_years[0] if available_years else None)
    )

    # Notices
    notices: list[str] = []
    if bill_date_only_bills:
        notices.append(
            f"{len(bill_date_only_bills)} bill(s) have only a bill date (no billing period) "
            "and are excluded from consumption-month charts."
        )
    if undated_bills:
        notices.append(
            f"{len(undated_bills)} active bill(s) are missing billing dates and "
            "are excluded from monthly charts."
        )
    if invalid_period_bills:
        notices.append(
            f"{len(invalid_period_bills)} active bill(s) have an invalid date range "
            "and are excluded from monthly charts."
        )
    if superseded_rows:
        notices.append(
            f"{len(superseded_rows)} superseded bill(s) are excluded to prevent double counting."
        )

    year_items = (
        [i for i in attributed if i["attribution_year"] == selected_year]
        if selected_year is not None
        else []
    )
    year_overlaps = [
        o for o in global_overlaps if selected_year in o["affected_years"]
    ] if selected_year is not None else []
    totals_reliable = (selected_year is not None) and (
        selected_year not in unreliable_years
    )

    if year_overlaps:
        affected_ids = sorted(
            {o["bill_a_id"] for o in year_overlaps}
            | {o["bill_b_id"] for o in year_overlaps}
        )
        notices.append(
            f"Overlapping or uncertain billing periods detected for bill IDs "
            f"{affected_ids}. Monthly and yearly aggregates are suppressed until resolved."
        )

    # Build 12 monthly slots for selected_year
    months: list[dict] = []
    by_month: dict[int, list[dict]] = {m: [] for m in range(1, 13)}
    for item in year_items:
        by_month[item["attribution_month"]].append(item)

    reliable_complete_months: list[dict] = []
    reliable_incomplete_months: list[dict] = []

    for m_num in range(1, 13):
        m_items = by_month[m_num]
        month_key = (
            f"{selected_year:04d}-{m_num:02d}"
            if selected_year is not None
            else f"----{m_num:02d}"
        )
        label = MONTH_LABELS[m_num - 1]

        if not m_items:
            months.append(
                {
                    "month": month_key,
                    "label": label,
                    "has_bill": False,
                    "bill_count": 0,
                    "bill_ids": [],
                    "total_units": None,
                    "bill_amount": None,
                    "billing_days": None,
                    "daily_avg_units": None,
                    "mom_units_change": None,
                    "mom_units_change_percent": None,
                    "mom_amount_change": None,
                    "mom_amount_change_percent": None,
                    "date_source": None,
                    "has_incomplete_period": False,
                    "has_overlap_warning": False,
                    "overlap_type": None,
                    "conflicting_bill_ids": [],
                    "is_reliable": True,
                }
            )
            continue

        bill_ids = [i["bill"]["id"] for i in m_items]
        has_incomplete = any(i["has_incomplete_period"] for i in m_items)
        conflict_ids = sorted(
            {
                other_id
                for bid in bill_ids
                for other_id in bill_conflicts.get(bid, set())
            }
        )
        has_confirmed = any(bid in confirmed_overlap_bill_ids for bid in bill_ids)
        has_possible = any(bid in possible_overlap_bill_ids for bid in bill_ids)
        # Multiple bills in the same month are only safe if zero overlaps/uncertainty exist
        has_conflict = has_confirmed or has_possible or (len(m_items) > 1 and has_incomplete)
        overlap_type = (
            "confirmed_overlap"
            if has_confirmed
            else ("possible_overlap" if (has_possible or (len(m_items) > 1 and has_incomplete)) else None)
        )

        is_reliable = not has_conflict
        date_source = (
            m_items[0]["date_source"] if len(m_items) == 1 else "multiple_periods"
        )

        if not is_reliable:
            total_units = None
            bill_amount = None
            billing_days = None
            daily_avg = None
        else:
            units_list = [
                i["bill"]["total_units"]
                for i in m_items
                if i["bill"]["total_units"] is not None
            ]
            amount_list = [
                i["bill"]["bill_amount"]
                for i in m_items
                if i["bill"]["bill_amount"] is not None
            ]
            days_list = [
                i["bill"]["billing_days"]
                for i in m_items
                if i["bill"]["billing_days"] is not None
                and i["bill"]["billing_days"] > 0
            ]
            total_units = round(sum(units_list), 2) if units_list else None
            bill_amount = round(sum(amount_list), 2) if amount_list else None
            billing_days = (
                sum(days_list)
                if len(days_list) == len(m_items) and days_list
                else None
            )
            daily_avg = (
                round(total_units / billing_days, 2)
                if total_units is not None
                and billing_days is not None
                and billing_days > 0
                else None
            )

        month_entry = {
            "month": month_key,
            "label": label,
            "has_bill": True,
            "bill_count": len(m_items),
            "bill_ids": bill_ids,
            "total_units": total_units,
            "bill_amount": bill_amount,
            "billing_days": billing_days,
            "daily_avg_units": daily_avg,
            "mom_units_change": None,
            "mom_units_change_percent": None,
            "mom_amount_change": None,
            "mom_amount_change_percent": None,
            "date_source": date_source,
            "has_incomplete_period": has_incomplete,
            "has_overlap_warning": has_conflict,
            "overlap_type": overlap_type,
            "conflicting_bill_ids": conflict_ids,
            "is_reliable": is_reliable,
        }
        months.append(month_entry)

        if is_reliable:
            if has_incomplete:
                reliable_incomplete_months.append(month_entry)
            else:
                reliable_complete_months.append(month_entry)

    # Month-on-month changes ONLY between adjacent attributed reliable months
    prev_reliable: Optional[dict] = None
    for entry in months:
        if not entry["has_bill"]:
            prev_reliable = None
            continue
        if not entry["is_reliable"]:
            prev_reliable = None
            continue
        if prev_reliable is not None:
            if (
                prev_reliable["total_units"] is not None
                and entry["total_units"] is not None
            ):
                entry["mom_units_change"] = round(
                    entry["total_units"] - prev_reliable["total_units"], 2
                )
                entry["mom_units_change_percent"] = _pct_change(
                    prev_reliable["total_units"], entry["total_units"]
                )
            if (
                prev_reliable["bill_amount"] is not None
                and entry["bill_amount"] is not None
            ):
                entry["mom_amount_change"] = round(
                    entry["bill_amount"] - prev_reliable["bill_amount"], 2
                )
                entry["mom_amount_change_percent"] = _pct_change(
                    prev_reliable["bill_amount"], entry["bill_amount"]
                )
        prev_reliable = entry

    months_with_data = sum(1 for m in months if m["has_bill"])
    complete_summary = (
        _summarize_period_group(reliable_complete_months)
        if totals_reliable
        else _summarize_period_group([])
    )
    incomplete_summary = (
        _summarize_period_group(reliable_incomplete_months)
        if totals_reliable
        else _summarize_period_group([])
    )

    # High / low & trends only from reliable complete periods (never combined blindly)
    if totals_reliable and reliable_complete_months:
        with_units = [
            m for m in reliable_complete_months if m["total_units"] is not None
        ]
        with_amount = [
            m for m in reliable_complete_months if m["bill_amount"] is not None
        ]
        highest_units = max(with_units, key=lambda m: m["total_units"]) if with_units else None
        lowest_units = min(with_units, key=lambda m: m["total_units"]) if with_units else None
        highest_amount = max(with_amount, key=lambda m: m["bill_amount"]) if with_amount else None
        lowest_amount = min(with_amount, key=lambda m: m["bill_amount"]) if with_amount else None

        high_low = {
            "highest_consumption_month": (
                {"month": highest_units["month"], "label": highest_units["label"], "value": highest_units["total_units"]}
                if highest_units
                else None
            ),
            "lowest_consumption_month": (
                {"month": lowest_units["month"], "label": lowest_units["label"], "value": lowest_units["total_units"]}
                if lowest_units
                else None
            ),
            "highest_spending_month": (
                {"month": highest_amount["month"], "label": highest_amount["label"], "value": highest_amount["bill_amount"]}
                if highest_amount
                else None
            ),
            "lowest_spending_month": (
                {"month": lowest_amount["month"], "label": lowest_amount["label"], "value": lowest_amount["bill_amount"]}
                if lowest_amount
                else None
            ),
        }

        units_seq = [m["total_units"] for m in with_units]
        amount_seq = [m["bill_amount"] for m in with_amount]
        if len(reliable_complete_months) >= 2:
            trends = {
                "available": True,
                "reason": "Calculated from complete, non-overlapping billing periods only.",
                "units_direction": _compute_trend_direction(units_seq),
                "amount_direction": _compute_trend_direction(amount_seq),
            }
        else:
            trends = {
                "available": False,
                "reason": "At least 2 complete, non-overlapping billing periods are required for trends.",
                "units_direction": None,
                "amount_direction": None,
            }
    else:
        high_low = {
            "highest_consumption_month": None,
            "lowest_consumption_month": None,
            "highest_spending_month": None,
            "lowest_spending_month": None,
        }
        trends = {
            "available": False,
            "reason": (
                "Totals and trends are suppressed due to overlapping or uncertain billing periods."
                if year_overlaps
                else "At least 2 complete, non-overlapping billing periods are required for trends."
            ),
            "units_direction": None,
            "amount_direction": None,
        }

    if not active_rows:
        completeness = "no_bills"
    elif not attributed:
        completeness = "insufficient_dates"
    elif year_overlaps:
        completeness = "overlap_conflict"
    elif months_with_data < 12:
        completeness = "partial_year"
    else:
        completeness = "complete_year"

    return {
        "customer_id": customer_id,
        "service_connection_id": service_connection_id,
        "selected_year": selected_year,
        "available_years": available_years,
        "unreliable_years": sorted(unreliable_years),
        "total_active_bills": len(active_rows),
        "dated_bills_count": len(attributed),
        "bill_date_only_count": len(bill_date_only_bills),
        "bill_date_only_bills": bill_date_only_bills,
        "undated_bills_count": len(undated_bills),
        "undated_bills": undated_bills,
        "invalid_period_count": len(invalid_period_bills),
        "invalid_period_bills": invalid_period_bills,
        "excluded_superseded_count": len(superseded_rows),
        "data_completeness": completeness,
        "global_overlaps": global_overlaps,
        "overlapping_bill_ids": all_overlapping_bill_ids,
        "months": months,
        "yearly_summary": {
            "totals_reliable": totals_reliable,
            "is_partial_year": months_with_data < 12,
            "months_with_data": months_with_data,
            "months_missing": 12 - months_with_data,
            "complete_period_totals": complete_summary,
            "incomplete_period_totals": incomplete_summary,
            **high_low,
        },
        "trends": trends,
        "notices": notices,
    }
