import axios, { type AxiosError, type InternalAxiosRequestConfig } from "axios";

import { API_BASE_URL } from "./api";
import { tokenStore } from "../lib/tokenStore";
import type { TokenPair } from "../types/api";

/** Broadcast when the session cannot be recovered, so the UI can redirect. */
export const AUTH_EXPIRED_EVENT = "codepilot:auth-expired";

const client = axios.create({
  baseURL: API_BASE_URL,
  timeout: 60_000,
  headers: { "Content-Type": "application/json" },
});

client.interceptors.request.use((config: InternalAxiosRequestConfig) => {
  const token = tokenStore.getAccess();
  if (token) {
    config.headers.set("Authorization", `Bearer ${token}`);
  }
  return config;
});

type RetriableConfig = InternalAxiosRequestConfig & { _retried?: boolean };

// A single in-flight refresh shared by every concurrent 401.
let refreshPromise: Promise<string | null> | null = null;

export async function refreshAccessToken(): Promise<string | null> {
  const refreshToken = tokenStore.getRefresh();
  if (!refreshToken) return null;

  try {
    // Use a bare axios call so this request never re-enters the interceptor.
    const response = await axios.post<TokenPair>(
      `${API_BASE_URL}/api/v1/auth/refresh`,
      { refresh_token: refreshToken },
      { headers: { "Content-Type": "application/json" }, timeout: 20_000 },
    );
    tokenStore.setSession(response.data.access_token, response.data.refresh_token);
    return response.data.access_token;
  } catch {
    tokenStore.clear();
    return null;
  }
}

function isAuthEndpoint(url?: string): boolean {
  if (!url) return false;
  return /\/auth\/(login|register|refresh|logout|forgot-password|reset-password)/.test(url);
}

client.interceptors.response.use(
  (response) => response,
  async (error: AxiosError) => {
    const config = error.config as RetriableConfig | undefined;
    const status = error.response?.status;

    const shouldTryRefresh =
      status === 401 &&
      config !== undefined &&
      !config._retried &&
      !isAuthEndpoint(config.url) &&
      Boolean(tokenStore.getRefresh());

    if (!shouldTryRefresh) {
      return Promise.reject(error);
    }

    config._retried = true;
    refreshPromise ??= refreshAccessToken().finally(() => {
      refreshPromise = null;
    });
    const newToken = await refreshPromise;

    if (!newToken) {
      window.dispatchEvent(new CustomEvent(AUTH_EXPIRED_EVENT));
      return Promise.reject(error);
    }

    config.headers.set("Authorization", `Bearer ${newToken}`);
    return client.request(config);
  },
);

export default client;
