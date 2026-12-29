import type { Customer, ServiceConnection } from "../services/api";

export type SupportedLanguage = "te" | "hi" | "en";

const STORAGE_KEYS = {
  customerId: "billtruth.lastCustomerId",
  connectionId: "billtruth.lastConnectionId",
  language: "billtruth.language",
} as const;

const VALID_LANGUAGES = new Set<string>(["te", "hi", "en"]);

function parsePositiveInt(raw: string | null): number | null {
  if (!raw) return null;
  const parsed = Number(raw);
  if (!Number.isInteger(parsed) || parsed <= 0) return null;
  return parsed;
}

export function loadSavedLanguage(): SupportedLanguage {
  try {
    const raw = window.localStorage.getItem(STORAGE_KEYS.language);
    if (raw && VALID_LANGUAGES.has(raw)) {
      return raw as SupportedLanguage;
    }
  } catch {
    // Ignore storage access errors (private browsing / restricted context)
  }
  return "te";
}

export function saveLanguage(language: SupportedLanguage): void {
  try {
    window.localStorage.setItem(STORAGE_KEYS.language, language);
  } catch {
    // Ignore storage access errors
  }
}

export function loadSavedSelection(): {
  customerId: number | null;
  connectionId: number | null;
} {
  try {
    const customerId = parsePositiveInt(
      window.localStorage.getItem(STORAGE_KEYS.customerId)
    );
    const connectionId = parsePositiveInt(
      window.localStorage.getItem(STORAGE_KEYS.connectionId)
    );
    return { customerId, connectionId };
  } catch {
    return { customerId: null, connectionId: null };
  }
}

export function saveSelection(
  customerId: number | null,
  connectionId: number | null
): void {
  try {
    if (customerId !== null) {
      window.localStorage.setItem(STORAGE_KEYS.customerId, String(customerId));
    } else {
      window.localStorage.removeItem(STORAGE_KEYS.customerId);
    }

    if (connectionId !== null) {
      window.localStorage.setItem(
        STORAGE_KEYS.connectionId,
        String(connectionId)
      );
    } else {
      window.localStorage.removeItem(STORAGE_KEYS.connectionId);
    }
  } catch {
    // Ignore storage access errors
  }
}

/**
 * Validates a remembered customer ID against live backend records.
 * Returns null if the customer was deleted or no longer exists.
 */
export function validateSavedCustomerId(
  savedCustomerId: number | null,
  customers: Customer[]
): number | null {
  if (savedCustomerId === null) return null;
  return customers.some((c) => c.id === savedCustomerId)
    ? savedCustomerId
    : null;
}

/**
 * Validates a remembered service connection ID against live backend records
 * belonging to the validated customer. Never accepts a connection owned by
 * a different customer or a deleted connection.
 */
export function validateSavedConnectionId(
  savedConnectionId: number | null,
  customerId: number | null,
  connections: ServiceConnection[]
): number | null {
  if (savedConnectionId === null || customerId === null) return null;
  return connections.some(
    (conn) =>
      conn.id === savedConnectionId && conn.customer_id === customerId
  )
    ? savedConnectionId
    : null;
}
