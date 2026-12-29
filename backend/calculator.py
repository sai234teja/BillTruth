from typing import Optional

from schemas import BillComparisonRequest, BillComparisonResponse, ElectricityBill


def percentage_change(previous: float, current: float) -> Optional[float]:
    if previous == 0:
        return None
    return round(((current - previous) / previous) * 100, 2)


def format_billing_period(bill: ElectricityBill) -> Optional[str]:
    if bill.billing_period_start and bill.billing_period_end:
        return f"{bill.billing_period_start} to {bill.billing_period_end}"
    if bill.billing_period_end:
        return f"Ending {bill.billing_period_end}"
    if bill.bill_date:
        return f"Bill date {bill.bill_date}"
    if bill.billing_period_start:
        return f"Starting {bill.billing_period_start}"
    return None


def _meter_delta(bill: ElectricityBill) -> Optional[float]:
    if (
        bill.meter_reading_start is None
        or bill.meter_reading_end is None
        or bill.meter_reading_start < 0
        or bill.meter_reading_end < 0
    ):
        return None
    delta = bill.meter_reading_end - bill.meter_reading_start
    if delta < 0:
        return None
    return round(delta, 2)


def compare_bills(data: BillComparisonRequest) -> BillComparisonResponse:
    previous = data.previous_bill
    current = data.current_bill

    previous_daily = None
    current_daily = None
    daily_change = None

    if (
        previous.total_units is not None
        and previous.billing_days is not None
        and previous.billing_days > 0
        and current.total_units is not None
        and current.billing_days is not None
        and current.billing_days > 0
    ):
        previous_daily = previous.total_units / previous.billing_days
        current_daily = current.total_units / current.billing_days
        daily_change = percentage_change(previous_daily, current_daily)

    units_change = None
    units_change_percent = None

    if previous.total_units is not None and current.total_units is not None:
        units_change = round(current.total_units - previous.total_units, 2)
        units_change_percent = percentage_change(
            previous.total_units, current.total_units
        )

    amount_change = None
    amount_change_percent = None

    if previous.bill_amount is not None and current.bill_amount is not None:
        amount_change = round(current.bill_amount - previous.bill_amount, 2)
        amount_change_percent = percentage_change(
            previous.bill_amount, current.bill_amount
        )

    billing_days_change = None
    if previous.billing_days is not None and current.billing_days is not None:
        billing_days_change = current.billing_days - previous.billing_days

    prev_meter_delta = _meter_delta(previous)
    curr_meter_delta = _meter_delta(current)
    meter_delta_change = None
    if prev_meter_delta is not None and curr_meter_delta is not None:
        meter_delta_change = round(curr_meter_delta - prev_meter_delta, 2)

    flags: list[str] = []

    if daily_change is not None and daily_change > 0:
        flags.append("DAILY_CONSUMPTION_INCREASED")

    if units_change is None:
        flags.append("UNITS_DATA_MISSING")
    elif previous.total_units == 0 and units_change_percent is None:
        flags.append("ZERO_PREVIOUS_UNITS_PERCENT_UNAVAILABLE")

    if amount_change is None:
        flags.append("BILL_AMOUNT_DATA_MISSING")
    elif previous.bill_amount == 0 and amount_change_percent is None:
        flags.append("ZERO_PREVIOUS_AMOUNT_PERCENT_UNAVAILABLE")

    if billing_days_change is None:
        flags.append("BILLING_DAYS_REQUIRE_VERIFICATION")

    if previous.provider is None or current.provider is None:
        flags.append("PROVIDER_REQUIRES_VERIFICATION")
    elif previous.provider != current.provider:
        flags.append("PROVIDER_DIFFERENCE_OR_UNKNOWN")

    if (
        previous.meter_reading_start is None
        or previous.meter_reading_end is None
        or current.meter_reading_start is None
        or current.meter_reading_end is None
    ):
        flags.append("METER_READINGS_REQUIRE_VERIFICATION")

    flags.append("TARIFF_RULES_NOT_YET_VERIFIED")

    return BillComparisonResponse(
        previous_billing_period=format_billing_period(previous),
        current_billing_period=format_billing_period(current),
        previous_daily_usage=(
            round(previous_daily, 2) if previous_daily is not None else None
        ),
        current_daily_usage=(
            round(current_daily, 2) if current_daily is not None else None
        ),
        daily_usage_change_percent=daily_change,
        total_units_change=units_change,
        total_units_change_percent=units_change_percent,
        bill_amount_change=amount_change,
        bill_amount_change_percent=amount_change_percent,
        billing_days_change=billing_days_change,
        previous_meter_delta=prev_meter_delta,
        current_meter_delta=curr_meter_delta,
        meter_delta_change=meter_delta_change,
        verification_flags=flags,
    )
