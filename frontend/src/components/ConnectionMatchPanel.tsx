import type {
  ConnectionMatchCandidate,
  ConnectionMatchResult,
} from "../services/api";

type Props = {
  match: ConnectionMatchResult;
  selectedCustomerId: number | null;
  selectedConnectionId: number | null;
  onConfirmCandidate: (candidate: ConnectionMatchCandidate) => void;
  onChooseOrCreateConnection: () => void;
};

const STATUS_META: Record<
  ConnectionMatchResult["status"],
  { label: string; border: string; badge: string }
> = {
  exact_match: {
    label: "Exact Match Found",
    border: "border-teal-800/80 bg-teal-950/20",
    badge: "bg-teal-400/15 text-[#38D9C5]",
  },
  ambiguous_match: {
    label: "Needs Confirmation",
    border: "border-amber-700/70 bg-amber-950/20",
    badge: "bg-amber-400/15 text-amber-300",
  },
  provider_mismatch: {
    label: "Provider Mismatch",
    border: "border-red-800/80 bg-red-950/25",
    badge: "bg-red-400/15 text-red-300",
  },
  missing_identifier: {
    label: "Identifier Missing",
    border: "border-amber-800/70 bg-amber-950/20",
    badge: "bg-amber-400/15 text-amber-300",
  },
  no_match: {
    label: "No Match Found",
    border: "border-slate-700 bg-[#0b1424]",
    badge: "bg-slate-700/60 text-slate-200",
  },
};

export function ConnectionMatchPanel({
  match,
  selectedCustomerId,
  selectedConnectionId,
  onConfirmCandidate,
  onChooseOrCreateConnection,
}: Props) {
  const meta = STATUS_META[match.status];
  const rawUsc = match.raw_identifiers.usc_number;
  const rawScn = match.raw_identifiers.service_connection_number;
  const rawProvider = match.raw_identifiers.provider;
  const normProvider = match.normalized_identifiers.provider;
  const rawType = match.raw_identifiers.connection_type;

  const isSuggestedActive =
    match.suggested_connection !== null &&
    selectedCustomerId === match.suggested_connection.customer_id &&
    selectedConnectionId === match.suggested_connection.connection_id;

  return (
    <div className={`mt-6 rounded-2xl border p-5 ${meta.border}`}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <p className="text-[11px] font-bold uppercase tracking-[0.16em] text-[#38D9C5]">
            SERVICE CONNECTION MATCH
          </p>
          <p className="mt-1.5 text-sm leading-6 text-slate-200">
            {match.reason}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <span
            className={`rounded-full px-2.5 py-1 text-[11px] font-bold uppercase tracking-wider ${meta.badge}`}
          >
            {meta.label}
          </span>
          <span className="rounded-full border border-slate-700 bg-slate-900 px-2.5 py-1 text-[11px] text-slate-300">
            Confidence: {match.confidence}
          </span>
        </div>
      </div>

      {/* Extracted identifiers summary */}
      <div className="mt-4 grid gap-2.5 text-xs sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-lg border border-slate-800 bg-[#0b1424] px-3 py-2">
          <p className="text-slate-500">USC Number</p>
          <p className="mt-0.5 font-semibold text-slate-200">
            {rawUsc || "Not found"}
          </p>
        </div>
        <div className="rounded-lg border border-slate-800 bg-[#0b1424] px-3 py-2">
          <p className="text-slate-500">Service / Consumer No.</p>
          <p className="mt-0.5 font-semibold text-slate-200">
            {rawScn || "Not found"}
          </p>
        </div>
        <div className="rounded-lg border border-slate-800 bg-[#0b1424] px-3 py-2">
          <p className="text-slate-500">Provider / DISCOM</p>
          <p className="mt-0.5 font-semibold text-slate-200">
            {rawProvider || "Not found"}
            {rawProvider && normProvider && rawProvider.toUpperCase() !== normProvider && (
              <span className="ml-1 font-normal text-slate-400">
                (→ {normProvider})
              </span>
            )}
          </p>
        </div>
        <div className="rounded-lg border border-slate-800 bg-[#0b1424] px-3 py-2">
          <p className="text-slate-500">Connection Type</p>
          <p className="mt-0.5 font-semibold text-slate-200">
            {rawType || "Not found"}
          </p>
        </div>
      </div>

      {/* Suggested exact match */}
      {match.suggested_connection && (
        <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-teal-800/70 bg-[#0b1424] p-4">
          <div className="text-xs">
            <p className="font-semibold text-slate-100">
              {match.suggested_connection.customer_name} ·{" "}
              {match.suggested_connection.connection_label}
            </p>
            <p className="mt-0.5 text-slate-400">
              {match.suggested_connection.provider_raw || "Provider N/A"} · #
              {match.suggested_connection.service_connection_number_raw || "N/A"}
            </p>
          </div>
          {isSuggestedActive ? (
            <span className="rounded-lg bg-teal-400/15 px-3 py-1.5 text-xs font-semibold text-[#38D9C5]">
              ✓ Confirmed as active connection
            </span>
          ) : (
            <button
              type="button"
              onClick={() => onConfirmCandidate(match.suggested_connection!)}
              className="min-h-10 rounded-lg bg-[#38D9C5] px-4 text-xs font-bold text-slate-950 transition hover:bg-teal-300"
            >
              Confirm this connection
            </button>
          )}
        </div>
      )}

      {/* Multiple / ambiguous / mismatch candidates */}
      {!match.suggested_connection && match.candidates.length > 0 && (
        <div className="mt-4 space-y-2">
          <p className="text-xs font-semibold text-slate-300">
            Possible matching connections (choose carefully):
          </p>
          {match.candidates.map((candidate) => {
            const isSelected =
              selectedCustomerId === candidate.customer_id &&
              selectedConnectionId === candidate.connection_id;
            return (
              <div
                key={candidate.connection_id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-700 bg-[#0b1424] p-3.5 text-xs"
              >
                <div>
                  <p className="font-semibold text-slate-100">
                    {candidate.customer_name} · {candidate.connection_label}
                  </p>
                  <p className="mt-0.5 text-slate-400">
                    Provider: {candidate.provider_raw || "Not set"} · No:{" "}
                    {candidate.service_connection_number_raw || "Not set"} ·
                    Matched on {candidate.matched_on.replaceAll("_", " ")} (
                    provider {candidate.provider_status})
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => onConfirmCandidate(candidate)}
                  className={`min-h-9 rounded-lg px-3.5 text-xs font-semibold transition ${
                    isSelected
                      ? "bg-teal-400/15 text-[#38D9C5]"
                      : "border border-slate-600 bg-slate-800 text-slate-100 hover:border-[#38D9C5]"
                  }`}
                >
                  {isSelected ? "✓ Selected" : "Select connection"}
                </button>
              </div>
            );
          })}
        </div>
      )}

      {/* Fallback manual choose / create */}
      <div className="mt-4 flex flex-wrap items-center gap-3">
        <button
          type="button"
          onClick={onChooseOrCreateConnection}
          className="min-h-9 rounded-lg border border-slate-600 bg-slate-900 px-3.5 text-xs font-semibold text-slate-200 transition hover:border-[#38D9C5] hover:text-[#38D9C5]"
        >
          Choose another or create new connection →
        </button>
        <p className="text-[11px] text-slate-500">
          BillTruth never auto-assigns a bill without your confirmation.
        </p>
      </div>
    </div>
  );
}
