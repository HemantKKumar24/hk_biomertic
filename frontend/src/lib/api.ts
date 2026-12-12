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

function getCookieValue(name: string): string {
  if (typeof document === "undefined") return "";
  const prefix = `${name}=`;
  const found = document.cookie.split("; ").find((row) => row.startsWith(prefix));
  return found ? decodeURIComponent(found.slice(prefix.length)) : "";
}

async function ensureCsrfToken(): Promise<string> {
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

export async function apiFetch<T>(path: string, init?: RequestInit, _retried = false): Promise<T> {
  const method = (init?.method || "GET").toUpperCase();
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    Accept: "application/json",
    ...((init?.headers as Record<string, string>) || {}),
  };

  if (!["GET", "HEAD", "OPTIONS"].includes(method)) {
    const csrf = await ensureCsrfToken();
    if (csrf) headers["X-CSRF-Token"] = csrf;
  }

  const response = await fetch(path, {
    ...init,
    credentials: "include",
    headers,
  });

  if (
    response.status === 401 &&
    !_retried &&
    !path.startsWith("/api/auth/login") &&
    !path.startsWith("/api/auth/refresh") &&
    !path.startsWith("/api/auth/mfa")
  ) {
    const refreshRes = await fetch("/api/auth/refresh", {
      method: "POST",
      credentials: "include",
    });
    if (refreshRes.ok) {
      return apiFetch<T>(path, init, true);
    }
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
  return data;
}
