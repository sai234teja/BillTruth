import { useEffect, useRef, useState } from "react";
import type { Customer, ServiceConnection } from "../services/api";

type Props = {
  customers: Customer[];
  connections: ServiceConnection[];
  selectedCustomerId: number | null;
  selectedConnectionId: number | null;
  loadingCustomers: boolean;
  loadingConnections: boolean;
  onSelectCustomer: (customerId: number | null) => void;
  onSelectConnection: (connectionId: number | null) => void;
  onManageConnections: () => void;
};

export function ContextSwitcher({
  customers,
  connections,
  selectedCustomerId,
  selectedConnectionId,
  loadingCustomers,
  loadingConnections,
  onSelectCustomer,
  onSelectConnection,
  onManageConnections,
}: Props) {
  const [open, setOpen] = useState(false);
  const containerRef = useRef<HTMLDivElement>(null);

  const selectedCustomer = customers.find((c) => c.id === selectedCustomerId);
  const selectedConnection = connections.find(
    (c) => c.id === selectedConnectionId
  );

  useEffect(() => {
    if (!open) return;

    function handleClickOutside(event: MouseEvent) {
      if (
        containerRef.current &&
        !containerRef.current.contains(event.target as Node)
      ) {
        setOpen(false);
      }
    }

    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        setOpen(false);
      }
    }

    document.addEventListener("mousedown", handleClickOutside);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("mousedown", handleClickOutside);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [open]);

  const label = selectedCustomer
    ? selectedConnection
      ? `${selectedCustomer.display_name} · ${selectedConnection.connection_label}`
      : `${selectedCustomer.display_name} · Pick connection`
    : loadingCustomers
      ? "Loading..."
      : "No connection selected";

  return (
    <div ref={containerRef} className="relative">
      <button
        type="button"
        onClick={() => setOpen((prev) => !prev)}
        aria-expanded={open}
        aria-haspopup="dialog"
        aria-label="Switch active customer and service connection"
        className={`flex min-h-10 max-w-[230px] items-center gap-2 rounded-xl border px-3 text-left text-xs font-medium transition sm:max-w-[280px] sm:text-sm ${
          selectedCustomer && selectedConnection
            ? "border-teal-800/80 bg-[#0d1d2e] text-slate-100 hover:border-teal-500"
            : "border-slate-700 bg-[#111d30] text-slate-300 hover:border-teal-500"
        }`}
      >
        <span
          className={`h-2 w-2 shrink-0 rounded-full ${
            selectedCustomer && selectedConnection
              ? "bg-[#38D9C5]"
              : "bg-amber-400"
          }`}
        />
        <span className="truncate">{label}</span>
        <span className="ml-auto text-[10px] text-slate-400">
          {open ? "▲" : "▾"}
        </span>
      </button>

      {open && (
        <div
          role="dialog"
          aria-label="Customer and connection switcher"
          className="absolute right-0 z-40 mt-2 w-72 rounded-2xl border border-slate-700 bg-[#0f1a2b] p-4 shadow-2xl sm:w-80"
        >
          <p className="text-[11px] font-bold uppercase tracking-[0.16em] text-[#38D9C5]">
            Active Connection
          </p>

          <div className="mt-3 space-y-3">
            <div>
              <label
                htmlFor="switcher-customer"
                className="mb-1 block text-xs text-slate-400"
              >
                Customer
              </label>
              <select
                id="switcher-customer"
                value={selectedCustomerId ?? ""}
                disabled={loadingCustomers}
                onChange={(e) => {
                  const value = e.target.value;
                  onSelectCustomer(value ? Number(value) : null);
                }}
                className="min-h-10 w-full rounded-lg border border-slate-700 bg-[#0b1424] px-2.5 text-sm text-slate-100 outline-none focus:border-[#38D9C5]"
              >
                <option value="">
                  {customers.length === 0
                    ? "No customers yet"
                    : "Select customer"}
                </option>
                {customers.map((customer) => (
                  <option key={customer.id} value={customer.id}>
                    {customer.display_name}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label
                htmlFor="switcher-connection"
                className="mb-1 block text-xs text-slate-400"
              >
                Service connection
              </label>
              <select
                id="switcher-connection"
                value={selectedConnectionId ?? ""}
                disabled={!selectedCustomerId || loadingConnections}
                onChange={(e) => {
                  const value = e.target.value;
                  onSelectConnection(value ? Number(value) : null);
                  if (value) setOpen(false);
                }}
                className="min-h-10 w-full rounded-lg border border-slate-700 bg-[#0b1424] px-2.5 text-sm text-slate-100 outline-none focus:border-[#38D9C5] disabled:opacity-50"
              >
                <option value="">
                  {!selectedCustomerId
                    ? "Select customer first"
                    : loadingConnections
                      ? "Loading..."
                      : connections.length === 0
                        ? "No connections yet"
                        : "Select connection"}
                </option>
                {connections.map((conn) => (
                  <option key={conn.id} value={conn.id}>
                    {conn.connection_label}
                    {conn.provider ? ` · ${conn.provider}` : ""}
                    {conn.service_connection_number
                      ? ` · #${conn.service_connection_number}`
                      : ""}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="mt-4 flex items-center justify-between border-t border-slate-800 pt-3">
            <button
              type="button"
              onClick={() => {
                setOpen(false);
                onManageConnections();
              }}
              className="text-xs font-semibold text-[#38D9C5] hover:underline"
            >
              Manage connections →
            </button>

            <button
              type="button"
              onClick={() => setOpen(false)}
              className="rounded-lg px-2.5 py-1 text-xs text-slate-400 hover:bg-slate-800 hover:text-white"
            >
              Done
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
