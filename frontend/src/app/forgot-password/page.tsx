"use client";

import Link from "next/link";
import { FormEvent, useState } from "react";
import { ApiError, apiFetch } from "@/lib/api";

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [sent, setSent] = useState(false);
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setSaving(true);
    setError("");
    try {
      await apiFetch("/api/auth/forgot-password", {
        method: "POST",
        body: JSON.stringify({ email }),
      });
      setSent(true);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Request failed.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <section className="wrap section portal">
      <h1>Forgot password</h1>
      <div className="card glass-card">
        {sent ? (
          <>
            <p className="notice" data-tone="success" role="status">
              If an active account matches that email, a single-use password reset link has been sent.
            </p>
            <Link className="button" href="/login">
              Back to sign-in
            </Link>
          </>
        ) : (
          <>
            <p>Enter your account email address to receive a 30-minute reset link.</p>
            {error ? (
              <p className="notice" data-tone="error" role="alert">
                {error}
              </p>
            ) : null}
            <form onSubmit={handleSubmit}>
              <label>
                Email address
                <input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
              </label>
              <button type="submit" disabled={saving}>
                {saving ? "Sending…" : "Send reset link"}
              </button>
            </form>
          </>
        )}
      </div>
    </section>
  );
}
