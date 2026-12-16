/**
 * Token storage.
 *
 * The access token is short-lived and kept in memory (mirrored to
 * sessionStorage so a page reload in the same tab keeps the session).
 * The refresh token is long-lived, so it lives in localStorage.
 *
 * Tradeoff: localStorage is readable by any script running on the origin. We
 * mitigate by never rendering raw HTML from model output, keeping the access
 * TTL short, rotating refresh tokens on every use, and detecting reuse. A
 * cookie-based flow with CSRF protection is the next step if XSS risk grows.
 */

const ACCESS_KEY = "codepilot.access_token";
const REFRESH_KEY = "codepilot.refresh_token";

let accessToken: string | null = read(sessionStorage, ACCESS_KEY);

function read(storage: Storage, key: string): string | null {
  try {
    return storage.getItem(key);
  } catch {
    return null;
  }
}

function write(storage: Storage, key: string, value: string | null): void {
  try {
    if (value === null) storage.removeItem(key);
    else storage.setItem(key, value);
  } catch {
    // Storage can be unavailable (private mode, quota). Degrade to memory only.
  }
}

export const tokenStore = {
  getAccess(): string | null {
    return accessToken;
  },
  setAccess(token: string | null): void {
    accessToken = token;
    write(sessionStorage, ACCESS_KEY, token);
  },
  getRefresh(): string | null {
    return read(localStorage, REFRESH_KEY);
  },
  setRefresh(token: string | null): void {
    write(localStorage, REFRESH_KEY, token);
  },
  setSession(access: string, refresh: string): void {
    this.setAccess(access);
    this.setRefresh(refresh);
  },
  clear(): void {
    this.setAccess(null);
    this.setRefresh(null);
  },
  hasSession(): boolean {
    return Boolean(accessToken || read(localStorage, REFRESH_KEY));
  },
};
