import { useId, useRef, useState } from "react";
import type { ChangeEvent, DragEvent } from "react";
import { BILL_FILE_ACCEPT, formatFileSize } from "../utils/fileValidation";

type Props = {
  selectedFile: File | null;
  extracting: boolean;
  saving: boolean;
  validationError?: string;
  compact?: boolean;
  onFileSelected: (file: File) => void;
  onCancelExtraction: () => void;
  onClearFile: () => void;
};

export function UploadDropzone({
  selectedFile,
  extracting,
  saving,
  validationError,
  compact = false,
  onFileSelected,
  onCancelExtraction,
  onClearFile,
}: Props) {
  const inputId = useId();
  const inputRef = useRef<HTMLInputElement>(null);
  const dragDepthRef = useRef(0);
  const [isDragging, setIsDragging] = useState(false);

  const busy = extracting || saving;

  function triggerPicker() {
    if (saving) return;
    inputRef.current?.click();
  }

  function handleInputChange(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    // Reset value so re-selecting the exact same file after cancel still fires onChange
    event.target.value = "";
    if (!file) return;
    onFileSelected(file);
  }

  function handleDragEnter(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    event.stopPropagation();
    dragDepthRef.current += 1;
    if (!saving) setIsDragging(true);
  }

  function handleDragOver(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    event.stopPropagation();
    event.dataTransfer.dropEffect = saving ? "none" : "copy";
  }

  function handleDragLeave(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    event.stopPropagation();
    dragDepthRef.current = Math.max(0, dragDepthRef.current - 1);
    if (dragDepthRef.current === 0) {
      setIsDragging(false);
    }
  }

  function handleDrop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    event.stopPropagation();
    dragDepthRef.current = 0;
    setIsDragging(false);
    if (saving) return;

    const file = event.dataTransfer.files?.[0];
    if (!file) return;
    onFileSelected(file);
  }

  return (
    <div
      onDragEnter={handleDragEnter}
      onDragOver={handleDragOver}
      onDragLeave={handleDragLeave}
      onDrop={handleDrop}
      aria-busy={extracting}
      className={`rounded-2xl border-2 border-dashed transition ${
        isDragging
          ? "border-[#38D9C5] bg-teal-950/30"
          : validationError
            ? "border-red-700/80 bg-[#0b1424]"
            : "border-slate-700 bg-[#0b1424] hover:border-teal-600/80"
      } ${compact ? "p-6 sm:p-7" : "px-5 py-9 sm:px-8"}`}
    >
      <input
        ref={inputRef}
        id={inputId}
        type="file"
        accept={BILL_FILE_ACCEPT}
        onChange={handleInputChange}
        disabled={saving}
        className="sr-only"
      />

      <div className="text-center">
        <div
          className={`mx-auto flex items-center justify-center rounded-2xl border border-teal-900 bg-teal-950/60 text-2xl text-[#38D9C5] ${
            compact ? "h-12 w-12" : "h-14 w-14"
          }`}
        >
          {extracting ? "⟳" : "↑"}
        </div>

        <h3
          className={`mt-4 font-bold tracking-tight ${
            compact ? "text-lg sm:text-xl" : "text-lg"
          }`}
        >
          {extracting
            ? "Extracting bill details..."
            : isDragging
              ? "Drop your electricity bill here"
              : compact
                ? "Upload an electricity bill"
                : "Drop your electricity bill here"}
        </h3>

        <p className="mx-auto mt-2 max-w-md text-sm leading-6 text-slate-400">
          {extracting
            ? "Sarvam AI is reading your bill. You can cancel or replace it at any time before saving."
            : "Choose a file or drag and drop it here. Extraction starts automatically — nothing is saved until you confirm."}
        </p>

        {/* Active extraction progress bar */}
        {extracting && (
          <div className="mx-auto mt-5 max-w-sm">
            <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-800">
              <div className="h-full w-2/3 animate-pulse rounded-full bg-[#38D9C5]" />
            </div>
            <p className="mt-2 text-xs text-[#38D9C5]">
              Analyzing document with Sarvam AI...
            </p>
          </div>
        )}

        {/* Action buttons */}
        <div className="mt-6 flex flex-wrap items-center justify-center gap-3">
          {!extracting ? (
            <button
              type="button"
              onClick={triggerPicker}
              disabled={busy}
              className="min-h-11 rounded-xl bg-[#38D9C5] px-6 py-2.5 text-sm font-bold text-slate-950 shadow-lg shadow-teal-950/30 transition hover:bg-teal-300 disabled:cursor-not-allowed disabled:opacity-40"
            >
              {selectedFile ? "Replace bill" : "Upload Bill"}
            </button>
          ) : (
            <>
              <button
                type="button"
                onClick={onCancelExtraction}
                className="min-h-11 rounded-xl border border-red-800/80 bg-red-950/40 px-5 py-2.5 text-sm font-semibold text-red-200 transition hover:bg-red-950/70"
              >
                Cancel extraction
              </button>
              <button
                type="button"
                onClick={triggerPicker}
                className="min-h-11 rounded-xl border border-slate-600 bg-slate-800 px-5 py-2.5 text-sm font-semibold text-slate-100 transition hover:border-[#38D9C5]"
              >
                Replace file
              </button>
            </>
          )}
        </div>

        {/* Selected file badge */}
        {selectedFile && (
          <div className="mx-auto mt-5 flex max-w-lg flex-wrap items-center justify-between gap-3 rounded-xl border border-teal-900/70 bg-teal-950/30 px-4 py-3 text-left">
            <div className="min-w-0">
              <p className="truncate text-sm font-semibold text-teal-200">
                {selectedFile.name}
              </p>
              <p className="mt-0.5 text-xs text-slate-400">
                {formatFileSize(selectedFile.size)}
                {extracting ? " · Extracting..." : ""}
              </p>
            </div>
            {!extracting && !saving && (
              <button
                type="button"
                onClick={onClearFile}
                className="min-h-9 rounded-lg px-3 text-xs font-medium text-slate-400 hover:bg-slate-800 hover:text-white"
              >
                Remove
              </button>
            )}
          </div>
        )}

        {/* Inline client-side validation error */}
        {validationError && (
          <div
            role="alert"
            className="mx-auto mt-4 max-w-lg rounded-xl border border-red-900/80 bg-red-950/40 px-4 py-3 text-xs text-red-300"
          >
            {validationError}
          </div>
        )}

        <p className="mt-4 text-xs text-slate-500">
          PDF, JPG, JPEG, PNG or TIFF · Maximum 20 MB · Auto-extracts on upload
        </p>
      </div>
    </div>
  );
}
