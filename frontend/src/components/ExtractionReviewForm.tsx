import type { BillFields, ExtractedBill } from "../services/api";
import { canSubmitSave } from "../utils/billValidation";
import type {
  BillDraft,
  BillFieldKey,
  BillValidationResult,
} from "../utils/billValidation";

type FieldConfig = {
  key: BillFieldKey;
  label: string;
  placeholder: string;
  numeric?: boolean;
  integer?: boolean;
  isDate?: boolean;
  unit?: string;
};

const FIELD_CONFIGS: FieldConfig[] = [
  { key: "bill_id", label: "Bill number", placeholder: "Leave blank if unavailable" },
  {
    key: "provider",
    label: "Provider / DISCOM",
    placeholder: "e.g. TGSPDCL or TGNPDCL",
  },
  {
    key: "billing_days",
    label: "Billing days",
    placeholder: "Whole days (leave blank if unavailable)",
    numeric: true,
    integer: true,
    unit: "days",
  },
  {
    key: "total_units",
    label: "Consumption",
    placeholder: "Leave blank if unavailable",
    numeric: true,
    unit: "units",
  },
  {
    key: "bill_amount",
    label: "Bill amount",
    placeholder: "Leave blank if unavailable",
    numeric: true,
    unit: "INR",
  },
  {
    key: "meter_reading_start",
    label: "Previous meter reading",
    placeholder: "Leave blank if unavailable",
    numeric: true,
  },
  {
    key: "meter_reading_end",
    label: "Current meter reading",
    placeholder: "Leave blank if unavailable",
    numeric: true,
  },
  {
    key: "billing_period_start",
    label: "Billing period start",
    placeholder: "YYYY-MM-DD",
    isDate: true,
  },
  {
    key: "billing_period_end",
    label: "Billing period end",
    placeholder: "YYYY-MM-DD",
    isDate: true,
  },
  {
    key: "bill_date",
    label: "Bill date",
    placeholder: "YYYY-MM-DD",
    isDate: true,
  },
  {
    key: "due_date",
    label: "Due date",
    placeholder: "YYYY-MM-DD",
    isDate: true,
  },
];

function formatOriginalValue(value: string | number | null | undefined): string {
  if (value === null || value === undefined || value === "") {
    return "null (not found)";
  }
  return String(value);
}

type Props = {
  extraction: ExtractedBill;
  draft: BillDraft;
  validation: BillValidationResult;
  warningsAcknowledged: boolean;
  hasSelectedConnection: boolean;
  activeScopeLabel: string | null;
  saving: boolean;
  extracting: boolean;
  onFieldChange: (key: BillFieldKey, value: string) => void;
  onResetToOcr: () => void;
  onToggleAcknowledge: (checked: boolean) => void;
  onGoToConnections: () => void;
  onSave: () => void;
};

export function ExtractionReviewForm({
  extraction,
  draft,
  validation,
  warningsAcknowledged,
  hasSelectedConnection,
  activeScopeLabel,
  saving,
  extracting,
  onFieldChange,
  onResetToOcr,
  onToggleAcknowledge,
  onGoToConnections,
  onSave,
}: Props) {
  const originalFields: BillFields = extraction.extracted_fields;
  const hasEdits = validation.editedFields.length > 0;
  const generalErrors = validation.errors.filter((i) => i.field === "general");
  const canSave = canSubmitSave({
    validation,
    hasSelectedConnection,
    warningsAcknowledged,
    saving,
    extracting,
  });

  return (
    <div className="mt-8 border-t border-slate-800 pt-8">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <p className="text-xs font-bold uppercase tracking-[0.16em] text-[#38D9C5]">
            EXTRACTION REVIEW
          </p>
          <h3 className="mt-1.5 text-lg font-bold">
            Review &amp; edit bill details before saving
          </h3>
          <p className="mt-1 text-xs text-slate-400">
            Leave blank for unavailable values (<code className="text-slate-300">null</code>).
            Type <code className="text-slate-300">0</code> only when the bill genuinely shows zero.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {hasEdits && (
            <button
              type="button"
              onClick={onResetToOcr}
              disabled={saving}
              className="min-h-9 rounded-lg border border-slate-600 bg-slate-800 px-3 text-xs font-semibold text-slate-200 transition hover:border-[#38D9C5] hover:text-[#38D9C5] disabled:opacity-40"
            >
              ↺ Reset to OCR
            </button>
          )}
          <span className="rounded-full border border-teal-900 bg-teal-950/50 px-3 py-1.5 text-xs font-semibold text-[#38D9C5]">
            {extraction.status.toUpperCase()}
          </span>
        </div>
      </div>

      {/* Editable fields grid */}
      <div className="mt-5 grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
        {FIELD_CONFIGS.map((config) => {
          const isEdited = validation.editedFields.includes(config.key);
          const isMissing = validation.missingFields.includes(config.key);
          const fieldErrors = validation.errors.filter(
            (i) => i.field === config.key
          );
          const fieldWarnings = validation.warnings.filter(
            (i) => i.field === config.key
          );
          const currentValue = validation.fields[config.key];
          const isExplicitZero = currentValue === 0;

          const borderClass =
            fieldErrors.length > 0
              ? "border-red-700/90"
              : fieldWarnings.length > 0
                ? "border-amber-600/80"
                : isEdited
                  ? "border-[#38D9C5]/70"
                  : isMissing
                    ? "border-amber-900/60"
                    : "border-slate-800";

          return (
            <div
              key={config.key}
              className={`rounded-xl border bg-[#0b1424] p-4 ${borderClass}`}
            >
              <div className="flex items-center justify-between gap-2">
                <label
                  htmlFor={`review-${config.key}`}
                  className="text-xs font-semibold text-slate-300"
                >
                  {config.label}
                  {config.unit ? (
                    <span className="ml-1 font-normal text-slate-500">
                      ({config.unit})
                    </span>
                  ) : null}
                </label>

                <div className="flex items-center gap-1.5">
                  {isEdited && (
                    <span className="rounded bg-teal-400/15 px-1.5 py-0.5 text-[10px] font-bold uppercase tracking-wider text-[#38D9C5]">
                      Edited
                    </span>
                  )}
                  {isExplicitZero && (
                    <span className="rounded bg-sky-400/15 px-1.5 py-0.5 text-[10px] font-bold uppercase tracking-wider text-sky-300">
                      Zero
                    </span>
                  )}
                  {isMissing && fieldErrors.length === 0 && (
                    <span className="rounded bg-amber-400/15 px-1.5 py-0.5 text-[10px] font-bold uppercase tracking-wider text-amber-300">
                      Missing
                    </span>
                  )}
                </div>
              </div>

              <div className="mt-2 flex items-center gap-2">
                <input
                  id={`review-${config.key}`}
                  type={config.isDate ? "date" : "text"}
                  inputMode={
                    config.isDate
                      ? undefined
                      : config.numeric
                        ? config.integer
                          ? "numeric"
                          : "decimal"
                        : "text"
                  }
                  value={draft[config.key]}
                  disabled={saving}
                  placeholder={config.placeholder}
                  onChange={(e) => onFieldChange(config.key, e.target.value)}
                  className="min-h-10 w-full rounded-lg border border-slate-700 bg-[#101b2d] px-3 text-sm text-slate-100 outline-none transition placeholder:text-slate-500 focus:border-[#38D9C5] disabled:opacity-50"
                />
                {draft[config.key] !== "" && !saving && (
                  <button
                    type="button"
                    title="Clear (mark unavailable / null)"
                    aria-label={`Clear ${config.label}`}
                    onClick={() => onFieldChange(config.key, "")}
                    className="min-h-10 shrink-0 rounded-lg border border-slate-700 px-2.5 text-xs text-slate-400 hover:border-slate-500 hover:text-white"
                  >
                    ✕
                  </button>
                )}
              </div>

              <p className="mt-2 text-[11px] text-slate-500">
                OCR:{" "}
                <span className="text-slate-400">
                  {formatOriginalValue(originalFields[config.key])}
                </span>
              </p>

              {fieldErrors.map((err) => (
                <p
                  key={err.code}
                  role="alert"
                  className="mt-1.5 text-xs text-red-300"
                >
                  {err.message}
                </p>
              ))}

              {fieldWarnings.map((warn) => (
                <p key={warn.code} className="mt-1.5 text-xs text-amber-300">
                  {warn.message}
                </p>
              ))}
            </div>
          );
        })}
      </div>

      {/* General blocking errors */}
      {generalErrors.length > 0 && (
        <div
          role="alert"
          className="mt-5 rounded-xl border border-red-900/80 bg-red-950/35 p-4 text-sm text-red-300"
        >
          {generalErrors.map((err) => (
            <p key={err.code}>{err.message}</p>
          ))}
        </div>
      )}

      {/* Missing fields notice */}
      {validation.missingFields.length > 0 && (
        <div className="mt-5 rounded-xl border border-amber-900/70 bg-amber-950/20 p-4">
          <h4 className="text-xs font-bold uppercase tracking-wider text-amber-300">
            Missing fields kept as unavailable (null)
          </h4>
          <p className="mt-1.5 text-xs text-slate-400">
            Blank fields are never converted to zero. You can fill them in above
            or leave them unavailable.
          </p>
          <div className="mt-2.5 flex flex-wrap gap-2">
            {validation.missingFields.map((field) => (
              <span
                key={field}
                className="rounded-lg border border-amber-900/60 bg-amber-950/40 px-2.5 py-1 text-xs text-amber-200"
              >
                {field.replaceAll("_", " ")}
              </span>
            ))}
          </div>
        </div>
      )}

      {/* Warning acknowledgement gate */}
      {validation.warnings.length > 0 && (
        <div className="mt-5 rounded-xl border border-amber-700/70 bg-amber-950/25 p-4">
          <h4 className="text-sm font-semibold text-amber-200">
            Please verify {validation.warnings.length} flagged{" "}
            {validation.warnings.length === 1 ? "item" : "items"} before saving
          </h4>
          <ul className="mt-2 list-disc space-y-1 pl-5 text-xs text-amber-100/90">
            {validation.warnings.map((warn) => (
              <li key={warn.code}>{warn.message}</li>
            ))}
          </ul>
          <label className="mt-3 flex cursor-pointer items-center gap-2.5 text-xs font-medium text-slate-100">
            <input
              type="checkbox"
              checked={warningsAcknowledged}
              onChange={(e) => onToggleAcknowledge(e.target.checked)}
              className="h-4 w-4 rounded border-amber-500 bg-[#0b1424] accent-[#38D9C5]"
            />
            I have checked these flagged values against the original bill.
          </label>
        </div>
      )}

      {/* Connection confirmation prompt when missing */}
      {!hasSelectedConnection && (
        <div className="mt-5 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-amber-900/70 bg-amber-950/25 p-4">
          <div>
            <p className="text-sm font-semibold text-amber-200">
              Choose where to save this bill
            </p>
            <p className="mt-1 text-xs text-slate-300">
              Use the top-bar selector or open My Connections to select or
              create a customer and service connection.
            </p>
          </div>
          <button
            type="button"
            onClick={onGoToConnections}
            className="min-h-10 rounded-lg border border-amber-700 px-3.5 text-xs font-semibold text-amber-200 hover:bg-amber-950/60"
          >
            Go to My Connections
          </button>
        </div>
      )}

      <p className="mt-4 text-xs text-slate-500">
        Pages processed: {extraction.usage.pages_processed} /{" "}
        {extraction.usage.pages_total}
        {hasEdits
          ? ` · ${validation.editedFields.length} field(s) edited from OCR`
          : ""}
      </p>

      <div className="mt-6 flex flex-wrap items-center gap-3">
        <button
          type="button"
          onClick={onSave}
          disabled={!canSave}
          className="min-h-12 rounded-xl bg-[#38D9C5] px-7 py-3 text-sm font-bold text-slate-950 transition hover:bg-teal-300 disabled:cursor-not-allowed disabled:opacity-40"
        >
          {saving ? "Saving and comparing..." : "Confirm and save bill"}
        </button>

        {activeScopeLabel && (
          <p className="text-xs text-slate-400">
            Saving to{" "}
            <span className="font-semibold text-slate-200">
              {activeScopeLabel}
            </span>
          </p>
        )}
      </div>
    </div>
  );
}
