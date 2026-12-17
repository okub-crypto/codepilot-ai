import axios from "axios";

import type { ApiErrorBody } from "../types/api";

export interface NormalizedError {
  code: string;
  message: string;
  status?: number;
  details?: unknown;
}

const NETWORK_MESSAGE =
  "Cannot reach the server. Check your connection and try again.";

/**
 * Turns anything thrown by axios into a stable shape the UI can render,
 * using the API's error envelope when present.
 */
export function normalizeError(error: unknown): NormalizedError {
  if (axios.isAxiosError(error)) {
    const status = error.response?.status;
    const body = error.response?.data as ApiErrorBody | undefined;

    if (body?.error?.message) {
      return {
        code: body.error.code,
        message: body.error.message,
        status,
        details: body.error.details,
      };
    }
    if (error.code === "ECONNABORTED") {
      return { code: "timeout", message: "The request timed out. Please try again.", status };
    }
    if (!error.response) {
      return { code: "network_error", message: NETWORK_MESSAGE, status };
    }
    return {
      code: "http_error",
      message: `Request failed (${status ?? "unknown"}).`,
      status,
    };
  }

  if (error instanceof Error) {
    return { code: "unknown_error", message: error.message };
  }
  return { code: "unknown_error", message: "Something went wrong." };
}

/** First field-level validation message, if the server returned any. */
export function firstFieldError(error: NormalizedError): string | null {
  if (!Array.isArray(error.details)) return null;
  const first = error.details[0] as { msg?: string } | undefined;
  return first?.msg ?? null;
}
