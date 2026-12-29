from typing import Optional

from fastapi import FastAPI, HTTPException, UploadFile, File, Form, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import httpx

from schemas import (
    BillComparisonRequest,
    BillComparisonResponse,
    BillExplanationRequest,
    SaveBillRequest,
    ElectricityBill,
    CustomerCreateRequest,
    CustomerUpdateRequest,
    CustomerResponse,
    ServiceConnectionCreateRequest,
    ServiceConnectionUpdateRequest,
    ServiceConnectionResponse,
    ConnectionMatchRequest,
    ConnectionMatchResponse,
    MonthlyAnalyticsResponse,
    UpdateSavedBillRequest,
)
from analytics import get_monthly_analytics
from calculator import compare_bills
from comparison_service import (
    compare_saved_bill_safe,
    detect_soft_duplicates,
    parse_iso_date,
)
from connection_matcher import match_service_connection
from sarvam_service import generate_explanation
from document_service import extract_electricity_bill
from database import (
    initialize_database,
    save_bill,
    get_all_bills,
    get_bill_by_id,
    get_previous_bill,
    create_customer,
    list_customers,
    get_customer,
    update_customer,
    create_service_connection,
    list_service_connections,
    get_service_connection,
    update_service_connection,
    DuplicateBillError,
    DuplicateConnectionError,
    EntityNotFoundError,
    AssociationMismatchError,
    AlreadySupersededError,
    BillSupersededEditError,
    StaleBillUpdateError,
    DuplicateBillIdentifierError,
    update_saved_bill,
)

app = FastAPI(
    title="BillTruth API",
    description="AI-powered electricity bill analysis",
    version="0.7.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

initialize_database()

MAX_FILE_SIZE = 20 * 1024 * 1024

SUPPORTED_TYPES = {
    ".pdf": "application/pdf",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".tif": "image/tiff",
    ".tiff": "image/tiff",
}


@app.get("/")
async def root():
    return {
        "message": "Welcome to BillTruth",
        "status": "running",
        "version": "0.7.0",
    }


@app.get("/health")
async def health():
    return {
        "status": "healthy",
        "service": "BillTruth Backend",
    }


# ---------------------------------------------------------------------------
# Customers
# ---------------------------------------------------------------------------


@app.post("/api/v1/customers", response_model=CustomerResponse, status_code=201)
async def create_customer_endpoint(data: CustomerCreateRequest):
    try:
        return create_customer(
            display_name=data.display_name,
            notes=data.notes,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/api/v1/customers")
async def list_customers_endpoint():
    customers = list_customers()
    return {
        "total": len(customers),
        "customers": customers,
    }


@app.get("/api/v1/customers/{customer_id}", response_model=CustomerResponse)
async def get_customer_endpoint(customer_id: int):
    customer = get_customer(customer_id)
    if customer is None:
        raise HTTPException(
            status_code=404,
            detail=f"Customer {customer_id} not found.",
        )
    return customer


@app.patch("/api/v1/customers/{customer_id}", response_model=CustomerResponse)
async def update_customer_endpoint(
    customer_id: int,
    data: CustomerUpdateRequest,
):
    update_notes = "notes" in data.model_fields_set
    try:
        return update_customer(
            customer_id=customer_id,
            display_name=data.display_name,
            notes=data.notes,
            update_notes=update_notes,
        )
    except EntityNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


# ---------------------------------------------------------------------------
# Service Connections
# ---------------------------------------------------------------------------


@app.post(
    "/api/v1/customers/{customer_id}/connections",
    response_model=ServiceConnectionResponse,
    status_code=201,
)
async def create_connection_endpoint(
    customer_id: int,
    data: ServiceConnectionCreateRequest,
):
    try:
        return create_service_connection(
            customer_id=customer_id,
            connection_label=data.connection_label,
            provider=data.provider,
            service_connection_number=data.service_connection_number,
            connection_type=data.connection_type,
        )
    except EntityNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except DuplicateConnectionError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/api/v1/customers/{customer_id}/connections")
async def list_connections_endpoint(customer_id: int):
    try:
        connections = list_service_connections(customer_id)
    except EntityNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))

    return {
        "customer_id": customer_id,
        "total": len(connections),
        "connections": connections,
    }


@app.get(
    "/api/v1/connections/{connection_id}",
    response_model=ServiceConnectionResponse,
)
async def get_connection_endpoint(connection_id: int):
    connection = get_service_connection(connection_id)
    if connection is None:
        raise HTTPException(
            status_code=404,
            detail=f"Service connection {connection_id} not found.",
        )
    return connection


@app.patch(
    "/api/v1/connections/{connection_id}",
    response_model=ServiceConnectionResponse,
)
async def update_connection_endpoint(
    connection_id: int,
    data: ServiceConnectionUpdateRequest,
):
    fields_to_update = data.model_dump(exclude_unset=True)
    try:
        return update_service_connection(
            connection_id=connection_id,
            fields_to_update=fields_to_update,
        )
    except EntityNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except DuplicateConnectionError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post(
    "/api/v1/connections/match",
    response_model=ConnectionMatchResponse,
)
async def match_connection_endpoint(data: ConnectionMatchRequest):
    return match_service_connection(
        usc_number=data.usc_number,
        service_connection_number=data.service_connection_number,
        provider=data.provider,
        connection_type=data.connection_type,
    )


@app.get(
    "/api/v1/analytics/monthly",
    response_model=MonthlyAnalyticsResponse,
)
async def monthly_analytics_endpoint(
    customer_id: int = Query(...),
    service_connection_id: int = Query(...),
    year: Optional[int] = Query(default=None),
):
    try:
        return get_monthly_analytics(
            customer_id=customer_id,
            service_connection_id=service_connection_id,
            year=year,
        )
    except EntityNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except AssociationMismatchError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


# ---------------------------------------------------------------------------
# Bills
# ---------------------------------------------------------------------------


@app.post(
    "/api/v1/bills/compare",
    response_model=BillComparisonResponse,
)
async def compare_electricity_bills(data: BillComparisonRequest):
    return compare_bills(data)


@app.post("/api/v1/bills/explain")
async def explain_electricity_bill(data: BillExplanationRequest):
    comparison = compare_bills(data).model_dump()

    try:
        explanation = await generate_explanation(
            comparison,
            data.language,
        )

    except httpx.HTTPStatusError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Sarvam API returned HTTP {exc.response.status_code}",
        )

    except (httpx.RequestError, RuntimeError, KeyError, ValueError):
        raise HTTPException(
            status_code=502,
            detail="Could not generate explanation from Sarvam.",
        )

    return {
        "model": "sarvam-105b",
        "language": data.language,
        "verified_comparison": comparison,
        "explanation": explanation,
    }


@app.post("/api/v1/bills/extract")
async def extract_bill(
    file: UploadFile = File(...),
    language: str = Form("en-IN"),
):
    filename = file.filename or "uploaded_document"

    extension = (
        "." + filename.rsplit(".", 1)[-1].lower()
        if "." in filename
        else ""
    )

    if extension not in SUPPORTED_TYPES:
        raise HTTPException(
            status_code=415,
            detail="Unsupported file. Upload PDF, JPG, JPEG, PNG or TIFF.",
        )

    if language not in {"en-IN", "te-IN", "hi-IN"}:
        raise HTTPException(
            status_code=400,
            detail="Unsupported document language.",
        )

    content = await file.read(MAX_FILE_SIZE + 1)

    if not content:
        raise HTTPException(
            status_code=400,
            detail="Uploaded file is empty.",
        )

    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=413,
            detail="File exceeds the 20 MB upload limit.",
        )

    try:
        return extract_electricity_bill(
            filename=filename,
            file_bytes=content,
            content_type=SUPPORTED_TYPES[extension],
            language=language,
        )

    except TimeoutError as exc:
        raise HTTPException(
            status_code=504,
            detail=str(exc),
        )

    except httpx.HTTPError:
        raise HTTPException(
            status_code=502,
            detail="Document extraction service request failed.",
        )

    except Exception:
        raise HTTPException(
            status_code=502,
            detail="Could not extract the uploaded document. Please try another file.",
        )

    finally:
        await file.close()


@app.post("/api/v1/bills/save")
async def save_extracted_bill(data: SaveBillRequest):
    fields = data.extracted_fields.model_dump()

    if (
        fields.get("total_units") is None
        and fields.get("bill_amount") is None
    ):
        raise HTTPException(
            status_code=400,
            detail="Bill cannot be saved without consumption or bill amount.",
        )

    resolved_start = data.billing_period_start or fields.get("billing_period_start")
    resolved_end = data.billing_period_end or fields.get("billing_period_end")
    resolved_bill_date = data.bill_date or fields.get("bill_date")
    resolved_due_date = data.due_date or fields.get("due_date")

    for label, raw_val in (
        ("billing_period_start", resolved_start),
        ("billing_period_end", resolved_end),
        ("bill_date", resolved_bill_date),
        ("due_date", resolved_due_date),
    ):
        if raw_val and parse_iso_date(raw_val) is None:
            raise HTTPException(
                status_code=400,
                detail=f"{label} must be a valid ISO date (YYYY-MM-DD).",
            )

    if resolved_start and resolved_end:
        if parse_iso_date(resolved_end) < parse_iso_date(resolved_start):
            raise HTTPException(
                status_code=400,
                detail="billing_period_end cannot be earlier than billing_period_start.",
            )

    if not data.allow_revised:
        soft_dupes = detect_soft_duplicates(
            customer_id=data.customer_id,
            service_connection_id=data.service_connection_id,
            bill_id=fields.get("bill_id"),
            billing_period_start=resolved_start,
            billing_period_end=resolved_end,
        )
        if soft_dupes:
            reasons = sorted(
                {reason for item in soft_dupes for reason in item["reasons"]}
            )
            conflicting_ids = [item["bill"]["id"] for item in soft_dupes]
            return JSONResponse(
                status_code=409,
                content={
                    "detail": (
                        "A similar or overlapping bill already exists on this "
                        f"service connection ({', '.join(reasons)}). "
                        "Confirm if you want to save this as a revised/corrected bill."
                    ),
                    "duplicate_detected": True,
                    "reasons": reasons,
                    "conflicting_bill_ids": conflicting_ids,
                },
            )

    try:
        saved = save_bill(
            extracted_fields=fields,
            filename=data.filename,
            extraction_job_id=data.extraction_job_id,
            customer_id=data.customer_id,
            service_connection_id=data.service_connection_id,
            billing_period_start=resolved_start,
            billing_period_end=resolved_end,
            bill_date=resolved_bill_date,
            due_date=resolved_due_date,
            supersedes_bill_id=data.supersedes_bill_id,
            revision_reason=data.revision_reason,
        )

        return {
            "message": "Bill saved successfully.",
            "bill": saved,
        }

    except EntityNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))

    except AlreadySupersededError as exc:
        raise HTTPException(status_code=409, detail=str(exc))

    except (AssociationMismatchError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    except DuplicateBillError as exc:
        raise HTTPException(status_code=409, detail=str(exc))

    except Exception:
        raise HTTPException(
            status_code=500,
            detail="Could not save this bill.",
        )


@app.patch("/api/v1/bills/{bill_id}")
async def update_saved_bill_endpoint(
    bill_id: int,
    data: UpdateSavedBillRequest,
):
    """
    Update editable fields on an active saved bill using optimistic concurrency.
    NOTE: customer_id / service_connection_id checks prevent accidental
    cross-connection edits in local single-user mode. Authentication and
    server-side ownership enforcement are NOT yet implemented.
    """
    fields_to_update = {
        key: getattr(data, key)
        for key in data.model_fields_set
        if key not in {"customer_id", "service_connection_id", "expected_row_version"}
    }

    try:
        updated = update_saved_bill(
            bill_id=bill_id,
            customer_id=data.customer_id,
            service_connection_id=data.service_connection_id,
            expected_row_version=data.expected_row_version,
            fields_to_update=fields_to_update,
        )
        return {
            "message": "Bill updated successfully.",
            "bill": updated,
        }
    except EntityNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except BillSupersededEditError as exc:
        return JSONResponse(
            status_code=409,
            content={"detail": str(exc), "conflict_type": "bill_superseded"},
        )
    except StaleBillUpdateError as exc:
        return JSONResponse(
            status_code=409,
            content={"detail": str(exc), "conflict_type": "stale_version"},
        )
    except DuplicateBillIdentifierError as exc:
        return JSONResponse(
            status_code=409,
            content={
                "detail": str(exc),
                "conflict_type": "duplicate_bill_id",
                "conflicting_bill_ids": exc.conflicting_bill_ids,
            },
        )
    except (AssociationMismatchError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/api/v1/bills")
async def bill_history(
    customer_id: Optional[int] = Query(default=None),
    service_connection_id: Optional[int] = Query(default=None),
    legacy_only: bool = Query(default=False),
    include_superseded: bool = Query(default=True),
):
    bills = get_all_bills(
        customer_id=customer_id,
        service_connection_id=service_connection_id,
        legacy_only=legacy_only,
        include_superseded=include_superseded,
    )

    return {
        "total": len(bills),
        "bills": bills,
    }


@app.get("/api/v1/bills/{bill_id}/compare")
async def compare_saved_bill(
    bill_id: int,
    previous_bill_id: Optional[int] = Query(default=None),
):
    result = compare_saved_bill_safe(
        current_bill_id=bill_id,
        previous_bill_id=previous_bill_id,
    )

    if not result["found"]:
        raise HTTPException(
            status_code=404,
            detail=result["message"],
        )

    if result["comparison_status"] == "invalid_selection":
        raise HTTPException(
            status_code=400,
            detail=result["message"],
        )

    return {
        "comparison_status": result["comparison_status"],
        "comparison_available": result["comparison_available"],
        "message": result["message"],
        "previous_bill": result["previous_bill"],
        "current_bill": result["current_bill"],
        "candidate_bills": result["candidate_bills"],
        "comparison": result["comparison"],
    }
