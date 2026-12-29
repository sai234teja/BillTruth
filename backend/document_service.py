
import datetime
import json
import os
import time

from dotenv import load_dotenv
from sarvamai import SarvamAI

from connection_matcher import match_service_connection

load_dotenv()

TERMINAL_STATUSES = {
    "completed",
    "partially_completed",
    "failed",
    "rejected",
}

BILL_SCHEMA = {
    "type": "object",
    "properties": {
        "bill_id": {
            "type": "string",
            "description": "Electricity bill number. Empty string if unavailable."
        },
        "provider": {
            "type": "string",
            "description": "Electricity distribution company name, such as TGSPDCL or TGNPDCL. Empty string if unavailable."
        },
        "billing_days": {
            "type": "string",
            "description": "Number of billing days explicitly printed on the bill. Empty string if unavailable."
        },
        "total_units": {
            "type": "string",
            "description": "Total electricity consumption in kWh or units. Empty string if unavailable."
        },
        "bill_amount": {
            "type": "string",
            "description": "Final payable bill amount in INR. Empty string if unavailable."
        },
        "meter_reading_start": {
            "type": "string",
            "description": "Previous or opening meter reading. Empty string if unavailable."
        },
        "meter_reading_end": {
            "type": "string",
            "description": "Current or closing meter reading. Empty string if unavailable."
        },
        "billing_period_start": {
            "type": "string",
            "description": "Start date of the billing period in YYYY-MM-DD format if explicitly printed. Empty string if unavailable."
        },
        "billing_period_end": {
            "type": "string",
            "description": "End date of the billing period in YYYY-MM-DD format if explicitly printed. Empty string if unavailable."
        },
        "bill_date": {
            "type": "string",
            "description": "Bill issue date in YYYY-MM-DD format if explicitly printed. Empty string if unavailable."
        },
        "due_date": {
            "type": "string",
            "description": "Payment due date in YYYY-MM-DD format if explicitly printed. Empty string if unavailable."
        },
        "usc_number": {
            "type": "string",
            "description": "Unique Service Connection (USC) number if explicitly printed on the bill. Empty string if unavailable."
        },
        "service_connection_number": {
            "type": "string",
            "description": "Service Connection Number / Consumer Number / SC No. if explicitly printed on the bill. Empty string if unavailable."
        },
        "connection_type": {
            "type": "string",
            "description": "Connection category or tariff type (e.g. Domestic, Commercial, LT-I) if explicitly printed. Empty string if unavailable."
        }
    }
}


def parse_iso_date_str(value):
    """Return strict ISO YYYY-MM-DD string or None. Never infer or guess dates."""
    if value is None:
        return None
    cleaned = str(value).strip()
    if not cleaned:
        return None
    candidate = cleaned[:10]
    try:
        parsed = datetime.date.fromisoformat(candidate)
        return parsed.isoformat()
    except ValueError:
        return None


def parse_number(value):
    """Convert extracted numeric text safely. Missing or invalid values become None."""

    if value is None:
        return None

    cleaned = str(value).strip()
    cleaned = cleaned.replace(",", "").replace("₹", "")

    if not cleaned:
        return None

    try:
        number = float(cleaned)

        if not number.is_integer():
            return number

        return int(number)

    except (ValueError, TypeError):
        return None


def extract_electricity_bill(
    filename: str,
    file_bytes: bytes,
    content_type: str,
    language: str = "en-IN",
):
    api_key = os.getenv("SARVAM_API_KEY")

    if not api_key:
        raise RuntimeError("Sarvam API key is not configured.")

    client = SarvamAI(api_subscription_key=api_key)

    job = client.doc_ai.extract(
        file=[
            (filename, file_bytes, content_type)
        ],
        schema=json.dumps(BILL_SCHEMA),
        language=language,
        output_format="json",
        mode="basic",
        auto_orient=True,
        instructions=(
            "Extract values exactly as printed on the electricity bill. "
            "Do not calculate, guess, or infer missing values. "
            "Return an empty string for unavailable fields. "
            "Preserve genuine zero values as '0'. "
            "Extract billing days only when explicitly available. "
            "Never treat the due date as the billing period. "
            "Extract total electricity consumption in kWh or units. "
            "Extract the final payable amount, not an intermediate charge. "
            "Extract meter readings only when explicitly printed. "
            "Extract billing_period_start, billing_period_end, bill_date, and due_date only when explicitly printed in ISO YYYY-MM-DD format. "
            "Never infer the billing period from bill_date or due_date. "
            "Extract USC number, service connection / consumer number, and connection type only when explicitly printed."
        ),
    )

    deadline = time.monotonic() + 180

    while time.monotonic() < deadline:
        status = client.doc_ai.get_status(job_id=job.job_id)

        if status.status in TERMINAL_STATUSES:
            break

        time.sleep(5)

    else:
        raise TimeoutError("Sarvam document extraction timed out.")

    if status.status not in {"completed", "partially_completed"}:
        raise RuntimeError(
            f"Document extraction failed with status: {status.status}"
        )

    result = client.doc_ai.get_results(job_id=job.job_id)

    raw_fields = result.result or {}

    extracted_fields = {
        "bill_id": raw_fields.get("bill_id") or None,
        "provider": raw_fields.get("provider") or None,
        "billing_days": parse_number(raw_fields.get("billing_days")),
        "total_units": parse_number(raw_fields.get("total_units")),
        "bill_amount": parse_number(raw_fields.get("bill_amount")),
        "meter_reading_start": parse_number(
            raw_fields.get("meter_reading_start")
        ),
        "meter_reading_end": parse_number(
            raw_fields.get("meter_reading_end")
        ),
        "billing_period_start": parse_iso_date_str(
            raw_fields.get("billing_period_start")
        ),
        "billing_period_end": parse_iso_date_str(
            raw_fields.get("billing_period_end")
        ),
        "bill_date": parse_iso_date_str(raw_fields.get("bill_date")),
        "due_date": parse_iso_date_str(raw_fields.get("due_date")),
    }

    missing_fields = [
        field
        for field, value in extracted_fields.items()
        if value is None
    ]

    connection_identifiers = {
        "usc_number": (raw_fields.get("usc_number") or "").strip() or None,
        "service_connection_number": (
            raw_fields.get("service_connection_number") or ""
        ).strip() or None,
        "provider": (raw_fields.get("provider") or "").strip() or None,
        "connection_type": (
            raw_fields.get("connection_type") or ""
        ).strip() or None,
    }

    connection_match = match_service_connection(
        usc_number=connection_identifiers["usc_number"],
        service_connection_number=connection_identifiers[
            "service_connection_number"
        ],
        provider=connection_identifiers["provider"],
        connection_type=connection_identifiers["connection_type"],
    )

    return {
        "job_id": job.job_id,
        "status": status.status,
        "extracted_fields": extracted_fields,
        "missing_fields": missing_fields,
        "connection_identifiers": connection_identifiers,
        "connection_match": connection_match,
        "annotations": result.annotations,
        "usage": (
            status.usage.model_dump()
            if status.usage
            else {}
        ),
    }
