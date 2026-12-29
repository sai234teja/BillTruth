const API_BASE_URL = "http://127.0.0.1:8000";

export type BillFields = {
  bill_id: string | null;
  provider: string | null;
  billing_days: number | null;
  total_units: number | null;
  bill_amount: number | null;
  meter_reading_start: number | null;
  meter_reading_end: number | null;
  billing_period_start?: string | null;
  billing_period_end?: string | null;
  bill_date?: string | null;
  due_date?: string | null;
};

export type Customer = {
  id: number;
  display_name: string;
  notes: string | null;
  connection_count: number;
  bill_count: number;
  created_at: string;
  updated_at: string;
};

export type ServiceConnection = {
  id: number;
  customer_id: number;
  provider: string | null;
  service_connection_number: string | null;
  connection_label: string;
  connection_type: string | null;
  bill_count: number;
  created_at: string;
  updated_at: string;
};

export type CustomersResponse = {
  total: number;
  customers: Customer[];
};

export type ConnectionsResponse = {
  customer_id: number;
  total: number;
  connections: ServiceConnection[];
};

export type ConnectionIdentifiers = {
  usc_number: string | null;
  service_connection_number: string | null;
  provider: string | null;
  connection_type: string | null;
};

export type ConnectionMatchCandidate = {
  connection_id: number;
  customer_id: number;
  customer_name: string;
  connection_label: string;
  provider_raw: string | null;
  provider_normalized: string | null;
  service_connection_number_raw: string | null;
  service_connection_number_normalized: string | null;
  connection_type: string | null;
  matched_on: string;
  provider_status: string;
};

export type ConnectionMatchStatus =
  | "exact_match"
  | "ambiguous_match"
  | "provider_mismatch"
  | "missing_identifier"
  | "no_match";

export type ConnectionMatchResult = {
  status: ConnectionMatchStatus;
  confidence: "high" | "medium" | "low" | "none";
  requires_confirmation: boolean;
  reason: string;
  raw_identifiers: Record<string, string | null>;
  normalized_identifiers: Record<string, string | null>;
  suggested_connection: ConnectionMatchCandidate | null;
  candidates: ConnectionMatchCandidate[];
};

export type ExtractedBill = {
  job_id: string;
  status: string;
  extracted_fields: BillFields;
  missing_fields: string[];
  connection_identifiers?: ConnectionIdentifiers;
  connection_match?: ConnectionMatchResult;
  annotations: Record<
    string,
    {
      confidence: number;
      sources: unknown[];
    }
  >;
  usage: {
    pages_total: number;
    pages_processed: number;
    pages_succeeded: number;
    pages_failed: number;
  };
};

export type SavedBill = BillFields & {
  id: number;
  filename: string;
  extraction_job_id: string | null;
  customer_id: number | null;
  service_connection_id: number | null;
  billing_period_start: string | null;
  billing_period_end: string | null;
  bill_date: string | null;
  due_date: string | null;
  verification_status: string | null;
  supersedes_bill_id?: number | null;
  is_superseded?: number;
  revision_reason?: string | null;
  row_version?: number;
  updated_at?: string | null;
  created_at: string;
};

export type BillComparison = {
  previous_billing_period: string | null;
  current_billing_period: string | null;
  previous_daily_usage: number | null;
  current_daily_usage: number | null;
  daily_usage_change_percent: number | null;
  total_units_change: number | null;
  total_units_change_percent: number | null;
  bill_amount_change: number | null;
  bill_amount_change_percent: number | null;
  billing_days_change: number | null;
  previous_meter_delta: number | null;
  current_meter_delta: number | null;
  meter_delta_change: number | null;
  verification_flags: string[];
};

export type HistoryResponse = {
  total: number;
  bills: SavedBill[];
};

export type SaveResponse = {
  message: string;
  bill: SavedBill;
};

export type SavedComparisonResponse = {
  comparison_status?: string;
  comparison_available: boolean;
  message: string;
  current_bill: SavedBill;
  previous_bill: SavedBill | null;
  candidate_bills?: SavedBill[];
  comparison: BillComparison | null;
};

export type ExplanationResponse = {
  model: string;
  language: string;
  verified_comparison: BillComparison;
  explanation: string;
};

export type AnalyticsOverlapItem = {
  bill_a_id: number;
  bill_b_id: number;
  overlap_type: "confirmed_overlap" | "possible_overlap";
  reason: string;
  affected_years: number[];
};

export type AnalyticsMonthExtreme = {
  month: string;
  label: string;
  value: number;
};

export type AnalyticsPeriodGroupTotals = {
  months_with_data: number;
  total_units: number | null;
  total_bill_amount: number | null;
  avg_monthly_units: number | null;
  avg_monthly_bill_amount: number | null;
};

export type AnalyticsMonthEntry = {
  month: string;
  label: string;
  has_bill: boolean;
  bill_count: number;
  bill_ids: number[];
  total_units: number | null;
  bill_amount: number | null;
  billing_days: number | null;
  daily_avg_units: number | null;
  mom_units_change: number | null;
  mom_units_change_percent: number | null;
  mom_amount_change: number | null;
  mom_amount_change_percent: number | null;
  date_source: string | null;
  has_incomplete_period: boolean;
  has_overlap_warning: boolean;
  overlap_type: string | null;
  conflicting_bill_ids: number[];
  is_reliable: boolean;
};

export type AnalyticsExcludedBill = {
  id: number;
  filename: string;
  bill_id: string | null;
  bill_date: string | null;
  billing_period_start: string | null;
  billing_period_end: string | null;
  total_units: number | null;
  bill_amount: number | null;
};

export type MonthlyAnalyticsResponse = {
  customer_id: number;
  service_connection_id: number;
  selected_year: number | null;
  available_years: number[];
  unreliable_years: number[];
  total_active_bills: number;
  dated_bills_count: number;
  bill_date_only_count: number;
  bill_date_only_bills: AnalyticsExcludedBill[];
  undated_bills_count: number;
  undated_bills: AnalyticsExcludedBill[];
  invalid_period_count: number;
  invalid_period_bills: AnalyticsExcludedBill[];
  excluded_superseded_count: number;
  data_completeness: string;
  global_overlaps: AnalyticsOverlapItem[];
  overlapping_bill_ids: number[];
  months: AnalyticsMonthEntry[];
  yearly_summary: {
    totals_reliable: boolean;
    is_partial_year: boolean;
    months_with_data: number;
    months_missing: number;
    complete_period_totals: AnalyticsPeriodGroupTotals;
    incomplete_period_totals: AnalyticsPeriodGroupTotals;
    highest_consumption_month: AnalyticsMonthExtreme | null;
    lowest_consumption_month: AnalyticsMonthExtreme | null;
    highest_spending_month: AnalyticsMonthExtreme | null;
    lowest_spending_month: AnalyticsMonthExtreme | null;
  };
  trends: {
    available: boolean;
    reason: string;
    units_direction: string | null;
    amount_direction: string | null;
  };
  notices: string[];
};

export class DuplicateConflictError extends Error {
  reasons: string[];
  conflictingBillIds: number[];

  constructor(
    message: string,
    reasons: string[] = [],
    conflictingBillIds: number[] = []
  ) {
    super(message);
    this.name = "DuplicateConflictError";
    this.reasons = reasons;
    this.conflictingBillIds = conflictingBillIds;
  }
}

export class BillUpdateConflictError extends Error {
  conflictType: string;
  conflictingBillIds: number[];

  constructor(
    message: string,
    conflictType: string,
    conflictingBillIds: number[] = []
  ) {
    super(message);
    this.name = "BillUpdateConflictError";
    this.conflictType = conflictType;
    this.conflictingBillIds = conflictingBillIds;
  }
}

async function handleResponse<T>(response: Response): Promise<T> {
  const data = await response.json().catch(() => null);

  if (!response.ok) {
    if (response.status === 409 && data?.duplicate_detected) {
      throw new DuplicateConflictError(
        data.detail || "A similar or overlapping bill already exists.",
        Array.isArray(data.reasons) ? data.reasons : [],
        Array.isArray(data.conflicting_bill_ids)
          ? data.conflicting_bill_ids
          : []
      );
    }
    if (response.status === 409 && data?.conflict_type) {
      throw new BillUpdateConflictError(
        data.detail || "Could not update this bill due to a conflict.",
        String(data.conflict_type),
        Array.isArray(data.conflicting_bill_ids)
          ? data.conflicting_bill_ids
          : []
      );
    }
    throw new Error(data?.detail || `Request failed: ${response.status}`);
  }

  return data as T;
}

export async function checkBackend() {
  const response = await fetch(`${API_BASE_URL}/health`);
  return handleResponse<{ status: string; service: string }>(response);
}

export async function getCustomers(): Promise<CustomersResponse> {
  const response = await fetch(`${API_BASE_URL}/api/v1/customers`);
  return handleResponse<CustomersResponse>(response);
}

export async function createCustomer(payload: {
  display_name: string;
  notes?: string;
}): Promise<Customer> {
  const response = await fetch(`${API_BASE_URL}/api/v1/customers`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  });
  return handleResponse<Customer>(response);
}

export async function getConnections(
  customerId: number
): Promise<ConnectionsResponse> {
  const response = await fetch(
    `${API_BASE_URL}/api/v1/customers/${customerId}/connections`
  );
  return handleResponse<ConnectionsResponse>(response);
}

export async function createConnection(
  customerId: number,
  payload: {
    connection_label: string;
    provider?: string;
    service_connection_number?: string;
    connection_type?: string;
  }
): Promise<ServiceConnection> {
  const response = await fetch(
    `${API_BASE_URL}/api/v1/customers/${customerId}/connections`,
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify(payload),
    }
  );
  return handleResponse<ServiceConnection>(response);
}

export async function matchConnection(
  payload: ConnectionIdentifiers
): Promise<ConnectionMatchResult> {
  const response = await fetch(`${API_BASE_URL}/api/v1/connections/match`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  });
  return handleResponse<ConnectionMatchResult>(response);
}

export async function extractBill(
  file: File,
  language: string,
  signal?: AbortSignal
): Promise<ExtractedBill> {
  const formData = new FormData();
  formData.append("file", file);
  formData.append("language", language);

  const response = await fetch(`${API_BASE_URL}/api/v1/bills/extract`, {
    method: "POST",
    body: formData,
    signal,
  });

  return handleResponse<ExtractedBill>(response);
}

export async function saveBill(
  extraction: ExtractedBill,
  filename: string,
  association?: {
    customer_id?: number;
    service_connection_id?: number;
  },
  editedFields?: BillFields,
  revisionOptions?: {
    allowRevised?: boolean;
    supersedesBillId?: number | null;
    revisionReason?: string;
  }
): Promise<SaveResponse> {
  const effectiveFields = editedFields ?? extraction.extracted_fields;
  const response = await fetch(`${API_BASE_URL}/api/v1/bills/save`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      extracted_fields: effectiveFields,
      filename,
      extraction_job_id: extraction.job_id,
      customer_id: association?.customer_id ?? null,
      service_connection_id: association?.service_connection_id ?? null,
      billing_period_start: effectiveFields.billing_period_start ?? null,
      billing_period_end: effectiveFields.billing_period_end ?? null,
      bill_date: effectiveFields.bill_date ?? null,
      due_date: effectiveFields.due_date ?? null,
      allow_revised: revisionOptions?.allowRevised ?? false,
      supersedes_bill_id: revisionOptions?.supersedesBillId ?? null,
      revision_reason: revisionOptions?.revisionReason ?? null,
    }),
  });

  return handleResponse<SaveResponse>(response);
}

export async function getBillHistory(params?: {
  customer_id?: number;
  service_connection_id?: number;
  legacy_only?: boolean;
}): Promise<HistoryResponse> {
  const query = new URLSearchParams();
  if (params?.customer_id !== undefined) {
    query.set("customer_id", String(params.customer_id));
  }
  if (params?.service_connection_id !== undefined) {
    query.set("service_connection_id", String(params.service_connection_id));
  }
  if (params?.legacy_only) {
    query.set("legacy_only", "true");
  }

  const suffix = query.toString() ? `?${query.toString()}` : "";
  const response = await fetch(`${API_BASE_URL}/api/v1/bills${suffix}`);
  return handleResponse<HistoryResponse>(response);
}

export async function compareSavedBill(
  billId: number,
  previousBillId?: number
): Promise<SavedComparisonResponse> {
  const query =
    previousBillId !== undefined ? `?previous_bill_id=${previousBillId}` : "";
  const response = await fetch(
    `${API_BASE_URL}/api/v1/bills/${billId}/compare${query}`
  );

  return handleResponse<SavedComparisonResponse>(response);
}

export async function explainBill(payload: {
  previous_bill: BillFields;
  current_bill: BillFields;
  language: string;
}): Promise<ExplanationResponse> {
  const response = await fetch(`${API_BASE_URL}/api/v1/bills/explain`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  });

  return handleResponse<ExplanationResponse>(response);
}

export async function getMonthlyAnalytics(
  customerId: number,
  serviceConnectionId: number,
  year?: number
): Promise<MonthlyAnalyticsResponse> {
  const params = new URLSearchParams({
    customer_id: String(customerId),
    service_connection_id: String(serviceConnectionId),
  });
  if (year !== undefined) {
    params.set("year", String(year));
  }
  const response = await fetch(
    `${API_BASE_URL}/api/v1/analytics/monthly?${params.toString()}`
  );
  return handleResponse<MonthlyAnalyticsResponse>(response);
}

export type UpdateSavedBillPayload = {
  customer_id: number;
  service_connection_id: number;
  expected_row_version: number;
  bill_id?: string | null;
  billing_days?: number | null;
  total_units?: number | null;
  bill_amount?: number | null;
  meter_reading_start?: number | null;
  meter_reading_end?: number | null;
  billing_period_start?: string | null;
  billing_period_end?: string | null;
  bill_date?: string | null;
  due_date?: string | null;
};

export async function updateSavedBill(
  billId: number,
  payload: UpdateSavedBillPayload
): Promise<SaveResponse> {
  const response = await fetch(`${API_BASE_URL}/api/v1/bills/${billId}`, {
    method: "PATCH",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  });
  return handleResponse<SaveResponse>(response);
}
