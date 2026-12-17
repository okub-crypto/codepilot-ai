import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";

import { authApi } from "../api/auth";
import { AUTH_EXPIRED_EVENT } from "../api/client";
import { normalizeError } from "../api/errors";
import { tokenStore } from "../lib/tokenStore";
import type { User } from "../types/api";

export type AuthStatus = "loading" | "authenticated" | "anonymous";

interface AuthContextValue {
  user: User | null;
  status: AuthStatus;
  login: (email: string, password: string) => Promise<void>;
  register: (email: string, password: string, fullName: string) => Promise<User>;
  logout: () => Promise<void>;
  refreshUser: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [status, setStatus] = useState<AuthStatus>("loading");
  const mounted = useRef(true);

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);

  const clearSession = useCallback(() => {
    tokenStore.clear();
    if (mounted.current) {
      setUser(null);
      setStatus("anonymous");
    }
  }, []);

  // Restore the session on first load.
  useEffect(() => {
    let cancelled = false;

    async function bootstrap() {
      if (!tokenStore.hasSession()) {
        if (!cancelled) setStatus("anonymous");
        return;
      }
      try {
        const me = await authApi.me();
        if (!cancelled) {
          setUser(me);
          setStatus("authenticated");
        }
      } catch (error) {
        const normalized = normalizeError(error);
        // 401 means the session is gone; anything else is a transient outage
        // and should not silently sign the user out.
        if (normalized.status === 401) {
          tokenStore.clear();
          if (!cancelled) setStatus("anonymous");
        } else if (!cancelled) {
          setStatus("anonymous");
        }
      }
    }

    void bootstrap();
    return () => {
      cancelled = true;
    };
  }, []);

  // The API client fires this when a refresh attempt fails.
  useEffect(() => {
    const handler = () => clearSession();
    window.addEventListener(AUTH_EXPIRED_EVENT, handler);
    return () => window.removeEventListener(AUTH_EXPIRED_EVENT, handler);
  }, [clearSession]);

  const login = useCallback(async (email: string, password: string) => {
    const pair = await authApi.login({ email, password });
    tokenStore.setSession(pair.access_token, pair.refresh_token);
    setUser(pair.user);
    setStatus("authenticated");
  }, []);

  const register = useCallback(
    async (email: string, password: string, fullName: string) => {
      return authApi.register({ email, password, full_name: fullName });
    },
    [],
  );

  const logout = useCallback(async () => {
    const refresh = tokenStore.getRefresh();
    if (refresh) {
      try {
        await authApi.logout(refresh);
      } catch {
        // A failed server-side revoke must not trap the user in a session.
      }
    }
    clearSession();
  }, [clearSession]);

  const refreshUser = useCallback(async () => {
    try {
      const me = await authApi.me();
      setUser(me);
      setStatus("authenticated");
    } catch (error) {
      if (normalizeError(error).status === 401) clearSession();
    }
  }, [clearSession]);

  const value = useMemo<AuthContextValue>(
    () => ({ user, status, login, register, logout, refreshUser }),
    [user, status, login, register, logout, refreshUser],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

// eslint-disable-next-line react-refresh/only-export-components
export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error("useAuth must be used inside an AuthProvider.");
  }
  return context;
}
