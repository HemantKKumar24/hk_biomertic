"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { FormEvent, Suspense, useState } from "react";
import { PasswordInput } from "@/components/PasswordInput";
import { ApiError, apiFetch } from "@/lib/api";

function ResetPasswordInner() {
  const params = useSearchParams();
  const token = params.get("token") || "";
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState("");
  const [done, setDone] = useState(false);
  const [saving, setSaving] = useState(false);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError("");
    if (password !== confirm) {
      setError("Passwords do not match.");
      return;
    }
    setSaving(true);
    try {
      await apiFetch("/api/auth/reset-password", {
        method: "POST",
        body: JSON.stringify({ token, new_password: password }),
      });
      setDone(true);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not reset password.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <section className="wrap section portal">
      <h1>Reset password</h1>
      <div className="card glass-card">
        {!token ? (
          <p className="notice" data-tone="error">
            Missing reset token.
          </p>
        ) : done ? (
          <>
            <p className="notice" data-tone="success">
              Password reset complete. All prior sessions were revoked.
            </p>
            <Link className="button" href="/login">
              Sign in with new password
            </Link>
          </>
        ) : (
          <>
            {error ? (
              <p className="notice" data-tone="error" role="alert">
                {error}
              </p>
            ) : null}
            <form onSubmit={handleSubmit}>
              <PasswordInput
                label="New password (12–128 chars, upper+lower+digit)"
                name="password"
                value={password}
                onChange={setPassword}
                autoComplete="new-password"
                minLength={12}
              />
              <PasswordInput
                label="Confirm new password"
                name="confirm"
                value={confirm}
                onChange={setConfirm}
                autoComplete="new-password"
                minLength={12}
              />
              <button type="submit" disabled={saving}>
                {saving ? "Resetting…" : "Reset password"}
              </button>
            </form>
          </>
        )}
      </div>
    </section>
  );
}

export default function ResetPasswordPage() {
  return (
    <Suspense fallback={<section className="wrap section portal"><p>Loading…</p></section>}>
      <ResetPasswordInner />
    </Suspense>
  );
}
