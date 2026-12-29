import { useEffect, useRef, useState } from "react";
import { BillUpdateConflictError, updateSavedBill } from "../services/api";
import type {
  BillFields,
  SavedBill,
  UpdateSavedBillPayload,
} from "../services/api";
import {
  billFieldsToDraft,
  validateBillDraft,
} from "../utils/billValidation";
import type { BillDraft, BillFieldKey } from "../utils/billValidation";

type EditableFieldConfig = {
  key: Exclude<BillFieldKey, "provider">;
  label: string;
  placeholder: string;
  isDate?: boolean;
  numeric?: boolean;
  integer?: boolean;
  unit?: string;
};

const EDITABLE_FIELDS: EditableFieldConfig[] = [
  { key: "bill_id", label: "Bill number", placeholder: "Blank to clear (null)" },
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
  { key: "bill_date", label: "Bill date", placeholder: "YYYY-MM-DD", isDate: true },
  { key: "due_date", label: "Due date", placeholder: "YYYY-MM-DD", isDate: true },
  {
    key: "billing_days",
    label: "Billing days",
    placeholder: "Whole days",
    numeric: true,
    integer: true,
    unit: "days",
  },
  {
    key: "total_units",
    label: "Consumption",
    placeholder: "Blank for null",
    numeric: true,
    unit: "units",
  },
  {
    key: "bill_amount",
    label: "Bill amount",
    placeholder: "Blank for null",
    numeric: true,
    unit: "INR",
  },
  {
    key: "meter_reading_start",
    label: "Previous meter reading",
    placeholder: "Blank for null",
    numeric: true,
  },
  {
    key: "meter_reading_end",
    label: "Current meter reading",
    placeholder: "Blank for null",
    numeric: true,
  },
];

function billToFields(bill: SavedBill): BillFields {
  return {
    bill_id: bill.bill_id,
    provider: bill.provider,
    billing_days: bill.billing_days,
    total_units: bill.total_units,
    bill_amount: bill.bill_amount,
    meter_reading_start: bill.meter_reading_start,
    meter_reading_end: bill.meter_reading_end,
    billing_period_start: bill.billing_period_start,
    billing_period_end: bill.billing_period_end,
    bill_date: bill.bill_date,
    due_date: bill.due_date,
  };
}

type Props = {
  bill: SavedBill;
  onClose: () => void;
  onSaved: (updated: SavedBill) => Promise<void> | void;
  onStaleRefresh: () => Promise<void> | void;
};

export function EditSavedBillModal({
  bill,
  onClose,
  onSaved,
  onStaleRefresh,
}: Props) {
  const originalFields = billToFields(bill);
  const [draft, setDraft] = useState<BillDraft>(() =>
    billFieldsToDraft(originalFields)
  );
  const [ackWarnings, setAckWarnings] = useState(false);
  const [saving, setSaving] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");
  const [isStaleConflict, setIsStaleConflict] = useState(false);
  const saveLockRef = useRef(false);

  useEffect(() => {
    function handleKey(event: KeyboardEvent) {
      if (event.key === "Escape" && !saving) {
        onClose();
      }
    }
    document.addEventListener("keydown", handleKey);
    return () => document.removeEventListener("keydown", handleKey);
  }, [onClose, saving]);

  const validation = validateBillDraft(draft, originalFields);
  const billIdTooLong =
    validation.fields.bill_id !== null &&
    validation.fields.bill_id.length > 80;

  const hasChanges = validation.editedFields.some((k) => k !== "provider");
  const canSave =
    !saving &&
    hasChanges &&
    !billIdTooLong &&
    validation.errors.length === 0 &&
    (validation.warnings.length === 0 || ackWarnings);

  function handleFieldChange(key: Exclude<BillFieldKey, "provider">, value: string) {
    setDraft((prev) => ({ ...prev, [key]: value }));
    setAckWarnings(false);
    setErrorMsg("");
    setIsStaleConflict(false);
  }

  async function handleSave() {
    if (saveLockRef.current || !canSave) return;
    if (bill.customer_id === null || bill.service_connection_id === null) {
      setErrorMsg("Legacy unassigned bills cannot be edited here.");
      return;
    }

    const payload: UpdateSavedBillPayload = {
      customer_id: bill.customer_id,
      service_connection_id: bill.service_connection_id,
      expected_row_version: bill.row_version ?? 1,
    };

    for (const key of validation.editedFields) {
      if (key === "provider") continue;
      (payload as Record<string, unknown>)[key] = validation.fields[key];
    }

    saveLockRef.current = true;
    setSaving(true);
    setErrorMsg("");
    setIsStaleConflict(false);

    try {
      const response = await updateSavedBill(bill.id, payload);
      await onSaved(response.bill);
    } catch (err) {
      if (err instanceof BillUpdateConflictError) {
        setErrorMsg(err.message);
        if (err.conflictType === "stale_version") {
          setIsStaleConflict(true);
        }
      } else {
        setErrorMsg(
          err instanceof Error ? err.message : "Could not update this bill."
        );
      }
    } finally {
      saveLockRef.current = false;
      setSaving(false);
    }
  }

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="edit-bill-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/75 p-4 backdrop-blur-sm"
    >
      <div className="max-h-[90vh] w-full max-w-4xl overflow-y-auto rounded-2xl border border-slate-700 bg-[#0f1a2b] p-6 shadow-2xl">
        <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-800 pb-4">
          <div>
            <p className="text-xs font-bold uppercase tracking-[0.16em] text-[#38D9C5]">
              EDIT SAVED BILL · #{bill.id}
            </p>
            <h2 id="edit-bill-title" className="mt-1 text-lg font-bold text-slate-100">
              {bill.filename}
            </h2>
            <p className="mt-1 text-xs text-slate-400">
              Leave blank for unavailable (<code className="text-slate-300">null</code>).
              Enter <code className="text-slate-300">0</code> only for genuine zero values.
              Provider cannot be changed here.
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            disabled={saving}
            aria-label="Close edit modal"
            className="min-h-9 rounded-lg border border-slate-700 px-3 text-xs text-slate-300 hover:bg-slate-800 disabled:opacity-40"
          >
            ✕
          </button>
        </div>

        {/* Read-only immutable provider */}
        <div className="mt-4 rounded-xl border border-slate-800 bg-[#0b1424] px-4 py-3 text-xs">
          <span className="text-slate-500">Provider / DISCOM (immutable):</span>{" "}
          <span className="font-semibold text-slate-200">
            {bill.provider || "Not set"}
          </span>
          <span className="ml-2 text-slate-500">· Version v{bill.row_version ?? 1}</span>
        </div>

        {errorMsg && (
          <div
            role="alert"
            className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-red-900/80 bg-red-950/40 p-4 text-xs text-red-200"
          >
            <span>{errorMsg}</span>
            {isStaleConflict && (
              <button
                type="button"
                onClick={async () => {
                  await onStaleRefresh();
                  onClose();
                }}
                className="rounded-lg border border-red-700 px-3 py-1 font-semibold text-red-100 hover:bg-red-900/50"
              >
                Reload latest bills
              </button>
            )}
          </div>
        )}

        <div className="mt-5 grid gap-3.5 sm:grid-cols-2 lg:grid-cols-3">
          {EDITABLE_FIELDS.map((config) => {
            const isEdited = validation.editedFields.includes(config.key);
            const currentVal = validation.fields[config.key];
            const isZero = currentVal === 0;
            const fieldErrors = validation.errors.filter((i) => i.field === config.key);
            const fieldWarnings = validation.warnings.filter((i) => i.field === config.key);
            const extraBillIdError =
              config.key === "bill_id" && billIdTooLong
                ? "Bill ID cannot exceed 80 characters."
                : null;

            return (
              <div
                key={config.key}
                className={`rounded-xl border bg-[#0b1424] p-3.5 ${
                  fieldErrors.length > 0 || extraBillIdError
                    ? "border-red-700/90"
                    : fieldWarnings.length > 0
                      ? "border-amber-600/80"
                      : isEdited
                        ? "border-[#38D9C5]/70"
                        : "border-slate-800"
                }`}
              >
                <div className="flex items-center justify-between gap-1.5">
                  <label
                    htmlFor={`edit-${config.key}`}
                    className="text-xs font-semibold text-slate-300"
                  >
                    {config.label}
                    {config.unit ? (
                      <span className="ml-1 font-normal text-slate-500">
                        ({config.unit})
                      </span>
                    ) : null}
                  </label>
                  <div className="flex items-center gap-1">
                    {isEdited && (
                      <span className="rounded bg-teal-400/15 px-1.5 py-0.5 text-[10px] font-bold uppercase text-[#38D9C5]">
                        Edited
                      </span>
                    )}
                    {isZero && (
                      <span className="rounded bg-sky-400/15 px-1.5 py-0.5 text-[10px] font-bold uppercase text-sky-300">
                        Zero
                      </span>
                    )}
                  </div>
                </div>

                <div className="mt-2 flex items-center gap-2">
                  <input
                    id={`edit-${config.key}`}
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
                    onChange={(e) => handleFieldChange(config.key, e.target.value)}
                    className="min-h-10 w-full rounded-lg border border-slate-700 bg-[#101b2d] px-2.5 text-sm text-slate-100 outline-none focus:border-[#38D9C5] disabled:opacity-50"
                  />
                  {draft[config.key] !== "" && !saving && (
                    <button
                      type="button"
                      aria-label={`Clear ${config.label}`}
                      onClick={() => handleFieldChange(config.key, "")}
                      className="min-h-10 shrink-0 rounded-lg border border-slate-700 px-2 text-xs text-slate-400 hover:text-white"
                    >
                      ✕
                    </button>
                  )}
                </div>

                {extraBillIdError && (
                  <p role="alert" className="mt-1 text-xs text-red-300">
                    {extraBillIdError}
                  </p>
                )}
                {fieldErrors.map((e) => (
                  <p key={e.code} role="alert" className="mt-1 text-xs text-red-300">
                    {e.message}
                  </p>
                ))}
                {fieldWarnings.map((w) => (
                  <p key={w.code} className="mt-1 text-xs text-amber-300">
                    {w.message}
                  </p>
                ))}
              </div>
            );
          })}
        </div>

        {validation.errors
          .filter((e) => e.field === "general")
          .map((e) => (
            <p
              key={e.code}
              role="alert"
              className="mt-4 rounded-xl border border-red-900 bg-red-950/35 px-4 py-3 text-xs text-red-200"
            >
              {e.message}
            </p>
          ))}

        {validation.warnings.length > 0 && (
          <div className="mt-4 rounded-xl border border-amber-700/70 bg-amber-950/25 p-4 text-xs">
            <p className="font-semibold text-amber-200">
              Please verify {validation.warnings.length} flagged item(s) before
              saving changes
            </p>
            <label className="mt-2.5 flex cursor-pointer items-center gap-2 text-slate-100">
              <input
                type="checkbox"
                checked={ackWarnings}
                onChange={(e) => setAckWarnings(e.target.checked)}
                className="h-4 w-4 accent-[#38D9C5]"
              />
              I have verified these flagged values.
            </label>
          </div>
        )}

        <div className="mt-6 flex flex-wrap items-center justify-end gap-3 border-t border-slate-800 pt-4">
          <button
            type="button"
            onClick={onClose}
            disabled={saving}
            className="min-h-10 rounded-xl border border-slate-600 px-4 text-xs font-semibold text-slate-300 hover:bg-slate-800 disabled:opacity-40"
          >
            Cancel
          </button>
          <button
            type="button"
            onClick={handleSave}
            disabled={!canSave}
            className="min-h-10 rounded-xl bg-[#38D9C5] px-5 text-xs font-bold text-slate-950 transition hover:bg-teal-300 disabled:cursor-not-allowed disabled:opacity-40"
          >
            {saving ? "Saving..." : "Save Changes"}
          </button>
        </div>
      </div>
    </div>
  );
}
