"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { FormEvent, useEffect, useState } from "react";
import { routeForRole, useAuth } from "@/components/AuthProvider";
import { Icon } from "@/components/Icons";
import { QrCodeImage } from "@/components/MemberQrCode";
import { PasswordInput } from "@/components/PasswordInput";
import { PortalSkeleton } from "@/components/Skeleton";
import { ApiError, apiFetch } from "@/lib/api";

export default function LoginPage() {
  const router = useRouter();
  const { user, loading, tokenState, refreshSession } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [mfaStep, setMfaStep] = useState<"none" | "verify" | "setup">("none");
  const [mfaSecret, setMfaSecret] = useState("");
  const [mfaUri, setMfaUri] = useState("");
  const [totpCode, setTotpCode] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (!loading && user) {
      router.replace(routeForRole(user.role));
    }
  }, [loading, user, router]);

  async function handleLogin(e: FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    setError("");
    try {
      const res = await apiFetch<{ mfa_required: boolean; mfa_setup_required?: boolean; role: string }>(
        "/api/auth/login",
        {
          method: "POST",
          body: JSON.stringify({ email, password }),
        }
      );
      if (res.mfa_required) {
        if (res.mfa_setup_required) {
          const setup = await apiFetch<{ secret: string; provisioning_uri: string }>("/api/auth/mfa/setup", {
            method: "POST",
          });
          setMfaSecret(setup.secret);
          setMfaUri(setup.provisioning_uri);
          setMfaStep("setup");
        } else {
          setMfaStep("verify");
        }
        return;
      }
      await refreshSession({ silent: true });
      router.push(routeForRole(res.role));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Authentication failed.");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleMfaSubmit(e: FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    setError("");
    try {
      const endpoint = mfaStep === "setup" ? "/api/auth/mfa/enable" : "/api/auth/mfa/verify";
      const res = await apiFetch<{ role: string }>(endpoint, {
        method: "POST",
        body: JSON.stringify({ code: totpCode }),
      });
      await refreshSession({ silent: true });
      router.push(routeForRole(res.role));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Invalid authenticator code.");
    } finally {
      setSubmitting(false);
    }
  }

  if (loading || user) return <PortalSkeleton title="Checking session…" />;

  return (
    <div className="wrap section auth-layout">
      <div className="auth-photo">
        <span>PORTAL ACCESS</span>
      </div>
      <section className="card glass-card auth-panel">
        <div className="icon-tile">
          <Icon name="users" />
        </div>
        <h1>{mfaStep === "none" ? "Sign in" : mfaStep === "setup" ? "Configure MFA" : "Two-Factor Check"}</h1>
        <p>
          {mfaStep === "none"
            ? "Sign in with your account email and password."
            : mfaStep === "setup"
              ? "Super Admin accounts require TOTP authenticator enrollment."
              : "Enter the 6-digit code from your authenticator app."}
        </p>
        {tokenState === "logged_out" ? (
          <p className="notice arrive" data-tone="info" role="status">
            Signed out cleanly. Active access &amp; refresh tokens were revoked.
          </p>
        ) : tokenState === "token_expired" ? (
          <p className="notice arrive" data-tone="error" role="status">
            Your session token expired or was revoked. Please sign in again to issue new tokens.
          </p>
        ) : null}
        {error ? (
          <p className="notice arrive" data-tone="error" role="alert">
            {error}
          </p>
        ) : null}

        {mfaStep === "none" ? (
          <form onSubmit={handleLogin}>
            <label>
              Email address
              <input
                type="email"
                required
                autoComplete="username"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
              />
            </label>
            <PasswordInput
              label="Password"
              name="password"
              value={password}
              onChange={setPassword}
              toggleLabel="password"
            />
            <button type="submit" disabled={submitting}>
              {submitting ? "Signing in…" : "Sign in"}
            </button>
          </form>
        ) : (
          <form onSubmit={handleMfaSubmit}>
            {mfaStep === "setup" ? (
              <div className="qr-pass-box" style={{ textAlign: "center" }}>
                <QrCodeImage
                  value={mfaUri}
                  alt="Scan this QR code with your authenticator app"
                  size={196}
                />
                <div className="qr-pass-meta">
                  <strong>Scan with Authenticator App</strong>
                  <small>Google Authenticator, Microsoft Authenticator, or Authy</small>
                  <small style={{ marginTop: ".35rem", wordBreak: "break-all" }}>
                    Manual key: <code>{mfaSecret}</code>
                  </small>
                </div>
              </div>
            ) : null}
            <label>
              6-digit TOTP code
              <input
                inputMode="numeric"
                maxLength={6}
                required
                placeholder="123456"
                value={totpCode}
                onChange={(e) => setTotpCode(e.target.value)}
              />
            </label>
            <button type="submit" disabled={submitting}>
              {submitting ? "Verifying…" : mfaStep === "setup" ? "Enable MFA & Sign In" : "Verify & Sign In"}
            </button>
          </form>
        )}

        <p style={{ marginTop: "1rem" }}>
          <Link href="/forgot-password">Forgot password?</Link> &middot;{" "}
          <Link href="/request-account">Request account</Link>
        </p>
      </section>
    </div>
  );
}
