import type { BillFields } from "../services/api";

export type BillFieldKey = keyof BillFields;

export const BILL_FIELD_KEYS: readonly BillFieldKey[] = [
  "bill_id",
  "provider",
  "billing_days",
  "total_units",
  "bill_amount",
  "meter_reading_start",
  "meter_reading_end",
  "billing_period_start",
  "billing_period_end",
  "bill_date",
  "due_date",
] as const;

export const NUMERIC_FIELD_KEYS = new Set<BillFieldKey>([
  "billing_days",
  "total_units",
  "bill_amount",
  "meter_reading_start",
  "meter_reading_end",
]);

export type BillDraft = Record<BillFieldKey, string>;

export type ValidationSeverity = "error" | "warning";

export type ValidationIssue = {
  code: string;
  field: BillFieldKey | "general";
  severity: ValidationSeverity;
  message: string;
};

export type BillValidationResult = {
  fields: BillFields;
  missingFields: BillFieldKey[];
  editedFields: BillFieldKey[];
  issues: ValidationIssue[];
  errors: ValidationIssue[];
  warnings: ValidationIssue[];
};

const STRICT_NUMBER_PATTERN = /^-?\d+(?:\.\d+)?$/;
const STRICT_ISO_DATE_PATTERN = /^(\d{4})-(\d{2})-(\d{2})$/;

export function parseStrictIsoDate(
  raw: string
): { ok: true; value: string | null } | { ok: false; error: string } {
  const cleaned = raw.trim();
  if (cleaned === "") {
    return { ok: true, value: null };
  }
  const match = STRICT_ISO_DATE_PATTERN.exec(cleaned);
  if (!match) {
    return { ok: false, error: "Use YYYY-MM-DD format or leave blank." };
  }
  const year = Number(match[1]);
  const month = Number(match[2]);
  const day = Number(match[3]);
  const dateObj = new Date(Date.UTC(year, month - 1, day));
  if (
    dateObj.getUTCFullYear() !== year ||
    dateObj.getUTCMonth() !== month - 1 ||
    dateObj.getUTCDate() !== day
  ) {
    return { ok: false, error: "Enter a valid calendar date (YYYY-MM-DD)." };
  }
  return { ok: true, value: cleaned };
}

export function billFieldsToDraft(fields: BillFields): BillDraft {
  return {
    bill_id: fields.bill_id ?? "",
    provider: fields.provider ?? "",
    billing_days:
      fields.billing_days === null || fields.billing_days === undefined
        ? ""
        : String(fields.billing_days),
    total_units:
      fields.total_units === null || fields.total_units === undefined
        ? ""
        : String(fields.total_units),
    bill_amount:
      fields.bill_amount === null || fields.bill_amount === undefined
        ? ""
        : String(fields.bill_amount),
    meter_reading_start:
      fields.meter_reading_start === null ||
      fields.meter_reading_start === undefined
        ? ""
        : String(fields.meter_reading_start),
    meter_reading_end:
      fields.meter_reading_end === null ||
      fields.meter_reading_end === undefined
        ? ""
        : String(fields.meter_reading_end),
    billing_period_start: fields.billing_period_start ?? "",
    billing_period_end: fields.billing_period_end ?? "",
    bill_date: fields.bill_date ?? "",
    due_date: fields.due_date ?? "",
  };
}

/**
 * Parse a draft numeric string strictly.
 * - Blank string ALWAYS becomes null (never 0).
 * - "0" ALWAYS becomes numeric 0.
 * - Invalid text returns { ok: false, error }.
 */
export function parseStrictNumber(
  raw: string,
  options?: { integerOnly?: boolean }
): { ok: true; value: number | null } | { ok: false; error: string } {
  const cleaned = raw.trim().replaceAll(",", "").replaceAll("₹", "").trim();

  if (cleaned === "") {
    return { ok: true, value: null };
  }

  if (!STRICT_NUMBER_PATTERN.test(cleaned)) {
    return { ok: false, error: "Enter a valid number or leave blank if unavailable." };
  }

  const parsed = Number(cleaned);
  if (!Number.isFinite(parsed)) {
    return { ok: false, error: "Enter a valid finite number." };
  }

  if (options?.integerOnly && !Number.isInteger(parsed)) {
    return { ok: false, error: "Must be a whole number of days." };
  }

  return { ok: true, value: parsed };
}

function normalizeText(raw: string): string | null {
  const trimmed = raw.trim();
  return trimmed === "" ? null : trimmed;
}

export function getEditedFields(
  original: BillFields,
  current: BillFields
): BillFieldKey[] {
  return BILL_FIELD_KEYS.filter((key) => {
    const origVal = original[key] ?? null;
    const currVal = current[key] ?? null;
    return origVal !== currVal;
  });
}

export function validateBillDraft(
  draft: BillDraft,
  original: BillFields
): BillValidationResult {
  const issues: ValidationIssue[] = [];

  const fields: BillFields = {
    bill_id: normalizeText(draft.bill_id),
    provider: normalizeText(draft.provider),
    billing_days: null,
    total_units: null,
    bill_amount: null,
    meter_reading_start: null,
    meter_reading_end: null,
    billing_period_start: null,
    billing_period_end: null,
    bill_date: null,
    due_date: null,
  };

  const numericSpecs: Array<{
    key:
      | "billing_days"
      | "total_units"
      | "bill_amount"
      | "meter_reading_start"
      | "meter_reading_end";
    label: string;
    integerOnly?: boolean;
  }> = [
    { key: "billing_days", label: "Billing days", integerOnly: true },
    { key: "total_units", label: "Total units" },
    { key: "bill_amount", label: "Bill amount" },
    { key: "meter_reading_start", label: "Previous meter reading" },
    { key: "meter_reading_end", label: "Current meter reading" },
  ];

  const parseFailed = new Set<BillFieldKey>();

  for (const spec of numericSpecs) {
    const result = parseStrictNumber(draft[spec.key], {
      integerOnly: spec.integerOnly,
    });
    if (!result.ok) {
      parseFailed.add(spec.key);
      issues.push({
        code: "INVALID_NUMBER",
        field: spec.key,
        severity: "error",
        message: `${spec.label}: ${result.error}`,
      });
    } else {
      fields[spec.key] = result.value;
    }
  }

  const dateSpecs: Array<{
    key:
      | "billing_period_start"
      | "billing_period_end"
      | "bill_date"
      | "due_date";
    label: string;
  }> = [
    { key: "billing_period_start", label: "Billing period start" },
    { key: "billing_period_end", label: "Billing period end" },
    { key: "bill_date", label: "Bill date" },
    { key: "due_date", label: "Due date" },
  ];

  for (const spec of dateSpecs) {
    const res = parseStrictIsoDate(draft[spec.key]);
    if (!res.ok) {
      parseFailed.add(spec.key);
      issues.push({
        code: "INVALID_DATE",
        field: spec.key,
        severity: "error",
        message: `${spec.label}: ${res.error}`,
      });
    } else {
      fields[spec.key] = res.value;
    }
  }

  if (
    fields.billing_period_start &&
    fields.billing_period_end &&
    fields.billing_period_end < fields.billing_period_start
  ) {
    issues.push({
      code: "INVALID_DATE_RANGE",
      field: "billing_period_end",
      severity: "error",
      message:
        "Billing period end date cannot be earlier than billing period start date.",
    });
  }

  // Blocking domain rules
  if (
    fields.billing_days !== null &&
    !parseFailed.has("billing_days") &&
    fields.billing_days <= 0
  ) {
    issues.push({
      code: "BILLING_DAYS_NON_POSITIVE",
      field: "billing_days",
      severity: "error",
      message: "Billing days must be greater than zero (or leave blank if unavailable).",
    });
  }

  if (fields.total_units !== null && fields.total_units < 0) {
    issues.push({
      code: "NEGATIVE_UNITS",
      field: "total_units",
      severity: "error",
      message: "Consumption units cannot be negative.",
    });
  }

  if (fields.bill_amount !== null && fields.bill_amount < 0) {
    issues.push({
      code: "NEGATIVE_AMOUNT",
      field: "bill_amount",
      severity: "error",
      message: "Bill amount cannot be negative.",
    });
  }

  if (
    fields.meter_reading_start !== null &&
    fields.meter_reading_start < 0
  ) {
    issues.push({
      code: "NEGATIVE_METER_START",
      field: "meter_reading_start",
      severity: "error",
      message: "Previous meter reading cannot be negative.",
    });
  }

  if (fields.meter_reading_end !== null && fields.meter_reading_end < 0) {
    issues.push({
      code: "NEGATIVE_METER_END",
      field: "meter_reading_end",
      severity: "error",
      message: "Current meter reading cannot be negative.",
    });
  }

  // Require at least consumption or bill amount to save (matches backend /save)
  if (
    fields.total_units === null &&
    fields.bill_amount === null &&
    !parseFailed.has("total_units") &&
    !parseFailed.has("bill_amount")
  ) {
    issues.push({
      code: "MISSING_ESSENTIAL_VALUES",
      field: "general",
      severity: "error",
      message:
        "Enter at least total units or bill amount before saving this bill.",
    });
  }

  // Non-blocking warnings (require explicit acknowledgement before Save)
  if (
    fields.billing_days !== null &&
    fields.billing_days > 0 &&
    (fields.billing_days < 15 || fields.billing_days > 65)
  ) {
    issues.push({
      code: "UNUSUAL_BILLING_DAYS",
      field: "billing_days",
      severity: "warning",
      message: `Billing period is ${fields.billing_days} days. Partial, initial, or extended billing cycles are valid — please confirm this matches your bill.`,
    });
  }

  if (
    fields.meter_reading_start !== null &&
    fields.meter_reading_end !== null &&
    fields.meter_reading_start >= 0 &&
    fields.meter_reading_end >= 0
  ) {
    const delta = fields.meter_reading_end - fields.meter_reading_start;
    if (delta < 0) {
      issues.push({
        code: "METER_READING_DECREASING",
        field: "meter_reading_end",
        severity: "warning",
        message:
          "Current meter reading is lower than previous reading. This could be an OCR swap, meter rollover, or replacement — please verify against the bill.",
      });
    } else if (
      fields.total_units !== null &&
      fields.total_units >= 0 &&
      Math.abs(delta - fields.total_units) > 1
    ) {
      issues.push({
        code: "METER_DELTA_MISMATCH",
        field: "total_units",
        severity: "warning",
        message: `Reading difference (${Number(delta.toFixed(2))}) differs from total units (${fields.total_units}). This can happen with meter multipliers, CT ratios, adjustments, or OCR errors — please verify.`,
      });
    }
  }

  if (
    fields.bill_amount === 0 &&
    fields.total_units !== null &&
    fields.total_units > 0
  ) {
    issues.push({
      code: "ZERO_AMOUNT_POSITIVE_UNITS",
      field: "bill_amount",
      severity: "warning",
      message:
        "Bill amount is ₹0 while consumption is above 0 units. Please confirm whether this is a genuine ₹0 bill (e.g. subsidy/scheme) or an OCR miss.",
    });
  }

  // Soft outlier checks — never framed as universal domestic rules
  if (fields.total_units !== null && fields.total_units > 5000) {
    issues.push({
      code: "HIGH_CONSUMPTION_REVIEW",
      field: "total_units",
      severity: "warning",
      message: `Total units (${fields.total_units}) is very high. Commercial, bulk, or multi-month bills can be legitimate — please confirm this matches your bill.`,
    });
  }

  if (fields.bill_amount !== null && fields.bill_amount > 50000) {
    issues.push({
      code: "HIGH_AMOUNT_REVIEW",
      field: "bill_amount",
      severity: "warning",
      message: `Bill amount (₹${fields.bill_amount}) is very high. Please confirm this matches the payable amount printed on your bill.`,
    });
  }

  const missingFields = BILL_FIELD_KEYS.filter(
    (key) => !parseFailed.has(key) && fields[key] === null
  );
  const editedFields = getEditedFields(original, fields);
  const errors = issues.filter((i) => i.severity === "error");
  const warnings = issues.filter((i) => i.severity === "warning");

  return {
    fields,
    missingFields,
    editedFields,
    issues,
    errors,
    warnings,
  };
}

export function canSubmitSave(params: {
  validation: BillValidationResult;
  hasSelectedConnection: boolean;
  warningsAcknowledged: boolean;
  saving: boolean;
  extracting: boolean;
}): boolean {
  if (params.saving || params.extracting) return false;
  if (!params.hasSelectedConnection) return false;
  if (params.validation.errors.length > 0) return false;
  if (params.validation.warnings.length > 0 && !params.warningsAcknowledged) {
    return false;
  }
  return true;
}
