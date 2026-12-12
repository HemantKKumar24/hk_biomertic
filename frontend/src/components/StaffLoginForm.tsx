"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { FormEvent, useEffect, useState } from "react";
import { Icon } from "@/components/Icons";
import { PasswordInput } from "@/components/PasswordInput";
import { PortalSkeleton } from "@/components/Skeleton";
import { ApiError, apiFetch, GYM_NAME, OWNER_MIN_LENGTH } from "@/lib/api";

export function StaffLoginForm() {
  const router = useRouter();
  const [checking, setChecking] = useState(true);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    apiFetch("/api/staff/me", { cache: "no-store" })
      .then(() => router.replace("/desk"))
      .catch(() => setChecking(false));
  }, [router]);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    setError("");
    try {
      await apiFetch("/api/staff/login", {
        method: "POST",
        body: JSON.stringify({ username, password }),
      });
      router.push("/desk");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Connection lost. Try again.");
    } finally {
      setSubmitting(false);
    }
  }

  if (checking) {
    return <PortalSkeleton title="Checking staff session…" />;
  }

  return (
    <div className="wrap section auth-layout">
      <div className="auth-photo">
        <span>{GYM_NAME}</span>
      </div>
      <section className="card auth-panel">
        <div className="icon-tile">
          <Icon name="users" />
        </div>
        <h1>Admin sign-in</h1>
        <p>Sign in with your assigned staff username and password ({OWNER_MIN_LENGTH} characters minimum).</p>
        {error ? (
          <p className="notice arrive" data-tone="error" role="alert">
            {error}
          </p>
        ) : null}
        <form onSubmit={handleSubmit}>
          <label>
            Username
            <input
              name="username"
              required
              maxLength={120}
              autoComplete="username"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
            />
          </label>
          <PasswordInput
            label="Password"
            name="key"
            value={password}
            onChange={setPassword}
            minLength={OWNER_MIN_LENGTH}
            toggleLabel="password"
          />
          <button type="submit" disabled={submitting}>
            {submitting ? "Signing in…" : "Sign in"}
          </button>
        </form>
        <p>
          <Link href="/">Back to club home</Link>
        </p>
      </section>
    </div>
  );
}
