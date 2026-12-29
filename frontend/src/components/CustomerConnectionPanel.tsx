import { useState } from "react";
import type { FormEvent } from "react";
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
  onCreateCustomer: (payload: {
    display_name: string;
    notes?: string;
  }) => Promise<void>;
  onCreateConnection: (payload: {
    connection_label: string;
    provider?: string;
    service_connection_number?: string;
    connection_type?: string;
  }) => Promise<void>;
};

export function CustomerConnectionPanel({
  customers,
  connections,
  selectedCustomerId,
  selectedConnectionId,
  loadingCustomers,
  loadingConnections,
  onSelectCustomer,
  onSelectConnection,
  onCreateCustomer,
  onCreateConnection,
}: Props) {
  const [showAddCustomer, setShowAddCustomer] = useState(false);
  const [customerName, setCustomerName] = useState("");
  const [customerNotes, setCustomerNotes] = useState("");
  const [creatingCustomer, setCreatingCustomer] = useState(false);

  const [showAddConnection, setShowAddConnection] = useState(false);
  const [connectionLabel, setConnectionLabel] = useState("");
  const [provider, setProvider] = useState("");
  const [connectionNumber, setConnectionNumber] = useState("");
  const [connectionType, setConnectionType] = useState("");
  const [creatingConnection, setCreatingConnection] = useState(false);

  const [localError, setLocalError] = useState("");

  const selectedCustomer = customers.find(
    (c) => c.id === selectedCustomerId
  );
  const selectedConnection = connections.find(
    (c) => c.id === selectedConnectionId
  );

  async function handleCustomerSubmit(event: FormEvent) {
    event.preventDefault();
    if (!customerName.trim()) {
      setLocalError("Please enter a customer display name.");
      return;
    }

    setLocalError("");
    setCreatingCustomer(true);
    try {
      await onCreateCustomer({
        display_name: customerName.trim(),
        notes: customerNotes.trim() || undefined,
      });
      setCustomerName("");
      setCustomerNotes("");
      setShowAddCustomer(false);
    } catch (err) {
      setLocalError(
        err instanceof Error ? err.message : "Could not create customer."
      );
    } finally {
      setCreatingCustomer(false);
    }
  }

  async function handleConnectionSubmit(event: FormEvent) {
    event.preventDefault();
    if (!selectedCustomerId) {
      setLocalError("Select a customer before adding a connection.");
      return;
    }
    if (!connectionLabel.trim()) {
      setLocalError("Please enter a connection label (e.g. Home, Shop).");
      return;
    }

    setLocalError("");
    setCreatingConnection(true);
    try {
      await onCreateConnection({
        connection_label: connectionLabel.trim(),
        provider: provider.trim() || undefined,
        service_connection_number: connectionNumber.trim() || undefined,
        connection_type: connectionType.trim() || undefined,
      });
      setConnectionLabel("");
      setProvider("");
      setConnectionNumber("");
      setConnectionType("");
      setShowAddConnection(false);
    } catch (err) {
      setLocalError(
        err instanceof Error ? err.message : "Could not create connection."
      );
    } finally {
      setCreatingConnection(false);
    }
  }

  return (
    <section
      id="profiles"
      className="rounded-2xl border border-slate-800 bg-[#101b2d] p-6"
    >
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="text-xs font-bold uppercase tracking-[0.18em] text-teal-400">
            CUSTOMER &amp; SERVICE CONNECTION
          </p>
          <h2 className="mt-2 text-lg font-bold">
            Active workspace scope
          </h2>
          <p className="mt-1 text-sm text-slate-400">
            Select a customer and electricity service connection. Bills and
            comparisons stay strictly isolated to this connection.
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => {
              setLocalError("");
              setShowAddCustomer((v) => !v);
              setShowAddConnection(false);
            }}
            className="min-h-10 rounded-xl border border-slate-700 bg-slate-900 px-3.5 text-xs font-semibold text-slate-200 transition hover:border-teal-500 hover:text-teal-300"
          >
            {showAddCustomer ? "Cancel" : "+ New customer"}
          </button>

          <button
            type="button"
            disabled={!selectedCustomerId}
            onClick={() => {
              setLocalError("");
              setShowAddConnection((v) => !v);
              setShowAddCustomer(false);
            }}
            className="min-h-10 rounded-xl border border-slate-700 bg-slate-900 px-3.5 text-xs font-semibold text-slate-200 transition hover:border-teal-500 hover:text-teal-300 disabled:opacity-40"
          >
            {showAddConnection ? "Cancel" : "+ New connection"}
          </button>
        </div>
      </div>

      {localError && (
        <div className="mt-4 rounded-xl border border-red-900/80 bg-red-950/40 px-4 py-3 text-xs text-red-300">
          {localError}
        </div>
      )}

      <div className="mt-5 grid gap-4 md:grid-cols-2">
        <div>
          <label
            htmlFor="customer-select"
            className="mb-2 block text-xs font-semibold uppercase tracking-wider text-slate-400"
          >
            Customer
          </label>
          <select
            id="customer-select"
            value={selectedCustomerId ?? ""}
            disabled={loadingCustomers}
            onChange={(e) => {
              const val = e.target.value;
              onSelectCustomer(val ? Number(val) : null);
            }}
            className="min-h-11 w-full rounded-xl border border-slate-700 bg-[#0b1424] px-3 text-sm text-slate-100 outline-none focus:border-teal-400"
          >
            <option value="">
              {loadingCustomers
                ? "Loading customers..."
                : customers.length === 0
                  ? "No customers yet — create one"
                  : "Select a customer"}
            </option>
            {customers.map((customer) => (
              <option key={customer.id} value={customer.id}>
                {customer.display_name} ({customer.connection_count}{" "}
                {customer.connection_count === 1
                  ? "connection"
                  : "connections"}
                )
              </option>
            ))}
          </select>
        </div>

        <div>
          <label
            htmlFor="connection-select"
            className="mb-2 block text-xs font-semibold uppercase tracking-wider text-slate-400"
          >
            Service connection
          </label>
          <select
            id="connection-select"
            value={selectedConnectionId ?? ""}
            disabled={!selectedCustomerId || loadingConnections}
            onChange={(e) => {
              const val = e.target.value;
              onSelectConnection(val ? Number(val) : null);
            }}
            className="min-h-11 w-full rounded-xl border border-slate-700 bg-[#0b1424] px-3 text-sm text-slate-100 outline-none focus:border-teal-400 disabled:opacity-50"
          >
            <option value="">
              {!selectedCustomerId
                ? "Select a customer first"
                : loadingConnections
                  ? "Loading connections..."
                  : connections.length === 0
                    ? "No connections yet — add one"
                    : "Select a service connection"}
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

      {/* Active selection summary */}
      <div className="mt-4 flex flex-wrap items-center gap-2 rounded-xl border border-slate-800 bg-[#0b1424] px-4 py-3 text-xs">
        {selectedCustomer && selectedConnection ? (
          <>
            <span className="h-2 w-2 rounded-full bg-teal-400" />
            <span className="text-slate-400">Active:</span>
            <span className="font-semibold text-teal-300">
              {selectedCustomer.display_name}
            </span>
            <span className="text-slate-600">/</span>
            <span className="font-semibold text-slate-200">
              {selectedConnection.connection_label}
            </span>
            {selectedConnection.provider && (
              <span className="rounded bg-slate-800 px-2 py-0.5 text-slate-300">
                {selectedConnection.provider}
              </span>
            )}
            {selectedConnection.service_connection_number && (
              <span className="rounded bg-slate-800 px-2 py-0.5 text-slate-300">
                USC/No: {selectedConnection.service_connection_number}
              </span>
            )}
          </>
        ) : (
          <>
            <span className="h-2 w-2 rounded-full bg-amber-400" />
            <span className="text-amber-300">
              No customer and service connection selected.
            </span>
            <span className="text-slate-500">
              Select or create one before saving new bills.
            </span>
          </>
        )}
      </div>

      {/* Create customer form */}
      {showAddCustomer && (
        <form
          onSubmit={handleCustomerSubmit}
          className="mt-4 grid gap-3 rounded-xl border border-teal-900/60 bg-[#0b1424] p-4 sm:grid-cols-2"
        >
          <p className="text-xs font-semibold text-teal-300 sm:col-span-2">
            Create new customer profile
          </p>
          <input
            type="text"
            placeholder="Display name (required)"
            value={customerName}
            onChange={(e) => setCustomerName(e.target.value)}
            className="min-h-10 rounded-lg border border-slate-700 bg-[#101b2d] px-3 text-sm text-slate-100 outline-none focus:border-teal-400"
          />
          <input
            type="text"
            placeholder="Notes (optional)"
            value={customerNotes}
            onChange={(e) => setCustomerNotes(e.target.value)}
            className="min-h-10 rounded-lg border border-slate-700 bg-[#101b2d] px-3 text-sm text-slate-100 outline-none focus:border-teal-400"
          />
          <div className="sm:col-span-2">
            <button
              type="submit"
              disabled={creatingCustomer}
              className="min-h-10 rounded-lg bg-teal-400 px-4 text-xs font-bold text-slate-950 transition hover:bg-teal-300 disabled:opacity-50"
            >
              {creatingCustomer ? "Creating..." : "Create customer"}
            </button>
          </div>
        </form>
      )}

      {/* Create service connection form */}
      {showAddConnection && selectedCustomer && (
        <form
          onSubmit={handleConnectionSubmit}
          className="mt-4 grid gap-3 rounded-xl border border-teal-900/60 bg-[#0b1424] p-4 sm:grid-cols-2"
        >
          <p className="text-xs font-semibold text-teal-300 sm:col-span-2">
            Add service connection for {selectedCustomer.display_name}
          </p>
          <input
            type="text"
            placeholder="Label, e.g. Home, Shop, Office (required)"
            value={connectionLabel}
            onChange={(e) => setConnectionLabel(e.target.value)}
            className="min-h-10 rounded-lg border border-slate-700 bg-[#101b2d] px-3 text-sm text-slate-100 outline-none focus:border-teal-400"
          />
          <input
            type="text"
            placeholder="Provider, e.g. TGNPDCL / TGSPDCL (optional)"
            value={provider}
            onChange={(e) => setProvider(e.target.value)}
            className="min-h-10 rounded-lg border border-slate-700 bg-[#101b2d] px-3 text-sm text-slate-100 outline-none focus:border-teal-400"
          />
          <input
            type="text"
            placeholder="USC / Service connection number (optional)"
            value={connectionNumber}
            onChange={(e) => setConnectionNumber(e.target.value)}
            className="min-h-10 rounded-lg border border-slate-700 bg-[#101b2d] px-3 text-sm text-slate-100 outline-none focus:border-teal-400"
          />
          <input
            type="text"
            placeholder="Connection type, e.g. Domestic / Commercial (optional)"
            value={connectionType}
            onChange={(e) => setConnectionType(e.target.value)}
            className="min-h-10 rounded-lg border border-slate-700 bg-[#101b2d] px-3 text-sm text-slate-100 outline-none focus:border-teal-400"
          />
          <div className="sm:col-span-2">
            <button
              type="submit"
              disabled={creatingConnection}
              className="min-h-10 rounded-lg bg-teal-400 px-4 text-xs font-bold text-slate-950 transition hover:bg-teal-300 disabled:opacity-50"
            >
              {creatingConnection ? "Adding..." : "Add service connection"}
            </button>
          </div>
        </form>
      )}
    </section>
  );
}
