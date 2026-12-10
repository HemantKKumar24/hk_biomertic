"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { FormEvent, Suspense, useEffect, useState } from "react";
import { ApiError, apiFetch } from "@/lib/api";

function ResetAccessInner() {
  const params = useSearchParams();
  const token = params.get("token") || "";
  const [checking, setChecking] = useState(true);
  const [valid, setValid] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [issued, setIssued] = useState<{ key: string; valid_through: string } | null>(null);

  useEffect(() => {
    let active = true;
    async function verify() {
      if (!token) {
        setValid(false);
        setChecking(false);
        return;
      }
      try {
        await apiFetch(`/api/member/reset?token=${encodeURIComponent(token)}`, { cache: "no-store" });
        if (active) setValid(true);
      } catch {
        if (active) setValid(false);
      } finally {
        if (active) setChecking(false);
      }
    }
    verify();
    return () => {
      active = false;
    };
  }, [token]);

  async function handleReset(e: FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    try {
      const res = await apiFetch<{ key: string; valid_through: string }>("/api/member/reset", {
        method: "POST",
        body: JSON.stringify({ token }),
      });
      setIssued(res);
    } catch (err) {
      if (err instanceof ApiError && err.status === 410) {
        setValid(false);
      }
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="wrap section portal">
      <h1>Reset member access</h1>
      <section className="card">
        {checking ? (
          <p>Checking reset link&hellip;</p>
        ) : issued ? (
          <>
            <p className="notice" data-tone="success" role="status">
              New key issued. Save it now.
            </p>
            <label>
              Access key
              <input value={issued.key} readOnly spellCheck={false} />
            </label>
            <p>
              The key works through {issued.valid_through}. It is displayed only here. Existing member sessions have been
              signed out.
            </p>
            <Link className="button" href="/member">
              Sign in with new key
            </Link>
          </>
        ) : valid ? (
          <form onSubmit={handleReset}>
            <p>Generate a new key for your membership. Save it before leaving the page.</p>
            <button type="submit" disabled={submitting}>
              {submitting ? "Generating…" : "Reset my access key"}
            </button>
          </form>
        ) : (
          <p>This link is invalid or has expired. Ask the front desk for a new one.</p>
        )}
      </section>
    </div>
  );
}

export default function MemberResetPage() {
  return (
    <Suspense
      fallback={
        <div className="wrap section portal">
          <p>Loading&hellip;</p>
        </div>
      }
    >
      <ResetAccessInner />
    </Suspense>
  );
}
