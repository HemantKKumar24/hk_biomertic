import { NextRequest, NextResponse } from "next/server";

const backendBase = (): string | null => {
  const configured = process.env.BACKEND_URL?.trim();
  if (configured) return configured;
  if (process.env.NODE_ENV !== "production") return "http://127.0.0.1:8000";
  return null;
};

async function proxy(request: NextRequest, context: { params: Promise<{ path: string[] }> }) {
  const base = backendBase();
  if (!base) {
    return NextResponse.json(
      { detail: "BACKEND_URL is not configured for server-side API proxying." },
      { status: 503 }
    );
  }
  const { path } = await context.params;
  const targetUrl = new URL(`/api/${path.join("/")}`, base);
  targetUrl.search = request.nextUrl.search;

  const forwardHeaders = new Headers();
  for (const h of [
    "cookie",
    "content-type",
    "accept",
    "x-csrf-token",
    "x-scanner-token",
    "user-agent",
    "x-forwarded-for",
    "x-forwarded-host",
    "x-forwarded-proto",
  ]) {
    const val = request.headers.get(h);
    if (val) forwardHeaders.set(h, val);
  }
  if (!forwardHeaders.get("x-forwarded-for")) {
    const ip = request.headers.get("x-real-ip") || (process.env.NODE_ENV !== "production" ? "127.0.0.1" : "");
    if (ip) forwardHeaders.set("x-forwarded-for", ip);
  }

  const method = request.method;
  const body = method === "GET" || method === "HEAD" ? undefined : await request.arrayBuffer();

  try {
    const upstream = await fetch(targetUrl.toString(), {
      method,
      headers: forwardHeaders,
      body,
      redirect: "manual",
    });

    const responseHeaders = new Headers();
    const upstreamType = upstream.headers.get("content-type");
    if (upstreamType) responseHeaders.set("content-type", upstreamType);

    const setCookies =
      typeof upstream.headers.getSetCookie === "function"
        ? upstream.headers.getSetCookie()
        : upstream.headers.get("set-cookie")
          ? [upstream.headers.get("set-cookie") as string]
          : [];
    for (const sc of setCookies) {
      responseHeaders.append("set-cookie", sc);
    }

    return new NextResponse(upstream.body, {
      status: upstream.status,
      headers: responseHeaders,
    });
  } catch {
    return NextResponse.json(
      { detail: "Backend API service unavailable. Ensure FastAPI and PostgreSQL are running." },
      { status: 503 }
    );
  }
}

export const GET = proxy;
export const POST = proxy;
export const PUT = proxy;
export const PATCH = proxy;
export const DELETE = proxy;
