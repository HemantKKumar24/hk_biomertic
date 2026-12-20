"use client";

import { FormEvent, useEffect, useState } from "react";
import { Mail, QrCode } from "@/components/Icons";
import { QrCodeImage } from "@/components/MemberQrCode";

export interface ScannerPairNotice {
  scanner_id: number;
  device_identifier: string;
  pairing_token: string;
  pairing_url?: string;
  expires_at: string;
  emailed_to?: string;
}

function originFromPairingUrl(pairingUrl?: string): string {
  if (!pairingUrl) return "";
  try {
    return new URL(pairingUrl).origin;
  } catch {
    return "";
  }
}

export function ScannerPairingPanel({
  pairNotice,
  onSendEmail,
}: {
  pairNotice: ScannerPairNotice;
  onSendEmail: (scannerId: number, email: string, publicBaseUrl: string) => Promise<void>;
}) {
  const [baseUrl, setBaseUrl] = useState("");
  const [pcOrigin, setPcOrigin] = useState("");
  const [copied, setCopied] = useState(false);
  const [emailTo, setEmailTo] = useState(pairNotice.emailed_to || "");
  const [sending, setSending] = useState(false);

  useEffect(() => {
    const winOrigin = window.location.origin;
    setPcOrigin(winOrigin);
    const isLoopback =
      window.location.hostname === "localhost" || window.location.hostname === "127.0.0.1";
    const serverOrigin = originFromPairingUrl(pairNotice.pairing_url);

    if (!isLoopback) {
      setBaseUrl(winOrigin);
    } else if (serverOrigin && !serverOrigin.includes("localhost") && !serverOrigin.includes("127.0.0.1")) {
      setBaseUrl(serverOrigin);
    } else {
      setBaseUrl(winOrigin);
      fetch("/api/config", { cache: "no-store" })
        .then((r) => (r.ok ? r.json() : null))
        .then((cfg: { dev_lan_ip?: string } | null) => {
          if (cfg?.dev_lan_ip) {
            const port = window.location.port ? `:${window.location.port}` : "";
            setBaseUrl(`${window.location.protocol}//${cfg.dev_lan_ip}${port}`);
          }
        })
        .catch(() => {});
    }
    setCopied(false);
  }, [pairNotice.pairing_token, pairNotice.pairing_url]);

  const cleanBase = (baseUrl || "").trim().replace(/\/+$/, "");
  const connectUrl = cleanBase
    ? `${cleanBase}/scanner?token=${encodeURIComponent(pairNotice.pairing_token)}`
    : pairNotice.pairing_url || `/scanner?token=${encodeURIComponent(pairNotice.pairing_token)}`;
  const pcScannerUrl = pcOrigin
    ? `${pcOrigin}/scanner?token=${encodeURIComponent(pairNotice.pairing_token)}`
    : connectUrl;

  const stillLocalhost =
    cleanBase.includes("://localhost") || cleanBase.includes("://127.0.0.1");

  async function handleCopy() {
    try {
      await navigator.clipboard.writeText(connectUrl);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2000);
    } catch {
      // Clipboard optional
    }
  }

  async function handleEmailSubmit(e: FormEvent) {
    e.preventDefault();
    if (!emailTo.trim()) return;
    setSending(true);
    try {
      await onSendEmail(pairNotice.scanner_id, emailTo.trim(), cleanBase);
    } finally {
      setSending(false);
    }
  }

  return (
    <div className="card" style={{ marginTop: "1rem", background: "#120e10", padding: "1rem" }}>
      <div className="record-heading" style={{ marginBottom: ".6rem" }}>
        <strong style={{ display: "inline-flex", alignItems: "center", gap: ".4rem" }}>
          <QrCode size={16} aria-hidden="true" />
          Connect Scanner ({pairNotice.device_identifier})
        </strong>
        <span className="badge ok-badge">Single-use · 15 min</span>
      </div>

      <div style={{ display: "flex", flexWrap: "wrap", gap: "1rem", alignItems: "center" }}>
        <div style={{ textAlign: "center" }}>
          <QrCodeImage
            value={connectUrl}
            alt={`Scan QR to pair ${pairNotice.device_identifier}`}
            size={172}
          />
          <small style={{ display: "block", color: "var(--muted)", marginTop: ".35rem" }}>
            Scan with entrance phone camera
          </small>
        </div>

        <div style={{ flex: "1 1 240px", minWidth: 0 }}>
          <label style={{ marginBottom: ".45rem" }}>
            Device Reachable URL (Phone LAN / Tunnel / Production)
            <input
              type="url"
              value={baseUrl}
              onChange={(e) => setBaseUrl(e.target.value)}
              placeholder="http://192.168.0.104:3000 or https://your-domain.com"
              style={{ fontSize: ".82rem" }}
            />
          </label>
          <label style={{ marginBottom: ".45rem" }}>
            Direct Pairing URL
            <input
              readOnly
              value={connectUrl}
              onFocus={(e) => e.currentTarget.select()}
              style={{ fontSize: ".82rem" }}
            />
          </label>
          <div className="hero-actions" style={{ marginBottom: ".75rem" }}>
            <button type="button" className="quiet pill-btn" onClick={handleCopy}>
              {copied ? "Copied Link!" : "Copy Phone Link"}
            </button>
            <a className="pill-btn" href={connectUrl} target="_blank" rel="noreferrer">
              Open Phone URL
            </a>
            {pcScannerUrl !== connectUrl ? (
              <a className="quiet pill-btn" href={pcScannerUrl} target="_blank" rel="noreferrer">
                Open on This PC
              </a>
            ) : null}
          </div>

          <form onSubmit={handleEmailSubmit}>
            <label style={{ marginBottom: ".4rem" }}>
              <span style={{ display: "inline-flex", alignItems: "center", gap: ".35rem" }}>
                <Mail size={14} aria-hidden="true" />
                Send pairing link to email (open on target device)
              </span>
              <input
                type="email"
                required
                placeholder="entrance-tablet@gmail.com"
                value={emailTo}
                onChange={(e) => setEmailTo(e.target.value)}
              />
            </label>
            <button type="submit" className="quiet pill-btn" disabled={sending}>
              {sending ? "Sending…" : "Send Pairing Link via Email"}
            </button>
          </form>

          {pairNotice.emailed_to ? (
            <small style={{ display: "block", marginTop: ".45rem", color: "#8be0a4" }}>
              Pairing link sent to <code>{pairNotice.emailed_to}</code>.
            </small>
          ) : null}
          {stillLocalhost ? (
            <small style={{ display: "block", marginTop: ".45rem", color: "var(--warn)" }}>
              Replace <code>localhost</code> above with your PC&apos;s Wi-Fi IP (shown in Next.js terminal as{" "}
              <code>Network: http://192.168.x.x:3000</code>) or an HTTPS tunnel URL so a phone can connect.
            </small>
          ) : (
            <small style={{ display: "block", marginTop: ".45rem", color: "var(--muted)" }}>
              Note: continuous live phone camera video requires HTTPS (e.g. Cloudflare Tunnel, ngrok, or production). On local HTTP Wi-Fi, <strong>Take QR Photo</strong> and <strong>Member ID</strong> work right away.
            </small>
          )}
        </div>
      </div>
    </div>
  );
}
