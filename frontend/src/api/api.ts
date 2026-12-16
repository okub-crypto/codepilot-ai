import axios from "axios";

/**
 * Base URL comes from the environment so the same bundle can target a
 * different backend per environment. Falls back to the local dev server.
 */
export const API_BASE_URL =
  (import.meta.env.VITE_API_BASE_URL as string | undefined)?.replace(/\/$/, "") ??
  "http://127.0.0.1:8000";

const api = axios.create({
  baseURL: API_BASE_URL,
  timeout: 60_000,
  headers: { "Content-Type": "application/json" },
});

export default api;
