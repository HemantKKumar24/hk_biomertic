"use client";

import { useEffect, useState } from "react";
import { Lock, ShieldCheck } from "@/components/Icons";
import { TokenLifecycleState, useAuth } from "@/components/AuthProvider";

function describeState(state: TokenLifecycleState): string {
  switch (state) {
    case "token_created":
      return "Session Active · Token Issued";
    case "token_exchanged":
      return "Session Active · Token Exchanged";
    case "token_expired":
      return "Token Expired";
    case "logged_out":
      return "Logged Out";
    case "checking":
      return "Verifying Session…";
    default:
      return "Signed Out";
  }
}

function formatCountdown(totalSeconds: number): string {
  const mins = Math.floor(totalSeconds / 60);
  const secs = totalSeconds % 60;
  return `${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
}

export function SessionStatusStrip({ onOpenReauth }: { onOpenReauth?: () => void }) {
  const { user, tokenState, lastEventAt, exchangeToken } = useAuth();
  const [rotating, setRotating] = useState(false);
  const [nowMs, setNowMs] = useState(() => Date.now());

  const isSuperAdmin = user?.role === "SUPER_ADMIN";

  useEffect(() => {
    if (!isSuperAdmin) return;
    setNowMs(Date.now());
    const id = window.setInterval(() => setNowMs(Date.now()), 1000);
    return () => window.clearInterval(id);
  }, [isSuperAdmin, user?.reauth_expires_at]);

  if (!user) return null;

  const expiresLabel = user.session_expires_at
    ? new Date(user.session_expires_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })
    : "—";
  const eventLabel = lastEventAt
    ? new Date(lastEventAt).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" })
    : null;

  const reauthDeadlineMs = user.reauth_expires_at ? Date.parse(user.reauth_expires_at) : 0;
  const reauthRemainingSec = reauthDeadlineMs ? Math.max(0, Math.floor((reauthDeadlineMs - nowMs) / 1000)) : 0;

  return (
    <div
      className="card"
      style={{
        padding: ".6rem .9rem",
        marginBottom: "1rem",
        display: "flex",
        flexWrap: "wrap",
        alignItems: "center",
        justifyContent: "space-between",
        gap: ".65rem",
        background: "rgba(255, 255, 255, 0.025)",
      }}
    >
      <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: ".6rem", fontSize: ".88rem" }}>
        <ShieldCheck size={16} aria-hidden="true" />
        <span className="badge ok-badge">{describeState(tokenState)}</span>
        <span>
          <strong>{user.role}</strong> · {user.email}
        </span>
        <span className="badge" title="Total completed sign-ins for this account">
          Logins: {user.login_count ?? 0}
        </span>
        <span className="hint">
          Session expires ~{expiresLabel}
          {eventLabel ? ` · Updated ${eventLabel}` : ""}
        </span>
        {isSuperAdmin ? (
          <span
            className={`badge ${reauthRemainingSec > 0 ? "ok-badge" : "expired"}`}
            style={{ display: "inline-flex", alignItems: "center", gap: ".3rem" }}
            title="Sensitive Super Admin actions require an active MFA re-authentication window"
          >
            <Lock size={12} aria-hidden="true" />
            {reauthRemainingSec > 0
              ? `MFA Re-Auth: ${formatCountdown(reauthRemainingSec)}`
              : "MFA Re-Auth Expired"}
          </span>
        ) : null}
      </div>
      <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: ".45rem" }}>
        {isSuperAdmin && onOpenReauth && reauthRemainingSec < 300 ? (
          <button type="button" className="pill-btn" onClick={onOpenReauth}>
            {reauthRemainingSec > 0 ? "Extend MFA Re-Auth" : "Verify MFA Re-Auth"}
          </button>
        ) : null}
        <button
          type="button"
          className="quiet pill-btn"
          disabled={rotating}
          onClick={async () => {
            setRotating(true);
            await exchangeToken();
            setRotating(false);
          }}
        >
          {rotating ? "Exchanging…" : "Rotate Session Token"}
        </button>
      </div>
    </div>
  );
}
