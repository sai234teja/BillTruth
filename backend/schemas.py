from typing import Optional, Literal
from pydantic import BaseModel, ConfigDict, Field


class ElectricityBill(BaseModel):
    bill_id: Optional[str] = None
    provider: Optional[str] = None
    billing_days: Optional[int] = Field(default=None, gt=0)
    total_units: Optional[float] = Field(default=None, ge=0)
    bill_amount: Optional[float] = Field(default=None, ge=0)
    meter_reading_start: Optional[float] = None
    meter_reading_end: Optional[float] = None
    billing_period_start: Optional[str] = None
    billing_period_end: Optional[str] = None
    bill_date: Optional[str] = None
    due_date: Optional[str] = None


class BillComparisonRequest(BaseModel):
    previous_bill: ElectricityBill
    current_bill: ElectricityBill


class BillComparisonResponse(BaseModel):
    previous_billing_period: Optional[str] = None
    current_billing_period: Optional[str] = None
    previous_daily_usage: Optional[float] = None
    current_daily_usage: Optional[float] = None
    daily_usage_change_percent: Optional[float] = None
    total_units_change: Optional[float] = None
    total_units_change_percent: Optional[float] = None
    bill_amount_change: Optional[float] = None
    bill_amount_change_percent: Optional[float] = None
    billing_days_change: Optional[int] = None
    previous_meter_delta: Optional[float] = None
    current_meter_delta: Optional[float] = None
    meter_delta_change: Optional[float] = None
    verification_flags: list[str]


class BillExplanationRequest(BillComparisonRequest):
    language: Literal["te", "hi", "en"] = "te"


class SaveBillRequest(BaseModel):
    extracted_fields: ElectricityBill
    filename: str
    extraction_job_id: Optional[str] = None
    customer_id: Optional[int] = None
    service_connection_id: Optional[int] = None
    billing_period_start: Optional[str] = None
    billing_period_end: Optional[str] = None
    bill_date: Optional[str] = None
    due_date: Optional[str] = None
    allow_revised: bool = False
    supersedes_bill_id: Optional[int] = None
    revision_reason: Optional[str] = Field(default=None, max_length=300)


class CustomerCreateRequest(BaseModel):
    display_name: str = Field(..., min_length=1, max_length=120)
    notes: Optional[str] = Field(default=None, max_length=500)


class CustomerUpdateRequest(BaseModel):
    display_name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    notes: Optional[str] = Field(default=None, max_length=500)


class CustomerResponse(BaseModel):
    id: int
    display_name: str
    notes: Optional[str] = None
    connection_count: int = 0
    bill_count: int = 0
    created_at: str
    updated_at: str


class ServiceConnectionCreateRequest(BaseModel):
    connection_label: str = Field(..., min_length=1, max_length=120)
    provider: Optional[str] = Field(default=None, max_length=120)
    service_connection_number: Optional[str] = Field(default=None, max_length=120)
    connection_type: Optional[str] = Field(default=None, max_length=60)


class ServiceConnectionUpdateRequest(BaseModel):
    connection_label: Optional[str] = Field(default=None, min_length=1, max_length=120)
    provider: Optional[str] = Field(default=None, max_length=120)
    service_connection_number: Optional[str] = Field(default=None, max_length=120)
    connection_type: Optional[str] = Field(default=None, max_length=60)


class ServiceConnectionResponse(BaseModel):
    id: int
    customer_id: int
    provider: Optional[str] = None
    service_connection_number: Optional[str] = None
    connection_label: str
    connection_type: Optional[str] = None
    bill_count: int = 0
    created_at: str
    updated_at: str


class ConnectionMatchRequest(BaseModel):
    usc_number: Optional[str] = None
    service_connection_number: Optional[str] = None
    provider: Optional[str] = None
    connection_type: Optional[str] = None


class ConnectionMatchCandidate(BaseModel):
    connection_id: int
    customer_id: int
    customer_name: str
    connection_label: str
    provider_raw: Optional[str] = None
    provider_normalized: Optional[str] = None
    service_connection_number_raw: Optional[str] = None
    service_connection_number_normalized: Optional[str] = None
    connection_type: Optional[str] = None
    matched_on: str
    provider_status: str


class ConnectionMatchResponse(BaseModel):
    status: Literal[
        "exact_match",
        "ambiguous_match",
        "provider_mismatch",
        "missing_identifier",
        "no_match",
    ]
    confidence: Literal["high", "medium", "low", "none"]
    requires_confirmation: bool
    reason: str
    raw_identifiers: dict[str, Optional[str]]
    normalized_identifiers: dict[str, Optional[str]]
    suggested_connection: Optional[ConnectionMatchCandidate] = None
    candidates: list[ConnectionMatchCandidate]


class AnalyticsOverlapItem(BaseModel):
    bill_a_id: int
    bill_b_id: int
    overlap_type: Literal["confirmed_overlap", "possible_overlap"]
    reason: str
    affected_years: list[int]


class AnalyticsMonthExtreme(BaseModel):
    month: str
    label: str
    value: float


class AnalyticsPeriodGroupTotals(BaseModel):
    months_with_data: int
    total_units: Optional[float] = None
    total_bill_amount: Optional[float] = None
    avg_monthly_units: Optional[float] = None
    avg_monthly_bill_amount: Optional[float] = None


class AnalyticsMonthEntry(BaseModel):
    month: str
    label: str
    has_bill: bool
    bill_count: int
    bill_ids: list[int]
    total_units: Optional[float] = None
    bill_amount: Optional[float] = None
    billing_days: Optional[int] = None
    daily_avg_units: Optional[float] = None
    mom_units_change: Optional[float] = None
    mom_units_change_percent: Optional[float] = None
    mom_amount_change: Optional[float] = None
    mom_amount_change_percent: Optional[float] = None
    date_source: Optional[str] = None
    has_incomplete_period: bool
    has_overlap_warning: bool
    overlap_type: Optional[str] = None
    conflicting_bill_ids: list[int]
    is_reliable: bool


class AnalyticsYearlySummary(BaseModel):
    totals_reliable: bool
    is_partial_year: bool
    months_with_data: int
    months_missing: int
    complete_period_totals: AnalyticsPeriodGroupTotals
    incomplete_period_totals: AnalyticsPeriodGroupTotals
    highest_consumption_month: Optional[AnalyticsMonthExtreme] = None
    lowest_consumption_month: Optional[AnalyticsMonthExtreme] = None
    highest_spending_month: Optional[AnalyticsMonthExtreme] = None
    lowest_spending_month: Optional[AnalyticsMonthExtreme] = None


class AnalyticsTrends(BaseModel):
    available: bool
    reason: str
    units_direction: Optional[str] = None
    amount_direction: Optional[str] = None


class MonthlyAnalyticsResponse(BaseModel):
    customer_id: int
    service_connection_id: int
    selected_year: Optional[int] = None
    available_years: list[int]
    unreliable_years: list[int]
    total_active_bills: int
    dated_bills_count: int
    bill_date_only_count: int
    bill_date_only_bills: list[dict]
    undated_bills_count: int
    undated_bills: list[dict]
    invalid_period_count: int
    invalid_period_bills: list[dict]
    excluded_superseded_count: int
    data_completeness: str
    global_overlaps: list[AnalyticsOverlapItem]
    overlapping_bill_ids: list[int]
    months: list[AnalyticsMonthEntry]
    yearly_summary: AnalyticsYearlySummary
    trends: AnalyticsTrends
    notices: list[str]


class UpdateSavedBillRequest(BaseModel):
    """
    PATCH payload for editing an active saved bill.
    - provider and all ownership/audit fields are immutable (extra='forbid').
    - Omitted fields remain unchanged; explicit null clears the field.
    - Note: customer_id / service_connection_id checks prevent accidental
      corruption in local single-user mode and are NOT authentication or
      authorization.
    """
    model_config = ConfigDict(extra="forbid")

    customer_id: int = Field(..., gt=0)
    service_connection_id: int = Field(..., gt=0)
    expected_row_version: int = Field(..., ge=1)

    bill_id: Optional[str] = None
    billing_days: Optional[int] = Field(default=None, gt=0)
    total_units: Optional[float] = Field(default=None, ge=0)
    bill_amount: Optional[float] = Field(default=None, ge=0)
    meter_reading_start: Optional[float] = Field(default=None, ge=0)
    meter_reading_end: Optional[float] = Field(default=None, ge=0)
    billing_period_start: Optional[str] = None
    billing_period_end: Optional[str] = None
    bill_date: Optional[str] = None
    due_date: Optional[str] = None
