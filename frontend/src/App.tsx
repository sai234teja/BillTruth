import { useEffect, useRef, useState } from "react";

import {
  extractBill,
  saveBill,
  getBillHistory,
  compareSavedBill,
  explainBill,
  getCustomers,
  createCustomer,
  getConnections,
  createConnection,
  DuplicateConflictError,
} from "./services/api";

import type {
  ExtractedBill,
  SavedBill,
  BillFields,
  BillComparison,
  ExplanationResponse,
  Customer,
  ServiceConnection,
  ConnectionMatchCandidate,
} from "./services/api";

import { CustomerConnectionPanel } from "./components/CustomerConnectionPanel";
import { ContextSwitcher } from "./components/ContextSwitcher";
import { BillTruthLogo } from "./components/BillTruthLogo";
import { UploadDropzone } from "./components/UploadDropzone";
import { ExtractionReviewForm } from "./components/ExtractionReviewForm";
import { ConnectionMatchPanel } from "./components/ConnectionMatchPanel";
import { MonthlyAnalyticsPanel } from "./components/MonthlyAnalyticsPanel";
import { EditSavedBillModal } from "./components/EditSavedBillModal";
import { validateBillFile } from "./utils/fileValidation";
import {
  billFieldsToDraft,
  canSubmitSave,
  validateBillDraft,
} from "./utils/billValidation";
import type { BillDraft, BillFieldKey } from "./utils/billValidation";
import {
  loadSavedLanguage,
  loadSavedSelection,
  saveLanguage,
  saveSelection,
  validateSavedConnectionId,
  validateSavedCustomerId,
} from "./utils/contextStorage";
import type { SupportedLanguage } from "./utils/contextStorage";

type Section = "home" | "analyze" | "insights" | "connections";

const NAV_ITEMS: { id: Section; label: string; icon: string }[] = [
  { id: "home", label: "Home", icon: "⌂" },
  { id: "analyze", label: "Analyze", icon: "＋" },
  { id: "insights", label: "Insights", icon: "◈" },
  { id: "connections", label: "My Connections", icon: "▤" },
];

function fileTypeBadge(filename: string): string {
  const ext = filename.includes(".")
    ? filename.split(".").pop()?.toUpperCase() ?? ""
    : "";
  if (ext === "JPEG") return "JPG";
  if (ext === "TIFF") return "TIF";
  return ext && ext.length <= 4 ? ext : "DOC";
}

function App() {
  const [language, setLanguage] = useState<SupportedLanguage>(() =>
    loadSavedLanguage()
  );
  const [activeSection, setActiveSection] = useState<Section>("home");

  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [extraction, setExtraction] = useState<ExtractedBill | null>(null);
  const [reviewDraft, setReviewDraft] = useState<BillDraft | null>(null);
  const [warningsAcknowledged, setWarningsAcknowledged] = useState(false);

  const [history, setHistory] = useState<SavedBill[]>([]);
  const [legacyBills, setLegacyBills] = useState<SavedBill[]>([]);
  const [showLegacy, setShowLegacy] = useState(false);

  const [customers, setCustomers] = useState<Customer[]>([]);
  const [connections, setConnections] = useState<ServiceConnection[]>([]);
  const [selectedCustomerId, setSelectedCustomerId] = useState<number | null>(
    null
  );
  const [selectedConnectionId, setSelectedConnectionId] = useState<
    number | null
  >(null);
  const [loadingCustomers, setLoadingCustomers] = useState(true);
  const [loadingConnections, setLoadingConnections] = useState(false);

  const [comparison, setComparison] = useState<BillComparison | null>(null);
  const [comparisonCurrentId, setComparisonCurrentId] = useState<number | null>(
    null
  );
  const [comparisonCandidates, setComparisonCandidates] = useState<SavedBill[]>(
    []
  );
  const [explanation, setExplanation] =
    useState<ExplanationResponse | null>(null);

  const [extracting, setExtracting] = useState(false);
  const [saving, setSaving] = useState(false);
  const [loadingHistory, setLoadingHistory] = useState(true);
  const [explaining, setExplaining] = useState(false);

  const [error, setError] = useState("");
  const [uploadError, setUploadError] = useState("");
  const [success, setSuccess] = useState("");
  const [notice, setNotice] = useState("");
  const [comparisonMessage, setComparisonMessage] = useState("");
  const [editingBill, setEditingBill] = useState<SavedBill | null>(null);
  const [analyticsRefreshKey, setAnalyticsRefreshKey] = useState(0);
  const [duplicateConflict, setDuplicateConflict] = useState<{
    message: string;
    reasons: string[];
    conflictingBillIds: number[];
  } | null>(null);
  const [supersedesBillId, setSupersedesBillId] = useState<number | null>(null);
  const [revisionReason, setRevisionReason] = useState("");

  const extractionControllerRef = useRef<AbortController | null>(null);
  const extractionSeqRef = useRef(0);
  const saveInFlightRef = useRef(false);

  useEffect(() => {
    return () => {
      extractionControllerRef.current?.abort();
    };
  }, []);

  async function refreshCustomers(): Promise<Customer[]> {
    const data = await getCustomers();
    setCustomers(data.customers);
    return data.customers;
  }

  async function refreshConnections(
    customerId: number | null
  ): Promise<ServiceConnection[]> {
    if (customerId === null) {
      setConnections([]);
      return [];
    }
    setLoadingConnections(true);
    try {
      const data = await getConnections(customerId);
      setConnections(data.connections);
      return data.connections;
    } finally {
      setLoadingConnections(false);
    }
  }

  async function refreshLegacyBills() {
    const data = await getBillHistory({ legacy_only: true });
    setLegacyBills(data.bills);
  }

  async function refreshHistory(
    customerId: number | null = selectedCustomerId,
    connectionId: number | null = selectedConnectionId
  ) {
    if (customerId === null || connectionId === null) {
      setHistory([]);
      return;
    }
    const data = await getBillHistory({
      customer_id: customerId,
      service_connection_id: connectionId,
    });
    setHistory(data.bills);
  }

  // Load initial data and validate remembered customer/connection against live backend
  useEffect(() => {
    async function loadInitialData() {
      const remembered = loadSavedSelection();

      try {
        const [liveCustomers] = await Promise.all([
          refreshCustomers(),
          refreshLegacyBills(),
        ]);

        const validCustomerId = validateSavedCustomerId(
          remembered.customerId,
          liveCustomers
        );

        if (remembered.customerId !== null && validCustomerId === null) {
          saveSelection(null, null);
          setNotice(
            "Your previously selected customer is no longer available. Please select a customer and connection."
          );
          return;
        }

        if (validCustomerId !== null) {
          setSelectedCustomerId(validCustomerId);
          const liveConnections = await refreshConnections(validCustomerId);
          const validConnectionId = validateSavedConnectionId(
            remembered.connectionId,
            validCustomerId,
            liveConnections
          );

          if (
            remembered.connectionId !== null &&
            validConnectionId === null
          ) {
            saveSelection(validCustomerId, null);
            setNotice(
              "Your previously selected service connection is no longer available for this customer. Please pick a connection."
            );
            return;
          }

          if (validConnectionId !== null) {
            setSelectedConnectionId(validConnectionId);
            saveSelection(validCustomerId, validConnectionId);
            await refreshHistory(validCustomerId, validConnectionId);
          }
        }
      } catch (err) {
        setError(
          err instanceof Error
            ? err.message
            : "Could not load initial workspace data."
        );
      } finally {
        setLoadingCustomers(false);
        setLoadingHistory(false);
      }
    }

    loadInitialData();
  }, []);

  function navigate(section: Section) {
    setActiveSection(section);
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  function handleLanguageChange(nextLanguage: SupportedLanguage) {
    setLanguage(nextLanguage);
    saveLanguage(nextLanguage);
  }

  async function handleSelectCustomer(customerId: number | null) {
    setSelectedCustomerId(customerId);
    setSelectedConnectionId(null);
    saveSelection(customerId, null);
    setHistory([]);
    setComparison(null);
    setExplanation(null);
    setComparisonMessage("");
    setNotice("");
    try {
      await refreshConnections(customerId);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Could not load service connections."
      );
    }
  }

  async function handleSelectConnection(connectionId: number | null) {
    setSelectedConnectionId(connectionId);
    saveSelection(selectedCustomerId, connectionId);
    setComparison(null);
    setExplanation(null);
    setComparisonMessage("");
    setNotice("");
    if (selectedCustomerId === null || connectionId === null) {
      setHistory([]);
      return;
    }
    setLoadingHistory(true);
    try {
      await refreshHistory(selectedCustomerId, connectionId);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not load bill history."
      );
    } finally {
      setLoadingHistory(false);
    }
  }

  async function handleCreateCustomer(payload: {
    display_name: string;
    notes?: string;
  }) {
    const created = await createCustomer(payload);
    await refreshCustomers();
    await handleSelectCustomer(created.id);
    setSuccess(`Customer "${created.display_name}" created.`);
  }

  async function handleCreateConnection(payload: {
    connection_label: string;
    provider?: string;
    service_connection_number?: string;
    connection_type?: string;
  }) {
    if (selectedCustomerId === null) return;
    const created = await createConnection(selectedCustomerId, payload);
    await refreshCustomers();
    await refreshConnections(selectedCustomerId);
    await handleSelectConnection(created.id);
    setSuccess(`Service connection "${created.connection_label}" added.`);
  }

  function documentLanguage() {
    if (language === "te") return "te-IN";
    if (language === "hi") return "hi-IN";
    return "en-IN";
  }

  function abortInFlightExtraction() {
    extractionSeqRef.current += 1;
    if (extractionControllerRef.current) {
      extractionControllerRef.current.abort();
      extractionControllerRef.current = null;
    }
  }

  function handleCancelExtraction() {
    abortInFlightExtraction();
    setExtracting(false);
    setSelectedFile(null);
    setExtraction(null);
    setReviewDraft(null);
    setWarningsAcknowledged(false);
    setUploadError("");
    setSuccess("");
    setNotice("Extraction cancelled. No bill was saved.");
  }

  function handleClearFile() {
    abortInFlightExtraction();
    setExtracting(false);
    setSelectedFile(null);
    setExtraction(null);
    setReviewDraft(null);
    setWarningsAcknowledged(false);
    setUploadError("");
    setComparison(null);
    setExplanation(null);
    setComparisonMessage("");
  }

  async function handleFileSelected(file: File) {
    const validation = validateBillFile(file);
    if (!validation.valid) {
      setUploadError(validation.error);
      setError("");
      setSuccess("");
      return;
    }

    // Cancel any previous in-flight request to prevent duplicate/stale responses
    abortInFlightExtraction();
    const requestSeq = extractionSeqRef.current;
    const controller = new AbortController();
    extractionControllerRef.current = controller;

    setSelectedFile(file);
    setExtraction(null);
    setReviewDraft(null);
    setWarningsAcknowledged(false);
    setUploadError("");
    setError("");
    setSuccess("");
    setNotice("");
    setComparison(null);
    setExplanation(null);
    setComparisonMessage("");
    setExtracting(true);

    // Move straight to Analyze so user sees extraction progress and review stage
    if (activeSection !== "analyze") {
      setActiveSection("analyze");
      window.scrollTo({ top: 0, behavior: "smooth" });
    }

    try {
      const result = await extractBill(
        file,
        documentLanguage(),
        controller.signal
      );

      if (requestSeq !== extractionSeqRef.current) return;

      setExtraction(result);
      setReviewDraft(billFieldsToDraft(result.extracted_fields));
      setWarningsAcknowledged(false);
      setSuccess(
        selectedCustomerId && selectedConnectionId
          ? "Bill details extracted. Review and edit if needed before saving."
          : "Bill details extracted. Review details, then select or create a customer and service connection before saving."
      );
    } catch (err) {
      if (
        requestSeq !== extractionSeqRef.current ||
        (err instanceof DOMException && err.name === "AbortError")
      ) {
        return;
      }
      const message =
        err instanceof Error
          ? err.message
          : "Could not extract this bill. Please try again or replace the file.";
      setUploadError(message);
      setError(message);
    } finally {
      if (requestSeq === extractionSeqRef.current) {
        setExtracting(false);
        extractionControllerRef.current = null;
      }
    }
  }

  function toBillFields(bill: SavedBill): BillFields {
    return {
      bill_id: bill.bill_id,
      provider: bill.provider,
      billing_days: bill.billing_days,
      total_units: bill.total_units,
      bill_amount: bill.bill_amount,
      meter_reading_start: bill.meter_reading_start,
      meter_reading_end: bill.meter_reading_end,
    };
  }

  function handleReviewFieldChange(key: BillFieldKey, value: string) {
    setReviewDraft((prev) => {
      if (!prev) return prev;
      return { ...prev, [key]: value };
    });
    setWarningsAcknowledged(false);
  }

  function handleResetToOcr() {
    if (!extraction) return;
    setReviewDraft(billFieldsToDraft(extraction.extracted_fields));
    setWarningsAcknowledged(false);
  }

  async function handleConfirmMatchedCandidate(
    candidate: ConnectionMatchCandidate
  ) {
    setSelectedCustomerId(candidate.customer_id);
    setSelectedConnectionId(candidate.connection_id);
    saveSelection(candidate.customer_id, candidate.connection_id);
    setNotice("");
    setError("");
    setLoadingHistory(true);
    try {
      await refreshConnections(candidate.customer_id);
      await refreshHistory(candidate.customer_id, candidate.connection_id);
      setSuccess(
        `Connection confirmed: ${candidate.customer_name} · ${candidate.connection_label}.`
      );
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Could not switch to the selected connection."
      );
    } finally {
      setLoadingHistory(false);
    }
  }

  async function handleSave(revisionOptions?: {
    allowRevised?: boolean;
    supersedesBillId?: number | null;
    revisionReason?: string;
  }) {
    if (!extraction || !selectedFile || !reviewDraft) return;
    if (saveInFlightRef.current) return;

    if (selectedCustomerId === null || selectedConnectionId === null) {
      setError(
        "Please select a customer and service connection before saving this bill."
      );
      return;
    }

    const validation = validateBillDraft(
      reviewDraft,
      extraction.extracted_fields
    );
    if (
      !canSubmitSave({
        validation,
        hasSelectedConnection: true,
        warningsAcknowledged,
        saving,
        extracting,
      })
    ) {
      setError(
        validation.errors.length > 0
          ? "Please fix the highlighted validation errors before saving."
          : "Please acknowledge the flagged warning items before saving."
      );
      return;
    }

    saveInFlightRef.current = true;
    setSaving(true);
    setError("");
    setSuccess("");
    setNotice("");
    setComparison(null);
    setExplanation(null);
    setComparisonMessage("");
    if (!revisionOptions?.allowRevised) {
      setDuplicateConflict(null);
    }

    try {
      const savedResult = await saveBill(
        extraction,
        selectedFile.name,
        {
          customer_id: selectedCustomerId,
          service_connection_id: selectedConnectionId,
        },
        validation.fields,
        revisionOptions
      );

      setDuplicateConflict(null);
      setSupersedesBillId(null);
      setRevisionReason("");
      setSuccess(
        revisionOptions?.allowRevised
          ? "Revised/corrected bill saved. Original bill record preserved for audit."
          : "Bill saved successfully."
      );

      await Promise.all([
        refreshHistory(selectedCustomerId, selectedConnectionId),
        refreshCustomers(),
        refreshConnections(selectedCustomerId),
      ]);

      const comparisonResult = await compareSavedBill(savedResult.bill.id);
      setComparisonCurrentId(savedResult.bill.id);
      setComparisonCandidates(comparisonResult.candidate_bills ?? []);

      if (!comparisonResult.comparison_available) {
        setComparisonMessage(comparisonResult.message);
        setExtraction(null);
        setReviewDraft(null);
        setWarningsAcknowledged(false);
        setSelectedFile(null);
        return;
      }

      setComparison(comparisonResult.comparison);
      setComparisonMessage(comparisonResult.message);

      if (comparisonResult.previous_bill && comparisonResult.current_bill) {
        setExplaining(true);

        try {
          const aiResult = await explainBill({
            previous_bill: toBillFields(comparisonResult.previous_bill),
            current_bill: toBillFields(comparisonResult.current_bill),
            language,
          });

          setExplanation(aiResult);
          setSuccess("Bill saved, compared and explained successfully.");
        } catch (err) {
          setError(
            "Bill was saved and compared, but AI explanation failed: " +
              (err instanceof Error ? err.message : "Unknown error")
          );
        } finally {
          setExplaining(false);
        }
      }

      setExtraction(null);
      setReviewDraft(null);
      setWarningsAcknowledged(false);
      setSelectedFile(null);
    } catch (err) {
      if (err instanceof DuplicateConflictError) {
        setDuplicateConflict({
          message: err.message,
          reasons: err.reasons,
          conflictingBillIds: err.conflictingBillIds,
        });
        // Require explicit user choice rather than pre-selecting index 0
        setSupersedesBillId(null);
        setError("");
      } else {
        setError(
          err instanceof Error ? err.message : "Could not save this bill."
        );
      }
    } finally {
      saveInFlightRef.current = false;
      setSaving(false);
    }
  }

  async function handleSelectPreviousForComparison(previousBillId: number) {
    if (comparisonCurrentId === null) return;
    setError("");
    setExplanation(null);
    try {
      const comparisonResult = await compareSavedBill(
        comparisonCurrentId,
        previousBillId
      );
      setComparisonMessage(comparisonResult.message);
      setComparisonCandidates(comparisonResult.candidate_bills ?? []);
      if (!comparisonResult.comparison_available) {
        setComparison(null);
        return;
      }
      setComparison(comparisonResult.comparison);
      if (comparisonResult.previous_bill && comparisonResult.current_bill) {
        setExplaining(true);
        try {
          const aiResult = await explainBill({
            previous_bill: toBillFields(comparisonResult.previous_bill),
            current_bill: toBillFields(comparisonResult.current_bill),
            language,
          });
          setExplanation(aiResult);
        } catch (err) {
          setError(
            "Comparison completed, but AI explanation failed: " +
              (err instanceof Error ? err.message : "Unknown error")
          );
        } finally {
          setExplaining(false);
        }
      }
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not compare selected bills."
      );
    }
  }

  function displayValue(value: string | number | null | undefined) {
    if (value === null || value === undefined || value === "") {
      return "Not available";
    }
    return String(value);
  }

  function formatCurrency(value: number | null) {
    if (value === null) return "Not available";

    return new Intl.NumberFormat("en-IN", {
      style: "currency",
      currency: "INR",
      maximumFractionDigits: 2,
    }).format(value);
  }

  function formatDate(value: string) {
    const normalized = value.includes("T") ? value : value.replace(" ", "T") + "Z";
    return new Date(normalized).toLocaleDateString("en-IN", {
      day: "2-digit",
      month: "short",
      year: "numeric",
    });
  }

  const reviewValidation =
    extraction && reviewDraft
      ? validateBillDraft(reviewDraft, extraction.extracted_fields)
      : null;
  const latestBill = history[0];
  const activeCustomer = customers.find((c) => c.id === selectedCustomerId);
  const activeConnection = connections.find(
    (c) => c.id === selectedConnectionId
  );

  const totalBills = history.length;
  const latestAmount = latestBill
    ? formatCurrency(latestBill.bill_amount)
    : "—";
  const latestUnits = latestBill?.total_units ?? null;
  const activeSectionLabel =
    NAV_ITEMS.find((item) => item.id === activeSection)?.label ?? "Home";

  return (
    <div className="min-h-screen bg-[#080f1d] text-slate-100">
      {/* SIDEBAR */}
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-64 flex-col border-r border-slate-800/80 bg-[#0b1424] lg:flex">
        <div className="flex h-20 items-center gap-3 border-b border-slate-800/80 px-7">
          <BillTruthLogo size={42} className="shrink-0" />
          <div>
            <h1 className="text-xl font-bold tracking-tight">
              Bill<span className="text-[#38D9C5]">Truth</span>
            </h1>
            <p className="text-[10px] uppercase tracking-[0.2em] text-slate-500">
              Electricity intelligence
            </p>
          </div>
        </div>

        <div className="px-5 pt-8">
          <p className="mb-3 px-3 text-[10px] font-bold uppercase tracking-[0.2em] text-slate-500">
            Workspace
          </p>

          <nav className="space-y-2" aria-label="Main navigation">
            {NAV_ITEMS.map((item) => (
              <button
                key={item.id}
                type="button"
                onClick={() => navigate(item.id)}
                aria-current={activeSection === item.id ? "page" : undefined}
                className={`flex min-h-11 w-full items-center gap-3 rounded-xl px-4 text-sm font-medium transition ${
                  activeSection === item.id
                    ? "bg-teal-400/10 text-[#38D9C5]"
                    : "text-slate-400 hover:bg-slate-800/70 hover:text-white"
                }`}
              >
                <span className="text-lg">{item.icon}</span>
                {item.label}
                {item.id === "connections" && (
                  <span className="ml-auto rounded-md bg-slate-800 px-2 py-0.5 text-xs text-slate-400">
                    {customers.length}
                  </span>
                )}
              </button>
            ))}
          </nav>
        </div>

        <div className="mt-auto p-5">
          <div className="rounded-2xl border border-teal-900/70 bg-gradient-to-br from-teal-950/70 to-slate-900 p-4">
            <div className="flex items-center gap-2">
              <span className="h-2 w-2 rounded-full bg-[#38D9C5]" />
              <p className="text-xs font-semibold text-[#38D9C5]">
                AI POWERED ANALYSIS
              </p>
            </div>
            <p className="mt-3 text-sm leading-6 text-slate-300">
              Upload → Extract → Confirm → Save → Understand.
            </p>
            <p className="mt-3 text-xs text-slate-500">
              Powered by Sarvam AI
            </p>
          </div>

          <p className="mt-5 text-center text-[11px] text-slate-600">
            BillTruth · Version 0.7
          </p>
        </div>
      </aside>

      {/* MAIN AREA */}
      <div className="min-h-screen lg:pl-64">
        {/* TOP BAR */}
        <header className="sticky top-0 z-20 border-b border-slate-800/80 bg-[#080f1d]/90 backdrop-blur-xl">
          <div className="flex min-h-20 flex-wrap items-center justify-between gap-3 px-5 py-3 sm:px-8">
            <div>
              <p className="text-xs text-slate-500">
                BillTruth /{" "}
                <span className="text-slate-300">{activeSectionLabel}</span>
              </p>
              <h2 className="mt-0.5 text-lg font-semibold">
                {activeSectionLabel}
              </h2>
            </div>

            <div className="flex flex-wrap items-center gap-2.5 sm:gap-3">
              <ContextSwitcher
                customers={customers}
                connections={connections}
                selectedCustomerId={selectedCustomerId}
                selectedConnectionId={selectedConnectionId}
                loadingCustomers={loadingCustomers}
                loadingConnections={loadingConnections}
                onSelectCustomer={handleSelectCustomer}
                onSelectConnection={handleSelectConnection}
                onManageConnections={() => navigate("connections")}
              />

              <select
                id="language"
                aria-label="Language"
                value={language}
                onChange={(event) =>
                  handleLanguageChange(event.target.value as SupportedLanguage)
                }
                className="min-h-10 rounded-xl border border-slate-700 bg-[#111d30] px-3 text-xs text-slate-200 outline-none transition focus:border-[#38D9C5] sm:text-sm"
              >
                <option value="te">తెలుగు</option>
                <option value="hi">हिन्दी</option>
                <option value="en">English</option>
              </select>

              <div
                className="hidden h-10 w-10 items-center justify-center sm:flex"
                title="BillTruth"
              >
                <BillTruthLogo size={38} />
              </div>
            </div>
          </div>

          {/* MOBILE NAVIGATION */}
          <nav
            aria-label="Mobile navigation"
            className="flex gap-2 overflow-x-auto border-t border-slate-800/70 px-5 py-2.5 lg:hidden"
          >
            {NAV_ITEMS.map((item) => (
              <button
                key={item.id}
                type="button"
                onClick={() => navigate(item.id)}
                aria-current={activeSection === item.id ? "page" : undefined}
                className={`min-h-10 shrink-0 rounded-lg px-3.5 text-sm font-medium ${
                  activeSection === item.id
                    ? "bg-teal-400/10 text-[#38D9C5]"
                    : "bg-slate-900 text-slate-400"
                }`}
              >
                {item.label}
              </button>
            ))}
          </nav>
        </header>

        <main className="mx-auto max-w-7xl space-y-6 px-5 py-7 sm:px-8 sm:py-9">
          {/* STATUS MESSAGES */}
          {error && (
            <div className="rounded-xl border border-red-900/80 bg-red-950/40 p-4 text-sm text-red-300">
              {error}
            </div>
          )}

          {notice && (
            <div className="rounded-xl border border-amber-900/70 bg-amber-950/30 p-4 text-sm text-amber-200">
              {notice}
            </div>
          )}

          {success && (
            <div className="rounded-xl border border-teal-900/80 bg-teal-950/30 p-4 text-sm text-teal-300">
              {success}
            </div>
          )}

          {/* ==================== HOME VIEW ==================== */}
          {activeSection === "home" && (
            <div className="space-y-7">
              <section className="rounded-2xl border border-slate-800 bg-gradient-to-br from-[#101b2d] to-[#0b1424] p-6 sm:p-8">
                <div className="mb-6 max-w-2xl">
                  <p className="text-xs font-bold uppercase tracking-[0.22em] text-[#38D9C5]">
                    {activeCustomer && activeConnection
                      ? `${activeCustomer.display_name} · ${activeConnection.connection_label}`
                      : "ELECTRICITY INTELLIGENCE"}
                  </p>
                  <h1 className="mt-2.5 text-3xl font-bold tracking-tight sm:text-4xl">
                    Understand every{" "}
                    <span className="text-[#38D9C5]">unit.</span>
                  </h1>
                  <p className="mt-2.5 text-sm leading-7 text-slate-400 sm:text-base">
                    Drop or select a bill below — extraction starts
                    automatically. Nothing is saved until you review and
                    confirm.
                  </p>
                </div>

                <UploadDropzone
                  compact
                  selectedFile={selectedFile}
                  extracting={extracting}
                  saving={saving}
                  validationError={uploadError}
                  onFileSelected={handleFileSelected}
                  onCancelExtraction={handleCancelExtraction}
                  onClearFile={handleClearFile}
                />
              </section>

              {/* KPI CARDS */}
              <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
                <div className="rounded-2xl border border-slate-800 bg-[#101b2d] p-5">
                  <p className="text-sm text-slate-400">Latest bill amount</p>
                  <p className="mt-4 break-words text-2xl font-bold tabular-nums">
                    {loadingHistory ? "—" : latestAmount}
                  </p>
                  <p className="mt-2 text-xs text-slate-500">
                    {latestBill
                      ? `Saved ${formatDate(latestBill.created_at)}`
                      : activeConnection
                        ? "No bills for this connection yet"
                        : "Select a connection or upload a bill"}
                  </p>
                </div>

                <div className="rounded-2xl border border-slate-800 bg-[#101b2d] p-5">
                  <p className="text-sm text-slate-400">Latest consumption</p>
                  <p className="mt-4 text-3xl font-bold tabular-nums">
                    {loadingHistory || latestUnits === null ? "—" : latestUnits}
                    {latestUnits !== null && (
                      <span className="ml-2 text-sm font-medium text-slate-400">
                        units
                      </span>
                    )}
                  </p>
                  <p className="mt-2 text-xs text-slate-500">
                    {latestBill
                      ? "From latest saved bill on this connection"
                      : "No consumption data yet"}
                  </p>
                </div>

                <div className="rounded-2xl border border-slate-800 bg-[#101b2d] p-5 sm:col-span-2 xl:col-span-1">
                  <p className="text-sm text-slate-400">
                    Bills on this connection
                  </p>
                  <p className="mt-4 text-3xl font-bold tabular-nums">
                    {loadingHistory ? "—" : totalBills}
                  </p>
                  <p className="mt-2 text-xs text-slate-500">
                    {activeConnection
                      ? `${activeConnection.connection_label} history`
                      : "Isolated per service connection"}
                  </p>
                </div>
              </section>

              {/* RECENT BILLS */}
              <section className="rounded-2xl border border-slate-800 bg-[#101b2d]">
                <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 px-6 py-4">
                  <h2 className="text-base font-bold">Recent bills</h2>
                  <button
                    type="button"
                    onClick={() => navigate("insights")}
                    className="text-xs font-semibold text-[#38D9C5] hover:underline"
                  >
                    View insights →
                  </button>
                </div>

                <div className="p-6">
                  {loadingHistory ? (
                    <p className="py-6 text-center text-sm text-slate-400">
                      Loading saved bills...
                    </p>
                  ) : history.length === 0 ? (
                    <div className="py-8 text-center">
                      <p className="text-sm font-semibold text-slate-200">
                        {activeCustomer && activeConnection
                          ? `No bills saved for ${activeConnection.connection_label} yet`
                          : "Ready when you are"}
                      </p>
                      <p className="mx-auto mt-2 max-w-sm text-xs leading-6 text-slate-400">
                        {activeCustomer && activeConnection
                          ? "Upload a bill for this connection to start tracking usage and spending."
                          : "Upload your first electricity bill — we will extract details first, then help you assign or create a connection."}
                      </p>
                      <button
                        type="button"
                        onClick={() => navigate("analyze")}
                        className="mt-4 min-h-10 rounded-xl bg-[#38D9C5] px-5 text-xs font-bold text-slate-950 hover:bg-teal-300"
                      >
                        Upload a bill
                      </button>
                    </div>
                  ) : (
                    <div className="divide-y divide-slate-800/80">
                      {history.slice(0, 5).map((bill) => (
                        <div
                          key={bill.id}
                          className="flex flex-wrap items-center justify-between gap-3 py-4"
                        >
                          <div className="flex min-w-0 items-center gap-3">
                            <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-teal-400/10 text-xs font-bold text-[#38D9C5]">
                              {fileTypeBadge(bill.filename)}
                            </div>
                            <div className="min-w-0">
                              <p className="truncate text-sm font-semibold text-slate-200">
                                {bill.filename}
                                {bill.is_superseded === 1 && (
                                  <span className="ml-2 rounded bg-amber-500/20 px-1.5 py-0.5 text-[10px] font-bold uppercase text-amber-300">
                                    Superseded
                                  </span>
                                )}
                                {bill.supersedes_bill_id ? (
                                  <span className="ml-2 rounded bg-teal-500/20 px-1.5 py-0.5 text-[10px] font-bold uppercase text-[#38D9C5]">
                                    Revised (#{bill.supersedes_bill_id})
                                  </span>
                                ) : null}
                              </p>
                              <p className="mt-0.5 text-xs text-slate-500">
                                {bill.provider || "Provider unknown"} ·{" "}
                                {formatDate(bill.created_at)}
                              </p>
                            </div>
                          </div>

                          <div className="flex items-center gap-3">
                            <div className="text-right">
                              <p className="text-sm font-semibold text-white">
                                {formatCurrency(bill.bill_amount)}
                              </p>
                              <p className="text-xs text-slate-400">
                                {bill.total_units === null
                                  ? "Units: N/A"
                                  : `${bill.total_units} units`}
                              </p>
                            </div>
                            {bill.is_superseded === 1 ? (
                              <span className="rounded-lg border border-slate-700 px-2.5 py-1 text-[11px] text-slate-500">
                                Read-only
                              </span>
                            ) : (
                              <button
                                type="button"
                                onClick={() => setEditingBill(bill)}
                                className="min-h-9 rounded-lg border border-slate-700 px-3 text-xs font-semibold text-slate-200 transition hover:border-[#38D9C5] hover:text-[#38D9C5]"
                              >
                                Edit Details
                              </button>
                            )}
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </section>
            </div>
          )}

          {/* ==================== ANALYZE VIEW ==================== */}
          {activeSection === "analyze" && (
            <div className="space-y-6">
              <section className="overflow-hidden rounded-2xl border border-slate-800 bg-[#101b2d]">
                <div className="border-b border-slate-800 px-6 py-5 sm:px-8">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div>
                      <p className="text-xs font-bold uppercase tracking-[0.18em] text-[#38D9C5]">
                        UPLOAD → EXTRACT → CONFIRM → SAVE → UNDERSTAND
                      </p>
                      <h2 className="mt-1.5 text-xl font-bold">
                        Analyze an electricity bill
                      </h2>
                      <p className="mt-1.5 text-sm text-slate-400">
                        You can upload and extract a bill first. Select or
                        create a connection before saving.
                      </p>
                    </div>
                    <span className="rounded-lg border border-teal-900 bg-teal-950/50 px-3 py-1.5 text-xs font-semibold text-[#38D9C5]">
                      Sarvam AI OCR
                    </span>
                  </div>
                </div>

                <div className="p-6 sm:p-8">
                  <UploadDropzone
                    selectedFile={selectedFile}
                    extracting={extracting}
                    saving={saving}
                    validationError={uploadError}
                    onFileSelected={handleFileSelected}
                    onCancelExtraction={handleCancelExtraction}
                    onClearFile={handleClearFile}
                  />

                  {/* CONNECTION MATCH PANEL */}
                  {extraction?.connection_match && (
                    <ConnectionMatchPanel
                      match={extraction.connection_match}
                      selectedCustomerId={selectedCustomerId}
                      selectedConnectionId={selectedConnectionId}
                      onConfirmCandidate={handleConfirmMatchedCandidate}
                      onChooseOrCreateConnection={() => navigate("connections")}
                    />
                  )}

                  {/* EXTRACTION REVIEW */}
                  {extraction && reviewDraft && reviewValidation && (
                    <ExtractionReviewForm
                      extraction={extraction}
                      draft={reviewDraft}
                      validation={reviewValidation}
                      warningsAcknowledged={warningsAcknowledged}
                      hasSelectedConnection={
                        selectedCustomerId !== null &&
                        selectedConnectionId !== null
                      }
                      activeScopeLabel={
                        activeCustomer && activeConnection
                          ? `${activeCustomer.display_name} · ${activeConnection.connection_label}`
                          : null
                      }
                      saving={saving}
                      extracting={extracting}
                      onFieldChange={handleReviewFieldChange}
                      onResetToOcr={handleResetToOcr}
                      onToggleAcknowledge={setWarningsAcknowledged}
                      onGoToConnections={() => navigate("connections")}
                      onSave={() => handleSave()}
                    />
                  )}

                  {/* EXPLICIT REVISED / CORRECTED BILL PANEL (on 409 conflict) */}
                  {duplicateConflict && extraction && reviewDraft && (
                    <div
                      role="alert"
                      className="mt-6 rounded-2xl border border-amber-700/80 bg-amber-950/25 p-5"
                    >
                      <p className="text-xs font-bold uppercase tracking-[0.16em] text-amber-300">
                        POSSIBLE DUPLICATE OR OVERLAPPING BILL
                      </p>
                      <p className="mt-2 text-sm text-amber-100">
                        {duplicateConflict.message}
                      </p>

                      {duplicateConflict.conflictingBillIds.length > 0 && (
                        <div className="mt-4 grid gap-3 sm:grid-cols-2">
                          <div>
                            <label
                              htmlFor="supersede-select"
                              className="mb-1 block text-xs text-slate-300"
                            >
                              Mark original bill as superseded (preserved in
                              history)
                            </label>
                            <select
                              id="supersede-select"
                              value={supersedesBillId ?? ""}
                              onChange={(e) =>
                                setSupersedesBillId(
                                  e.target.value ? Number(e.target.value) : null
                                )
                              }
                              className="min-h-10 w-full rounded-lg border border-slate-700 bg-[#0b1424] px-3 text-sm text-slate-100"
                            >
                              <option value="">
                                Do not mark any bill superseded
                              </option>
                              {duplicateConflict.conflictingBillIds.map(
                                (bid) => (
                                  <option key={bid} value={bid}>
                                    Original bill #{bid}
                                  </option>
                                )
                              )}
                            </select>
                          </div>

                          <div>
                            <label
                              htmlFor="revision-reason"
                              className="mb-1 block text-xs text-slate-300"
                            >
                              Revision reason (optional)
                            </label>
                            <input
                              id="revision-reason"
                              type="text"
                              value={revisionReason}
                              onChange={(e) =>
                                setRevisionReason(e.target.value)
                              }
                              placeholder="e.g. Utility issued corrected bill"
                              className="min-h-10 w-full rounded-lg border border-slate-700 bg-[#0b1424] px-3 text-sm text-slate-100"
                            />
                          </div>
                        </div>
                      )}

                      <div className="mt-4 flex flex-wrap gap-3">
                        <button
                          type="button"
                          disabled={saving}
                          onClick={() =>
                            handleSave({
                              allowRevised: true,
                              supersedesBillId,
                              revisionReason,
                            })
                          }
                          className="min-h-10 rounded-xl bg-amber-400 px-4 text-xs font-bold text-slate-950 hover:bg-amber-300 disabled:opacity-50"
                        >
                          Confirm &amp; Save as Revised Bill
                        </button>
                        <button
                          type="button"
                          onClick={() => setDuplicateConflict(null)}
                          className="min-h-10 rounded-xl border border-slate-600 px-4 text-xs text-slate-300 hover:bg-slate-800"
                        >
                          Cancel
                        </button>
                      </div>
                    </div>
                  )}
                </div>
              </section>

              {/* POST-SAVE STATUS */}
              {comparisonMessage && (
                <section className="rounded-2xl border border-teal-900/70 bg-teal-950/20 p-6">
                  <div className="flex items-start gap-4">
                    <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-teal-400/10 text-xl text-[#38D9C5]">
                      ✓
                    </span>
                    <div className="min-w-0 flex-1">
                      <h3 className="font-semibold text-teal-200">
                        Bill saved
                      </h3>
                      <p className="mt-2 text-sm leading-6 text-slate-300">
                        {comparisonMessage}
                      </p>

                      {!comparison && comparisonCandidates.length > 0 && (
                        <div className="mt-4 space-y-2">
                          <p className="text-xs font-semibold text-amber-300">
                            Choose a previous bill from this same connection to
                            compare:
                          </p>
                          {comparisonCandidates.map((cand) => (
                            <div
                              key={cand.id}
                              className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-700 bg-[#0b1424] px-4 py-3 text-xs"
                            >
                              <div>
                                <p className="font-semibold text-slate-100">
                                  {cand.filename} (#{cand.id})
                                </p>
                                <p className="mt-0.5 text-slate-400">
                                  {cand.total_units === null
                                    ? "Units: N/A"
                                    : `${cand.total_units} units`}{" "}
                                  · {formatCurrency(cand.bill_amount)} ·{" "}
                                  {cand.billing_period_end ||
                                    cand.bill_date ||
                                    `Saved ${formatDate(cand.created_at)}`}
                                </p>
                              </div>
                              <button
                                type="button"
                                onClick={() =>
                                  handleSelectPreviousForComparison(cand.id)
                                }
                                className="min-h-9 rounded-lg border border-[#38D9C5]/60 px-3 text-xs font-semibold text-[#38D9C5] hover:bg-teal-950/50"
                              >
                                Compare with this bill
                              </button>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  </div>
                </section>
              )}

              {/* COMPARISON RESULT */}
              {comparison && (
                <section className="space-y-4">
                  <div className="flex flex-wrap items-end justify-between gap-2">
                    <h2 className="text-xl font-bold">Connection comparison</h2>
                    <p className="text-xs text-slate-400">
                      Previous:{" "}
                      <span className="text-slate-200">
                        {comparison.previous_billing_period || "Date unavailable"}
                      </span>{" "}
                      → Current:{" "}
                      <span className="text-slate-200">
                        {comparison.current_billing_period || "Date unavailable"}
                      </span>
                    </p>
                  </div>

                  <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
                    <div className="rounded-2xl border border-slate-800 bg-[#101b2d] p-5">
                      <p className="text-sm text-slate-400">
                        Bill amount change
                      </p>
                      <p className="mt-4 break-words text-2xl font-bold">
                        {formatCurrency(comparison.bill_amount_change)}
                      </p>
                      <p className="mt-2 text-xs text-slate-500">
                        {comparison.bill_amount_change_percent === null
                          ? "Percentage unavailable"
                          : `${comparison.bill_amount_change_percent}% change`}
                      </p>
                    </div>

                    <div className="rounded-2xl border border-slate-800 bg-[#101b2d] p-5">
                      <p className="text-sm text-slate-400">
                        Consumption change
                      </p>
                      <p className="mt-4 text-2xl font-bold">
                        {displayValue(comparison.total_units_change)}
                        {comparison.total_units_change !== null ? " units" : ""}
                      </p>
                      <p className="mt-2 text-xs text-slate-500">
                        {comparison.total_units_change_percent === null
                          ? "Percentage unavailable"
                          : `${comparison.total_units_change_percent}% change`}
                      </p>
                    </div>

                    <div className="rounded-2xl border border-slate-800 bg-[#101b2d] p-5">
                      <p className="text-sm text-slate-400">
                        Daily usage change
                      </p>
                      <p className="mt-4 text-2xl font-bold">
                        {comparison.daily_usage_change_percent === null
                          ? "Not available"
                          : `${comparison.daily_usage_change_percent}%`}
                      </p>
                      <p className="mt-2 text-xs text-slate-500">
                        Days diff:{" "}
                        {displayValue(comparison.billing_days_change)}
                      </p>
                      <p className="mt-1 text-xs text-slate-500">
                        {displayValue(comparison.previous_daily_usage)} →{" "}
                        {displayValue(comparison.current_daily_usage)} units/day
                      </p>
                    </div>

                    <div className="rounded-2xl border border-slate-800 bg-[#101b2d] p-5">
                      <p className="text-sm text-slate-400">
                        Meter reading delta
                      </p>
                      <p className="mt-4 text-2xl font-bold">
                        {displayValue(comparison.meter_delta_change)}
                        {comparison.meter_delta_change !== null ? " units" : ""}
                      </p>
                      <p className="mt-2 text-xs text-slate-500">
                        Prev: {displayValue(comparison.previous_meter_delta)} ·
                        Curr: {displayValue(comparison.current_meter_delta)}
                      </p>
                    </div>
                  </div>
                </section>
              )}

              {/* AI EXPLANATION */}
              {(explaining || explanation) && (
                <section className="overflow-hidden rounded-2xl border border-teal-900/70 bg-[#101b2d]">
                  <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 px-6 py-4">
                    <div>
                      <p className="text-xs font-bold uppercase tracking-[0.18em] text-[#38D9C5]">
                        SARVAM AI
                      </p>
                      <h2 className="mt-1 text-lg font-bold">
                        Your bill explained
                      </h2>
                    </div>
                    <span className="rounded-lg border border-teal-900 bg-teal-950/40 px-3 py-1.5 text-xs text-[#38D9C5]">
                      {language.toUpperCase()}
                    </span>
                  </div>
                  <div className="p-6">
                    {explaining && (
                      <div className="flex items-center gap-3 text-sm text-[#38D9C5]">
                        <span className="h-2 w-2 animate-pulse rounded-full bg-[#38D9C5]" />
                        Sarvam AI is preparing your explanation...
                      </div>
                    )}
                    {explanation && (
                      <>
                        <p className="mb-3 text-xs text-slate-500">
                          Model: {explanation.model}
                        </p>
                        <p className="whitespace-pre-line text-sm leading-8 text-slate-200">
                          {explanation.explanation}
                        </p>
                      </>
                    )}
                  </div>
                </section>
              )}
            </div>
          )}

          {/* ==================== INSIGHTS VIEW ==================== */}
          {activeSection === "insights" && (
            <div className="space-y-6">
              <section className="rounded-2xl border border-slate-800 bg-[#101b2d] p-6">
                <p className="text-xs font-bold uppercase tracking-[0.18em] text-[#38D9C5]">
                  CONNECTION INSIGHTS
                </p>
                <h2 className="mt-2 text-xl font-bold">
                  {activeCustomer && activeConnection
                    ? `${activeCustomer.display_name} · ${activeConnection.connection_label}`
                    : "Select a service connection"}
                </h2>
                <p className="mt-1 text-sm text-slate-400">
                  Insights and bill comparisons are calculated strictly from
                  bills saved under the selected service connection.
                </p>
              </section>

              <MonthlyAnalyticsPanel
                customerId={selectedCustomerId}
                connectionId={selectedConnectionId}
                refreshKey={history.length + analyticsRefreshKey}
              />

              {comparison ? (
                <section className="rounded-2xl border border-slate-800 bg-[#101b2d] p-6">
                  <h3 className="text-lg font-bold">Latest comparison</h3>
                  <div className="mt-4 grid gap-4 md:grid-cols-3">
                    <div className="rounded-xl border border-slate-800 bg-[#0b1424] p-4">
                      <p className="text-xs text-slate-400">Amount change</p>
                      <p className="mt-2 text-xl font-bold">
                        {formatCurrency(comparison.bill_amount_change)}
                      </p>
                    </div>
                    <div className="rounded-xl border border-slate-800 bg-[#0b1424] p-4">
                      <p className="text-xs text-slate-400">Units change</p>
                      <p className="mt-2 text-xl font-bold">
                        {displayValue(comparison.total_units_change)}
                        {comparison.total_units_change !== null ? " units" : ""}
                      </p>
                    </div>
                    <div className="rounded-xl border border-slate-800 bg-[#0b1424] p-4">
                      <p className="text-xs text-slate-400">Daily change</p>
                      <p className="mt-2 text-xl font-bold">
                        {comparison.daily_usage_change_percent === null
                          ? "Not available"
                          : `${comparison.daily_usage_change_percent}%`}
                      </p>
                    </div>
                  </div>
                </section>
              ) : (
                <section className="rounded-2xl border border-slate-800 bg-[#101b2d] p-8 text-center">
                  <p className="text-sm font-semibold text-slate-200">
                    {totalBills < 2
                      ? "Upload at least 2 bills on this connection to view comparisons."
                      : "Comparison is shown automatically after saving a new bill."}
                  </p>
                  <button
                    type="button"
                    onClick={() => navigate("analyze")}
                    className="mt-4 min-h-10 rounded-xl bg-[#38D9C5] px-5 text-xs font-bold text-slate-950 hover:bg-teal-300"
                  >
                    Analyze a bill
                  </button>
                </section>
              )}

              {/* Saved bill history for active connection */}
              <section className="rounded-2xl border border-slate-800 bg-[#101b2d]">
                <div className="flex items-center justify-between border-b border-slate-800 px-6 py-4">
                  <h3 className="text-base font-bold">
                    Saved bills ({totalBills})
                  </h3>
                  <button
                    type="button"
                    onClick={() => {
                      refreshHistory().catch((err) =>
                        setError(
                          err instanceof Error
                            ? err.message
                            : "Could not refresh history."
                        )
                      );
                    }}
                    className="min-h-9 rounded-lg border border-slate-700 px-3 text-xs text-slate-300 hover:border-teal-600 hover:text-[#38D9C5]"
                  >
                    ↻ Refresh
                  </button>
                </div>

                <div className="p-6">
                  {history.length === 0 ? (
                    <p className="py-6 text-center text-sm text-slate-400">
                      No bills saved for the active connection yet.
                    </p>
                  ) : (
                    <div className="divide-y divide-slate-800/80">
                      {history.map((bill) => (
                        <div
                          key={bill.id}
                          className="flex flex-wrap items-center justify-between gap-3 py-4"
                        >
                          <div className="flex min-w-0 items-center gap-3">
                            <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-teal-400/10 text-xs font-bold text-[#38D9C5]">
                              {fileTypeBadge(bill.filename)}
                            </div>
                            <div className="min-w-0">
                              <p className="truncate text-sm font-semibold text-slate-200">
                                {bill.filename}
                                {bill.is_superseded === 1 && (
                                  <span className="ml-2 rounded bg-amber-500/20 px-1.5 py-0.5 text-[10px] font-bold uppercase text-amber-300">
                                    Superseded
                                  </span>
                                )}
                                {bill.supersedes_bill_id ? (
                                  <span className="ml-2 rounded bg-teal-500/20 px-1.5 py-0.5 text-[10px] font-bold uppercase text-[#38D9C5]">
                                    Revised (#{bill.supersedes_bill_id})
                                  </span>
                                ) : null}
                              </p>
                              <p className="mt-0.5 text-xs text-slate-500">
                                {bill.provider || "Not available"} ·{" "}
                                {formatDate(bill.created_at)}
                              </p>
                            </div>
                          </div>
                          <div className="flex items-center gap-3">
                            <div className="text-right">
                              <p className="text-sm font-semibold text-white">
                                {formatCurrency(bill.bill_amount)}
                              </p>
                              <p className="text-xs text-slate-400">
                                {bill.total_units === null
                                  ? "Not available"
                                  : `${bill.total_units} units`}
                              </p>
                            </div>
                            {bill.is_superseded === 1 ? (
                              <span className="rounded-lg border border-slate-700 px-2.5 py-1 text-[11px] text-slate-500">
                                Read-only
                              </span>
                            ) : (
                              <button
                                type="button"
                                onClick={() => setEditingBill(bill)}
                                className="min-h-9 rounded-lg border border-slate-700 px-3 text-xs font-semibold text-slate-200 transition hover:border-[#38D9C5] hover:text-[#38D9C5]"
                              >
                                Edit Details
                              </button>
                            )}
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </section>
            </div>
          )}

          {/* ==================== MY CONNECTIONS VIEW ==================== */}
          {activeSection === "connections" && (
            <div className="space-y-6">
              <CustomerConnectionPanel
                customers={customers}
                connections={connections}
                selectedCustomerId={selectedCustomerId}
                selectedConnectionId={selectedConnectionId}
                loadingCustomers={loadingCustomers}
                loadingConnections={loadingConnections}
                onSelectCustomer={handleSelectCustomer}
                onSelectConnection={handleSelectConnection}
                onCreateCustomer={handleCreateCustomer}
                onCreateConnection={handleCreateConnection}
              />

              {/* Collapsible Legacy Unassigned Bills Archive */}
              {legacyBills.length > 0 && (
                <section className="rounded-2xl border border-amber-900/60 bg-[#101b2d]">
                  <button
                    type="button"
                    onClick={() => setShowLegacy((prev) => !prev)}
                    aria-expanded={showLegacy}
                    className="flex w-full items-center justify-between gap-4 px-6 py-5 text-left"
                  >
                    <div>
                      <p className="text-xs font-bold uppercase tracking-[0.18em] text-amber-400">
                        LEGACY ARCHIVE · UNASSIGNED
                      </p>
                      <h2 className="mt-1.5 text-base font-bold">
                        Unassigned legacy bills ({legacyBills.length})
                      </h2>
                      <p className="mt-1 text-xs text-slate-400">
                        Excluded from all customer histories and comparisons.
                      </p>
                    </div>
                    <span className="text-sm text-amber-300">
                      {showLegacy ? "Hide ▲" : "Show ▾"}
                    </span>
                  </button>

                  {showLegacy && (
                    <div className="divide-y divide-slate-800/80 border-t border-slate-800 px-6 py-2">
                      {legacyBills.map((bill) => (
                        <div
                          key={bill.id}
                          className="flex flex-wrap items-center justify-between gap-3 py-4 text-sm"
                        >
                          <div>
                            <p className="font-semibold text-slate-200">
                              {bill.filename}{" "}
                              <span className="text-xs font-normal text-slate-500">
                                (#{bill.id})
                              </span>
                            </p>
                            <p className="mt-0.5 text-xs text-slate-400">
                              Provider: {bill.provider || "Not available"} ·
                              Status:{" "}
                              {bill.verification_status || "legacy_unassigned"}
                            </p>
                          </div>
                          <div className="text-right text-xs text-slate-300">
                            <p>
                              {bill.total_units === null
                                ? "Units: Not available"
                                : `${bill.total_units} units`}
                            </p>
                            <p className="mt-0.5 font-semibold text-white">
                              {formatCurrency(bill.bill_amount)}
                            </p>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </section>
              )}
            </div>
          )}

          {/* FOOTER */}
          <footer className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-800 pt-6 text-xs text-slate-500">
            <p>BillTruth · Understand every electricity bill.</p>
            <p>Document extraction and explanations powered by Sarvam AI.</p>
          </footer>
        </main>
      </div>

      {editingBill && (
        <EditSavedBillModal
          bill={editingBill}
          onClose={() => setEditingBill(null)}
          onStaleRefresh={async () => {
            await refreshHistory();
            setAnalyticsRefreshKey((k) => k + 1);
          }}
          onSaved={async () => {
            setEditingBill(null);
            setComparison(null);
            setExplanation(null);
            setComparisonMessage("");
            await refreshHistory();
            setAnalyticsRefreshKey((k) => k + 1);
            setSuccess("Bill details updated.");
          }}
        />
      )}
    </div>
  );
}

export default App;
