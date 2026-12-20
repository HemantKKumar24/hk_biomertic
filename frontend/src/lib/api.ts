import { CLUB } from "@/lib/club";

export const GYM_NAME = CLUB.name;
export const OWNER_MIN_LENGTH = 12;

export interface ApiErrorPayload {
  message?: string;
  detail?: string;
  field?: string | null;
  errors?: Record<string, string>;
}

export class ApiError extends Error {
  status: number;
  field: string | null;
  errors: Record<string, string>;

  constructor(status: number, message: string, field: string | null = null, errors: Record<string, string> = {}) {
    super(message);
    this.status = status;
    this.field = field;
    this.errors = errors;
  }
}

export function getCookieValue(name: string): string {
  if (typeof document === "undefined") return "";
  const prefix = `${name}=`;
  const found = document.cookie.split("; ").find((row) => row.startsWith(prefix));
  return found ? decodeURIComponent(found.slice(prefix.length)) : "";
}

export async function ensureCsrfToken(): Promise<string> {
  let token = getCookieValue("tmf_csrf");
  if (token) return token;
  try {
    const res = await fetch("/api/auth/csrf", { credentials: "include", cache: "no-store" });
    if (res.ok) {
      const json = (await res.json()) as { csrf_token?: string };
      token = json.csrf_token || getCookieValue("tmf_csrf");
    }
  } catch {
    // Fallback to empty; server will handle missing CSRF
  }
  return token;
}

export type AuthLifecycleEventType =
  | "token_created"
  | "token_exchanged"
  | "token_expired"
  | "logged_out";

export interface AuthLifecycleEvent {
  type: AuthLifecycleEventType;
  at: string;
  path?: string;
}

type AuthListener = (event: AuthLifecycleEvent) => void;
const _authListeners = new Set<AuthListener>();

export function subscribeAuthEvents(listener: AuthListener): () => void {
  _authListeners.add(listener);
  return () => {
    _authListeners.delete(listener);
  };
}

export function emitAuthEvent(type: AuthLifecycleEventType, path?: string) {
  const event: AuthLifecycleEvent = { type, at: new Date().toISOString(), path };
  _authListeners.forEach((fn) => {
    try {
      fn(event);
    } catch {
      // Ignore subscriber errors
    }
  });
}

export interface ApiFetchOptions extends RequestInit {
  silentAuthCheck?: boolean;
}

export async function apiFetch<T>(path: string, init?: ApiFetchOptions, _retried = false): Promise<T> {
  const { silentAuthCheck = false, ...fetchInit } = init || {};
  const method = (fetchInit.method || "GET").toUpperCase();
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    Accept: "application/json",
    ...((fetchInit.headers as Record<string, string>) || {}),
  };

  if (!["GET", "HEAD", "OPTIONS"].includes(method)) {
    const csrf = await ensureCsrfToken();
    if (csrf) headers["X-CSRF-Token"] = csrf;
  }

  const response = await fetch(path, {
    ...fetchInit,
    credentials: "include",
    headers,
  });

  if (
    response.status === 401 &&
    !_retried &&
    !path.startsWith("/api/auth/login") &&
    !path.startsWith("/api/auth/refresh") &&
    !path.startsWith("/api/auth/mfa") &&
    !path.startsWith("/api/entry")
  ) {
    const refreshRes = await fetch("/api/auth/refresh", {
      method: "POST",
      credentials: "include",
    });
    if (refreshRes.ok) {
      emitAuthEvent("token_exchanged", "/api/auth/refresh");
      return apiFetch<T>(path, init, true);
    }
    if (!silentAuthCheck) {
      emitAuthEvent("token_expired", path);
    }
  } else if (response.status === 401 && _retried && !silentAuthCheck) {
    emitAuthEvent("token_expired", path);
  }

  const isJson = response.headers.get("content-type")?.includes("application/json");
  const data = (isJson ? await response.json() : {}) as ApiErrorPayload & T;

  if (!response.ok) {
    throw new ApiError(
      response.status,
      data.message || data.detail || "The server could not process the request.",
      data.field ?? null,
      data.errors || {}
    );
  }

  if (path === "/api/auth/refresh") {
    emitAuthEvent("token_exchanged", path);
  } else if (
    (path === "/api/auth/login" && !(data as { mfa_required?: boolean }).mfa_required) ||
    path === "/api/auth/mfa/enable" ||
    path === "/api/auth/mfa/verify"
  ) {
    emitAuthEvent("token_created", path);
  } else if (path === "/api/auth/logout" || path === "/api/auth/logout-all") {
    emitAuthEvent("logged_out", path);
  }

  return data;
}
