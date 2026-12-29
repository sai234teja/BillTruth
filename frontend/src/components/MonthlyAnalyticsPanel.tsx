import { useEffect, useState } from "react";
import { getMonthlyAnalytics } from "../services/api";
import type {
  AnalyticsMonthEntry,
  MonthlyAnalyticsResponse,
} from "../services/api";

type Props = {
  customerId: number | null;
  connectionId: number | null;
  refreshKey?: number;
};

function formatINR(value: number | null): string {
  if (value === null) return "—";
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 2,
  }).format(value);
}

function formatUnits(value: number | null): string {
  if (value === null) return "—";
  return `${value} units`;
}

function BarChart({
  title,
  months,
  metric,
  unitLabel,
}: {
  title: string;
  months: AnalyticsMonthEntry[];
  metric: "total_units" | "bill_amount";
  unitLabel: string;
}) {
  const numericValues = months
    .filter((m) => m.has_bill && m.is_reliable && m[metric] !== null)
    .map((m) => m[metric] as number);
  const maxVal = Math.max(...numericValues, 1);

  return (
    <div className="rounded-2xl border border-slate-800 bg-[#101b2d] p-5">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h3 className="text-base font-bold text-slate-100">{title}</h3>
          <p className="mt-1 text-xs text-slate-400">
            Attributed to the month in which each billing period ends — not
            prorated calendar-month consumption. Values are not distributed
            across individual calendar months.
          </p>
        </div>
        <span className="rounded bg-slate-800 px-2 py-0.5 text-[11px] text-slate-300">
          {unitLabel}
        </span>
      </div>

      <div className="mt-5 overflow-x-auto">
        <div className="min-w-[540px]">
          <svg
            viewBox="0 0 720 200"
            className="h-52 w-full"
            role="img"
            aria-label={title}
          >
            {/* Baseline */}
            <line
              x1="12"
              y1="158"
              x2="708"
              y2="158"
              stroke="#334155"
              strokeWidth="1"
            />
            {months.map((m, idx) => {
              const x = 18 + idx * 58;
              const barW = 38;
              const val = m[metric];

              // Missing month: empty dashed slot (never 0)
              if (!m.has_bill) {
                return (
                  <g key={m.month}>
                    <rect
                      x={x}
                      y={144}
                      width={barW}
                      height={14}
                      rx="4"
                      fill="none"
                      stroke="#334155"
                      strokeDasharray="3 3"
                    />
                    <text
                      x={x + barW / 2}
                      y={138}
                      textAnchor="middle"
                      fontSize="9"
                      fill="#64748b"
                    >
                      —
                    </text>
                    <text
                      x={x + barW / 2}
                      y={178}
                      textAnchor="middle"
                      fontSize="11"
                      fill="#64748b"
                    >
                      {m.label}
                    </text>
                  </g>
                );
              }

              // Overlap / uncertain month: amber warning box (no misleading sum)
              if (!m.is_reliable) {
                return (
                  <g key={m.month}>
                    <title>
                      {m.label}:{" "}
                      {m.overlap_type === "possible_overlap"
                        ? "Possible overlap — incomplete period uncertainty"
                        : "Confirmed billing-period overlap"}
                    </title>
                    <rect
                      x={x}
                      y={110}
                      width={barW}
                      height={48}
                      rx="6"
                      fill="#78350f"
                      fillOpacity="0.35"
                      stroke="#f59e0b"
                      strokeDasharray="4 2"
                    />
                    <text
                      x={x + barW / 2}
                      y={138}
                      textAnchor="middle"
                      fontSize="8.5"
                      fill="#fcd34d"
                    >
                      Overlap
                    </text>
                    <text
                      x={x + barW / 2}
                      y={178}
                      textAnchor="middle"
                      fontSize="11"
                      fill="#fcd34d"
                    >
                      {m.label}
                    </text>
                  </g>
                );
              }

              // Reliable month with null metric
              if (val === null) {
                return (
                  <g key={m.month}>
                    <text
                      x={x + barW / 2}
                      y={144}
                      textAnchor="middle"
                      fontSize="9"
                      fill="#94a3b8"
                    >
                      N/A
                    </text>
                    <text
                      x={x + barW / 2}
                      y={178}
                      textAnchor="middle"
                      fontSize="11"
                      fill="#94a3b8"
                    >
                      {m.label}
                    </text>
                  </g>
                );
              }

              const isZero = val === 0;
              const barH = isZero ? 4 : Math.max(10, (val / maxVal) * 124);
              const y = 158 - barH;
              const displayVal =
                metric === "bill_amount"
                  ? `₹${Math.round(val)}`
                  : `${val}`;

              return (
                <g key={m.month}>
                  <title>
                    {m.label}: {metric === "bill_amount" ? formatINR(val) : formatUnits(val)}
                    {m.has_incomplete_period ? " (incomplete period)" : " (complete period)"}
                  </title>
                  <rect
                    x={x}
                    y={y}
                    width={barW}
                    height={barH}
                    rx="5"
                    fill={m.has_incomplete_period ? "#134e4a" : "#38D9C5"}
                    stroke={m.has_incomplete_period ? "#fbbf24" : "#38D9C5"}
                    strokeWidth={m.has_incomplete_period ? "1.5" : "0"}
                  />
                  <text
                    x={x + barW / 2}
                    y={y - 6}
                    textAnchor="middle"
                    fontSize="9.5"
                    fill={isZero ? "#7dd3fc" : "#e2e8f0"}
                  >
                    {displayVal}
                  </text>
                  {m.has_incomplete_period && (
                    <circle cx={x + barW - 4} cy={y + 4} r="3.5" fill="#fbbf24" />
                  )}
                  <text
                    x={x + barW / 2}
                    y={178}
                    textAnchor="middle"
                    fontSize="11"
                    fill="#cbd5e1"
                  >
                    {m.label}
                  </text>
                </g>
              );
            })}
          </svg>
        </div>
      </div>

      {/* Legend */}
      <div className="mt-3 flex flex-wrap gap-4 text-[11px] text-slate-400">
        <span className="flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-sm bg-[#38D9C5]" /> Complete period
        </span>
        <span className="flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-sm border border-amber-400 bg-teal-900" />{" "}
          Incomplete period
        </span>
        <span className="flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-sm border border-dashed border-amber-400 bg-amber-950" />{" "}
          Overlap / uncertain
        </span>
        <span className="flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-sm border border-dashed border-slate-500" />{" "}
          Missing month (null)
        </span>
      </div>
    </div>
  );
}

export function MonthlyAnalyticsPanel({
  customerId,
  connectionId,
  refreshKey = 0,
}: Props) {
  const [selectedYear, setSelectedYear] = useState<number | undefined>(
    undefined
  );
  const [data, setData] = useState<MonthlyAnalyticsResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    setSelectedYear(undefined);
  }, [customerId, connectionId]);

  useEffect(() => {
    if (customerId === null || connectionId === null) {
      setData(null);
      setError("");
      return;
    }

    let cancelled = false;
    setLoading(true);
    setError("");

    getMonthlyAnalytics(customerId, connectionId, selectedYear)
      .then((res) => {
        if (!cancelled) setData(res);
      })
      .catch((err) => {
        if (!cancelled) {
          setError(
            err instanceof Error
              ? err.message
              : "Could not load monthly analytics."
          );
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [customerId, connectionId, selectedYear, refreshKey]);

  if (customerId === null || connectionId === null) {
    return (
      <section className="rounded-2xl border border-slate-800 bg-[#101b2d] p-6 text-center text-sm text-slate-400">
        Select a customer and service connection to view monthly electricity
        analytics.
      </section>
    );
  }

  if (loading && !data) {
    return (
      <section className="rounded-2xl border border-slate-800 bg-[#101b2d] p-6 text-center text-sm text-slate-400">
        Loading monthly analytics...
      </section>
    );
  }

  if (error) {
    return (
      <section className="rounded-2xl border border-red-900/80 bg-red-950/35 p-5 text-sm text-red-300">
        {error}
      </section>
    );
  }

  if (!data) return null;

  const summary = data.yearly_summary;
  const completeTotals = summary.complete_period_totals;
  const incompleteTotals = summary.incomplete_period_totals;

  return (
    <div className="space-y-6">
      {/* Header + year selector */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-800 bg-[#101b2d] px-6 py-4">
        <div>
          <p className="text-xs font-bold uppercase tracking-[0.18em] text-[#38D9C5]">
            MONTHLY ANALYTICS
          </p>
          <p className="mt-1 text-xs text-slate-400">
            {data.selected_year
              ? `${data.selected_year} · ${summary.months_with_data} of 12 months available${summary.is_partial_year ? " (partial year)" : ""}`
              : "No dated billing periods yet"}
          </p>
        </div>

        {data.available_years.length > 0 && (
          <select
            aria-label="Analytics year"
            value={data.selected_year ?? ""}
            onChange={(e) =>
              setSelectedYear(e.target.value ? Number(e.target.value) : undefined)
            }
            className="min-h-10 rounded-xl border border-slate-700 bg-[#0b1424] px-3 text-sm text-slate-100 outline-none focus:border-[#38D9C5]"
          >
            {data.available_years.map((yr) => (
              <option key={yr} value={yr}>
                {yr}
                {data.unreliable_years.includes(yr) ? " (conflict)" : ""}
              </option>
            ))}
          </select>
        )}
      </div>

      {/* Notices */}
      {data.notices.length > 0 && (
        <div className="rounded-2xl border border-amber-800/70 bg-amber-950/20 p-4 text-xs text-amber-200">
          <ul className="list-disc space-y-1 pl-5">
            {data.notices.map((n, i) => (
              <li key={i}>{n}</li>
            ))}
          </ul>
        </div>
      )}

      {/* No dated bills empty state */}
      {data.dated_bills_count === 0 ? (
        <section className="rounded-2xl border border-slate-800 bg-[#101b2d] p-7 text-center">
          <h3 className="text-base font-bold text-slate-100">
            {data.total_active_bills === 0
              ? "No saved bills for this connection yet"
              : "Billing dates needed for monthly charts"}
          </h3>
          <p className="mx-auto mt-2 max-w-lg text-xs leading-6 text-slate-400">
            {data.total_active_bills === 0
              ? "Upload a bill with a billing period to start tracking monthly consumption and spending."
              : "BillTruth never guesses months from upload date or due date. Existing undated or bill-date-only records are listed transparently below."}
          </p>
        </section>
      ) : (
        <>
          {/* Separate Complete vs Incomplete totals */}
          <section className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
            <div className="rounded-2xl border border-slate-800 bg-[#101b2d] p-5">
              <p className="text-xs font-semibold text-slate-400">
                Complete periods · Consumption
                {summary.is_partial_year ? " (partial)" : ""}
              </p>
              <p className="mt-3 text-2xl font-bold">
                {summary.totals_reliable
                  ? formatUnits(completeTotals.total_units)
                  : "Suppressed"}
              </p>
              <p className="mt-1 text-xs text-slate-500">
                {summary.totals_reliable
                  ? `${completeTotals.months_with_data} complete month(s)`
                  : "Overlap conflict detected"}
              </p>
            </div>

            <div className="rounded-2xl border border-slate-800 bg-[#101b2d] p-5">
              <p className="text-xs font-semibold text-slate-400">
                Complete periods · Spending
                {summary.is_partial_year ? " (partial)" : ""}
              </p>
              <p className="mt-3 text-2xl font-bold">
                {summary.totals_reliable
                  ? formatINR(completeTotals.total_bill_amount)
                  : "Suppressed"}
              </p>
              <p className="mt-1 text-xs text-slate-500">
                {summary.totals_reliable
                  ? `Avg: ${formatINR(completeTotals.avg_monthly_bill_amount)}/mo`
                  : "Overlap conflict detected"}
              </p>
            </div>

            <div className="rounded-2xl border border-amber-900/60 bg-[#101b2d] p-5">
              <p className="text-xs font-semibold text-amber-300">
                Incomplete periods (separate)
              </p>
              <p className="mt-3 text-2xl font-bold">
                {summary.totals_reliable
                  ? formatUnits(incompleteTotals.total_units)
                  : "Suppressed"}
              </p>
              <p className="mt-1 text-xs text-slate-500">
                {summary.totals_reliable
                  ? `${incompleteTotals.months_with_data} partial month(s) · ${formatINR(incompleteTotals.total_bill_amount)}`
                  : "Overlap conflict detected"}
              </p>
            </div>

            <div className="rounded-2xl border border-slate-800 bg-[#101b2d] p-5">
              <p className="text-xs font-semibold text-slate-400">
                High / Low (complete only)
              </p>
              <p className="mt-3 text-xs text-slate-200">
                High:{" "}
                <span className="font-semibold">
                  {summary.highest_consumption_month
                    ? `${summary.highest_consumption_month.label} (${summary.highest_consumption_month.value} u)`
                    : "—"}
                </span>
              </p>
              <p className="mt-1 text-xs text-slate-200">
                Low:{" "}
                <span className="font-semibold">
                  {summary.lowest_consumption_month
                    ? `${summary.lowest_consumption_month.label} (${summary.lowest_consumption_month.value} u)`
                    : "—"}
                </span>
              </p>
              <p className="mt-1.5 text-[11px] text-slate-500">
                Trend:{" "}
                {data.trends.available
                  ? `Units ${data.trends.units_direction || "—"} · Spend ${data.trends.amount_direction || "—"}`
                  : "Insufficient data"}
              </p>
            </div>
          </section>

          {/* Charts */}
          <BarChart
            title="Consumption by billing-period end month"
            months={data.months}
            metric="total_units"
            unitLabel="kWh / units"
          />
          <BarChart
            title="Spending by billing-period end month"
            months={data.months}
            metric="bill_amount"
            unitLabel="INR (₹)"
          />
        </>
      )}

      {/* Excluded undated / bill-date-only summary */}
      {(data.undated_bills_count > 0 || data.bill_date_only_count > 0) && (
        <section className="rounded-2xl border border-slate-800 bg-[#101b2d] p-5 text-xs">
          <h4 className="font-bold uppercase tracking-wider text-slate-300">
            Excluded from monthly timeline
          </h4>
          <p className="mt-1 text-slate-400">
            Bill-date-only: {data.bill_date_only_count} · Undated:{" "}
            {data.undated_bills_count} · Superseded excluded:{" "}
            {data.excluded_superseded_count}
          </p>
        </section>
      )}
    </div>
  );
}
