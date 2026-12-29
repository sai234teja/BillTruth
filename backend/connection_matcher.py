import re
from pathlib import Path
from typing import Optional

from database import get_connection

# Known Telangana DISCOM alias normalization.
# Original raw OCR value is ALWAYS preserved separately.
PROVIDER_ALIASES: dict[str, str] = {
    "TSNPDCL": "TGNPDCL",
    "TGNPDCL": "TGNPDCL",
    "NPDCL": "TGNPDCL",
    "TSSPDCL": "TGSPDCL",
    "TGSPDCL": "TGSPDCL",
    "SPDCL": "TGSPDCL",
}

_NON_ALNUM_RE = re.compile(r"[^A-Z0-9]+")


def normalize_provider(raw: Optional[str]) -> Optional[str]:
    """
    Normalize a DISCOM / provider name for matching while preserving the raw
    string separately. Returns None if blank or unavailable.
    """
    if raw is None:
        return None
    cleaned = _NON_ALNUM_RE.sub("", str(raw).strip().upper())
    if not cleaned:
        return None
    return PROVIDER_ALIASES.get(cleaned, cleaned)


def normalize_identifier(raw: Optional[str]) -> Optional[str]:
    """
    Normalize a USC / service connection / consumer number for matching
    by uppercasing and stripping whitespace and punctuation separators.
    Returns None if empty or unavailable.
    """
    if raw is None:
        return None
    cleaned = _NON_ALNUM_RE.sub("", str(raw).strip().upper())
    return cleaned if cleaned else None


def _build_candidate_dict(row, matched_on: str, provider_status: str) -> dict:
    return {
        "connection_id": row["id"],
        "customer_id": row["customer_id"],
        "customer_name": row["customer_name"],
        "connection_label": row["connection_label"],
        "provider_raw": row["provider"],
        "provider_normalized": normalize_provider(row["provider"]),
        "service_connection_number_raw": row["service_connection_number"],
        "service_connection_number_normalized": normalize_identifier(
            row["service_connection_number"]
        ),
        "connection_type": row["connection_type"],
        "matched_on": matched_on,
        "provider_status": provider_status,
    }


def match_service_connection(
    usc_number: Optional[str] = None,
    service_connection_number: Optional[str] = None,
    provider: Optional[str] = None,
    connection_type: Optional[str] = None,
    db_path: Optional[Path] = None,
) -> dict:
    """
    Conservatively match extracted bill identifiers against existing
    service_connections.

    Rules:
    - Never matches on customer name, provider alone, bill amount, or units.
    - Never auto-assigns: requires_confirmation is always True.
    - Never silently creates customers or connections.
    - Exact identifier + exact normalized provider match on a single connection
      yields status='exact_match' with confidence='high'.
    - Multiple matches or missing provider yield status='ambiguous_match'.
    - Matching identifier with conflicting provider yields 'provider_mismatch'.
    - Missing identifier yields 'missing_identifier'.
    - Zero matches yield 'no_match'.
    """
    raw_identifiers = {
        "usc_number": (usc_number or "").strip() or None,
        "service_connection_number": (service_connection_number or "").strip() or None,
        "provider": (provider or "").strip() or None,
        "connection_type": (connection_type or "").strip() or None,
    }

    norm_usc = normalize_identifier(raw_identifiers["usc_number"])
    norm_scn = normalize_identifier(raw_identifiers["service_connection_number"])
    norm_provider = normalize_provider(raw_identifiers["provider"])

    normalized_identifiers = {
        "usc_number": norm_usc,
        "service_connection_number": norm_scn,
        "provider": norm_provider,
        "connection_type": (
            raw_identifiers["connection_type"].strip()
            if raw_identifiers["connection_type"]
            else None
        ),
    }

    # Build deduplicated list of (field_name, normalized_value) to match
    lookup_ids: list[tuple[str, str]] = []
    seen_values: set[str] = set()
    for field_name, norm_val in (
        ("usc_number", norm_usc),
        ("service_connection_number", norm_scn),
    ):
        if norm_val and norm_val not in seen_values:
            lookup_ids.append((field_name, norm_val))
            seen_values.add(norm_val)

    if not lookup_ids:
        return {
            "status": "missing_identifier",
            "confidence": "none",
            "requires_confirmation": True,
            "reason": (
                "No USC or service connection number could be verified from "
                "the bill. Please select the connection manually or create a "
                "new one."
            ),
            "raw_identifiers": raw_identifiers,
            "normalized_identifiers": normalized_identifiers,
            "suggested_connection": None,
            "candidates": [],
        }

    with get_connection(db_path) as connection:
        rows = connection.execute(
            """
            SELECT
                sc.id,
                sc.customer_id,
                c.display_name AS customer_name,
                sc.connection_label,
                sc.provider,
                sc.service_connection_number,
                sc.connection_type
            FROM service_connections sc
            INNER JOIN customers c ON c.id = sc.customer_id
            WHERE sc.service_connection_number IS NOT NULL
              AND TRIM(sc.service_connection_number) != ''
            ORDER BY sc.id ASC
            """
        ).fetchall()

    exact_matches: list[dict] = []
    unverified_provider_matches: list[dict] = []
    provider_mismatch_matches: list[dict] = []

    for row in rows:
        row_norm_id = normalize_identifier(row["service_connection_number"])
        if not row_norm_id:
            continue

        matched_field = next(
            (name for name, val in lookup_ids if val == row_norm_id),
            None,
        )
        if matched_field is None:
            continue

        row_norm_provider = normalize_provider(row["provider"])

        if norm_provider and row_norm_provider:
            if norm_provider == row_norm_provider:
                exact_matches.append(
                    _build_candidate_dict(row, matched_field, "matched")
                )
            else:
                provider_mismatch_matches.append(
                    _build_candidate_dict(row, matched_field, "mismatch")
                )
        else:
            unverified_provider_matches.append(
                _build_candidate_dict(row, matched_field, "unverified")
            )

    if len(exact_matches) == 1 and not unverified_provider_matches and not provider_mismatch_matches:
        suggested = exact_matches[0]
        return {
            "status": "exact_match",
            "confidence": "high",
            "requires_confirmation": True,
            "reason": (
                f"Matched {suggested['customer_name']} · "
                f"{suggested['connection_label']} on service identifier and "
                f"provider ({suggested['provider_normalized']}). Please confirm "
                "before saving."
            ),
            "raw_identifiers": raw_identifiers,
            "normalized_identifiers": normalized_identifiers,
            "suggested_connection": suggested,
            "candidates": exact_matches,
        }

    all_id_matches = (
        exact_matches + unverified_provider_matches + provider_mismatch_matches
    )

    if not all_id_matches:
        return {
            "status": "no_match",
            "confidence": "none",
            "requires_confirmation": True,
            "reason": (
                "No existing service connection matches the extracted "
                "identifier. Select an existing connection or create a new one."
            ),
            "raw_identifiers": raw_identifiers,
            "normalized_identifiers": normalized_identifiers,
            "suggested_connection": None,
            "candidates": [],
        }

    if len(exact_matches) == 0 and len(unverified_provider_matches) == 0:
        return {
            "status": "provider_mismatch",
            "confidence": "low",
            "requires_confirmation": True,
            "reason": (
                "Service identifier matched an existing connection, but the "
                "provider/DISCOM does not match. Please verify carefully before "
                "choosing a connection."
            ),
            "raw_identifiers": raw_identifiers,
            "normalized_identifiers": normalized_identifiers,
            "suggested_connection": None,
            "candidates": all_id_matches,
        }

    if len(all_id_matches) > 1:
        reason = (
            "Multiple existing connections matched this service identifier. "
            "Please explicitly choose the correct customer and connection."
        )
    else:
        reason = (
            "Service identifier matched an existing connection, but the "
            "provider/DISCOM could not be verified on both records. Please "
            "confirm explicitly before saving."
        )

    return {
        "status": "ambiguous_match",
        "confidence": "medium",
        "requires_confirmation": True,
        "reason": reason,
        "raw_identifiers": raw_identifiers,
        "normalized_identifiers": normalized_identifiers,
        "suggested_connection": None,
        "candidates": all_id_matches,
    }
