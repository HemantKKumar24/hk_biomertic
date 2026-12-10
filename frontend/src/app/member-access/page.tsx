"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { FormEvent, Suspense, useEffect, useState } from "react";
import { ApiError, apiFetch } from "@/lib/api";

interface MemberAccessInfo {
  code: string;
  name: string;
  valid_through: string | null;
}

interface AccessResult {
  code: string;
  name: string;
  mode: "key" | "reset";
  key?: string;
  valid_through?: string;
  reset_path?: string;
}

function MemberAccessInner() {
  const router = useRouter();
  const params = useSearchParams();
  const code = params.get("code") || "";

  const [info, setInfo] = useState<MemberAccessInfo | null>(null);
  const [result, setResult] = useState<AccessResult | null>(null);
  const [loading, setLoading] = useState(true);
  const [notFound, setNotFound] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    let active = true;
    async function load() {
      if (!code) {
        setNotFound(true);
        setLoading(false);
        return;
      }
      try {
        const res = await apiFetch<MemberAccessInfo>(`/api/staff/member-access/${encodeURIComponent(code)}`, {
          cache: "no-store",
        });
        if (active) setInfo(res);
      } catch (err) {
        if (!active) return;
        if (err instanceof ApiError && err.status === 401) {
          router.replace("/admin");
          return;
        }
        setNotFound(true);
      } finally {
        if (active) setLoading(false);
      }
    }
    load();
    return () => {
      active = false;
    };
  }, [code, router]);

  async function handleGenerate(e: FormEvent) {
    e.preventDefault();
    if (!info) return;
    setSubmitting(true);
    try {
      const res = await apiFetch<AccessResult>(`/api/staff/member-access/${encodeURIComponent(info.code)}`, {
        method: "POST",
      });
      setResult(res);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        router.replace("/admin");
      }
    } finally {
      setSubmitting(false);
    }
  }

  if (loading) {
    return (
      <div className="wrap section portal">
        <p>Loading member access&hellip;</p>
      </div>
    );
  }

  if (notFound || !info) {
    return (
      <div className="wrap section portal">
        <Link href="/desk">Back to front desk</Link>
        <h1>Member not found</h1>
      </div>
    );
  }

  const resetUrl =
    result?.reset_path && typeof window !== "undefined"
      ? new URL(result.reset_path, window.location.origin).href
      : result?.reset_path || "";

  return (
    <div className="wrap section portal">
      <Link href="/desk">Back to front desk</Link>
      <h1>Member access</h1>
      <p>
        {info.name} &middot; {info.code}
      </p>
      <section className="card">
        {result?.mode === "key" && result.key ? (
          <>
            <p className="notice" data-tone="success" role="status">
              New key issued. Save it now.
            </p>
            <label>
              Access key
              <input value={result.key} readOnly spellCheck={false} />
            </label>
            <p>
              The key works through {result.valid_through}. It is displayed only here. Existing member sessions have
              been signed out.
            </p>
            <Link className="button" href="/desk">
              Back to front desk
            </Link>
            <p>Share the member code and key privately with the member.</p>
            <Link href="/staff/requests">Back to requests</Link>
          </>
        ) : result?.mode === "reset" && result.reset_path ? (
          <>
            <label>
              One-time reset link
              <input value={resetUrl} readOnly onFocus={(e) => e.currentTarget.select()} />
            </label>
            <p>
              Share this link privately. It expires in 30 minutes and can be used once. The existing key remains in
              effect until it expires or the member uses the link.
            </p>
          </>
        ) : (
          <form onSubmit={handleGenerate}>
            <p>
              {info.valid_through
                ? `An access key already exists and is valid through ${info.valid_through}. Only the member can see a new key after using the reset link.`
                : "Generate the member’s first key and share it privately."}
            </p>
            <button type="submit" disabled={submitting}>
              {submitting
                ? "Generating…"
                : info.valid_through
                  ? "Create one-time reset link"
                  : "Generate access key"}
            </button>
          </form>
        )}
      </section>
    </div>
  );
}

export default function MemberAccessPage() {
  return (
    <Suspense
      fallback={
        <div className="wrap section portal">
          <p>Loading&hellip;</p>
        </div>
      }
    >
      <MemberAccessInner />
    </Suspense>
  );
}
