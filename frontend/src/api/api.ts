/**
 * Backend base URL. Kept in its own module so the axios client and any
 * non-axios callers share one source of truth.
 */
export const API_BASE_URL =
  (import.meta.env.VITE_API_BASE_URL as string | undefined)?.replace(/\/$/, "") ??
  "http://127.0.0.1:8000";

export default API_BASE_URL;
