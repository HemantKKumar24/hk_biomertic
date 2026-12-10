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

export async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, {
    ...init,
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
      Accept: "application/json",
      ...(init?.headers || {}),
    },
  });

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
