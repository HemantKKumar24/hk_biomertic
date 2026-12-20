"use client";

import {
  createContext,
  ReactNode,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
} from "react";
import { apiFetch, AuthLifecycleEvent, subscribeAuthEvents } from "@/lib/api";

export type TokenLifecycleState =
  | "checking"
  | "unauthenticated"
  | "token_created"
  | "token_exchanged"
  | "token_expired"
  | "logged_out";

export interface AuthUser {
  id: number;
  email: string;
  full_name: string;
  role: "USER" | "ADMIN" | "SUPER_ADMIN";
  status: string;
  gym_id: number | null;
  gym_name: string | null;
  session_id: string;
  session_expires_at: string;
  login_count?: number;
  reauth_expires_at?: string | null;
  mfa_reauth_minutes?: number | null;
}

interface AuthContextValue {
  user: AuthUser | null;
  loading: boolean;
  tokenState: TokenLifecycleState;
  lastEventAt: string | null;
  refreshSession: (opts?: { silent?: boolean }) => Promise<AuthUser | null>;
  exchangeToken: () => Promise<boolean>;
  logout: (all?: boolean) => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);
const CHANNEL_NAME = "tmf-auth-lifecycle";

export function routeForRole(role?: string | null): string {
  if (role === "SUPER_ADMIN") return "/super-admin";
  if (role === "ADMIN") return "/admin";
  return "/user";
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [loading, setLoading] = useState(true);
  const [tokenState, setTokenState] = useState<TokenLifecycleState>("checking");
  const [lastEventAt, setLastEventAt] = useState<string | null>(null);
  const userRef = useRef<AuthUser | null>(null);
  const channelRef = useRef<BroadcastChannel | null>(null);

  useEffect(() => {
    userRef.current = user;
  }, [user]);

  const broadcast = useCallback((ev: AuthLifecycleEvent) => {
    try {
      channelRef.current?.postMessage(ev);
    } catch {
      // BroadcastChannel optional
    }
  }, []);

  const refreshSession = useCallback(async (opts?: { silent?: boolean }): Promise<AuthUser | null> => {
    const hadUser = userRef.current !== null;
    const silent = opts?.silent ?? !hadUser;
    try {
      const me = await apiFetch<AuthUser>("/api/auth/me", {
        cache: "no-store",
        silentAuthCheck: silent,
      });
      setUser(me);
      setTokenState((prev) => (prev === "token_exchanged" ? "token_exchanged" : "token_created"));
      setLastEventAt((prev) => prev || new Date().toISOString());
      return me;
    } catch {
      setUser(null);
      setTokenState((prev) => {
        if (prev === "logged_out" || prev === "token_expired") return prev;
        return hadUser ? "token_expired" : "unauthenticated";
      });
      return null;
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (typeof BroadcastChannel !== "undefined") {
      channelRef.current = new BroadcastChannel(CHANNEL_NAME);
      channelRef.current.onmessage = (msg: MessageEvent<AuthLifecycleEvent>) => {
        const ev = msg.data;
        if (!ev?.type) return;
        setLastEventAt(ev.at);
        if (ev.type === "logged_out" || ev.type === "token_expired") {
          setUser(null);
          setTokenState(ev.type);
        } else if (ev.type === "token_created" || ev.type === "token_exchanged") {
          setTokenState(ev.type);
          void refreshSession({ silent: true });
        }
      };
    }

    const unsub = subscribeAuthEvents((ev) => {
      setLastEventAt(ev.at);
      setTokenState(ev.type);
      broadcast(ev);
      if (ev.type === "logged_out" || ev.type === "token_expired") {
        setUser(null);
      } else if (ev.type === "token_created" || ev.type === "token_exchanged") {
        if (ev.path !== "/api/auth/me") {
          void refreshSession({ silent: true });
        }
      }
    });

    void refreshSession({ silent: true });

    const onVisibility = () => {
      if (document.visibilityState === "visible" && userRef.current !== null) {
        void refreshSession({ silent: false });
      }
    };
    document.addEventListener("visibilitychange", onVisibility);

    return () => {
      unsub();
      document.removeEventListener("visibilitychange", onVisibility);
      channelRef.current?.close();
      channelRef.current = null;
    };
  }, [broadcast, refreshSession]);

  const exchangeToken = useCallback(async (): Promise<boolean> => {
    try {
      await apiFetch("/api/auth/refresh", { method: "POST" });
      await refreshSession({ silent: false });
      return true;
    } catch {
      setUser(null);
      setTokenState("token_expired");
      return false;
    }
  }, [refreshSession]);

  const logout = useCallback(
    async (all = false): Promise<void> => {
      try {
        await apiFetch(all ? "/api/auth/logout-all" : "/api/auth/logout", { method: "POST" });
      } catch {
        // Always clear local auth state on explicit sign-out
      } finally {
        setUser(null);
        setTokenState("logged_out");
        const at = new Date().toISOString();
        setLastEventAt(at);
        broadcast({ type: "logged_out", at });
      }
    },
    [broadcast]
  );

  return (
    <AuthContext.Provider
      value={{
        user,
        loading,
        tokenState,
        lastEventAt,
        refreshSession,
        exchangeToken,
        logout,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside <AuthProvider>");
  }
  return ctx;
}
