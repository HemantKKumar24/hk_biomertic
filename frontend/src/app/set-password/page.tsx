"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { FormEvent, Suspense, useState } from "react";
import { PasswordInput } from "@/components/PasswordInput";
import { ApiError, apiFetch } from "@/lib/api";

function SetPasswordInner() {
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
      await apiFetch("/api/auth/set-password", {
        method: "POST",
        body: JSON.stringify({ token, new_password: password }),
      });
      setDone(true);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not set password.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <section className="wrap section portal">
      <h1>Set your password</h1>
      <div className="card glass-card">
        {!token ? (
          <p className="notice" data-tone="error">
            Missing setup token. Open the exact link from your email.
          </p>
        ) : done ? (
          <>
            <p className="notice" data-tone="success" role="status">
              Your password is set. You can now sign in.
            </p>
            <Link className="button" href="/login">
              Go to sign-in
            </Link>
          </>
        ) : (
          <>
            <p>Choose a strong password (12–128 characters, including uppercase, lowercase, and numbers).</p>
            {error ? (
              <p className="notice arrive" data-tone="error" role="alert">
                {error}
              </p>
            ) : null}
            <form onSubmit={handleSubmit}>
              <PasswordInput
                label="New password"
                name="password"
                value={password}
                onChange={setPassword}
                autoComplete="new-password"
                minLength={12}
                maxLength={128}
              />
              <PasswordInput
                label="Confirm password"
                name="confirm"
                value={confirm}
                onChange={setConfirm}
                autoComplete="new-password"
                minLength={12}
                maxLength={128}
              />
              <button type="submit" disabled={saving}>
                {saving ? "Saving…" : "Set password"}
              </button>
            </form>
          </>
        )}
      </div>
    </section>
  );
}

export default function SetPasswordPage() {
  return (
    <Suspense fallback={<section className="wrap section portal"><p>Loading…</p></section>}>
      <SetPasswordInner />
    </Suspense>
  );
}
