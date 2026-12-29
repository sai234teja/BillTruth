export const MAX_FILE_SIZE_BYTES = 20 * 1024 * 1024; // 20 MB

export const ALLOWED_EXTENSIONS = [
  ".pdf",
  ".jpg",
  ".jpeg",
  ".png",
  ".tif",
  ".tiff",
] as const;

export const ALLOWED_MIME_TYPES = new Set([
  "application/pdf",
  "image/jpeg",
  "image/png",
  "image/tiff",
]);

export const BILL_FILE_ACCEPT =
  ".pdf,.jpg,.jpeg,.png,.tif,.tiff,application/pdf,image/jpeg,image/png,image/tiff";

export type FileValidationResult =
  | { valid: true }
  | { valid: false; error: string };

export function getFileExtension(filename: string): string {
  const dotIndex = filename.lastIndexOf(".");
  if (dotIndex < 0) return "";
  return filename.slice(dotIndex).toLowerCase();
}

export function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export function validateBillFile(file: {
  name: string;
  size: number;
  type?: string;
}): FileValidationResult {
  const ext = getFileExtension(file.name);
  const hasAllowedExt = (ALLOWED_EXTENSIONS as readonly string[]).includes(ext);

  if (!hasAllowedExt) {
    return {
      valid: false,
      error:
        "Unsupported file format. Please upload a PDF, JPG, JPEG, PNG, or TIFF electricity bill.",
    };
  }

  // If browser reports a specific non-empty MIME type, ensure it isn't obviously incompatible
  if (
    file.type &&
    file.type !== "application/octet-stream" &&
    !ALLOWED_MIME_TYPES.has(file.type)
  ) {
    return {
      valid: false,
      error: `Unsupported file type (${file.type}). Please upload a PDF, JPG, JPEG, PNG, or TIFF file.`,
    };
  }

  if (file.size === 0) {
    return {
      valid: false,
      error: "The selected file is empty. Please choose a valid electricity bill.",
    };
  }

  if (file.size > MAX_FILE_SIZE_BYTES) {
    return {
      valid: false,
      error: `File is ${formatFileSize(file.size)}, which exceeds the 20 MB limit. Please upload a smaller file.`,
    };
  }

  return { valid: true };
}
