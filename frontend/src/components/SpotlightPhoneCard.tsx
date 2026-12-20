"use client";

import { useState } from "react";
import { MemberQrCode } from "@/components/MemberQrCode";

const SAMPLE_PREVIEW_VALUE = JSON.stringify({
  sample: true,
  club: "TEAM MUSCLE FITNESS",
  code: "SAMPLE-PASS",
  note: "Visual preview only. Unique HMAC-signed passes are issued per member on first sign-in.",
});

export function SpotlightPhoneCard() {
  const [revealed, setRevealed] = useState(false);

  return (
    <div className="spotlight-stage">
      <div className="spotlight-beam" aria-hidden="true" />
      <div className="spotlight-phone">
        <div className="phone-notch" />
        <div className="phone-time">PASS</div>
        <p className="phone-sub">SAMPLE QR PASS PREVIEW</p>

        {revealed ? (
          <div className="phone-verified arrive">
            <span className="badge active" style={{ marginBottom: ".5rem" }}>
              Sample Preview Only
            </span>
            <strong style={{ display: "block", fontSize: "1.02rem" }}>Persisted Per Member</strong>
            <small style={{ color: "var(--muted)", display: "block", marginBottom: ".65rem" }}>
              Generated once at first sign-in
            </small>
            <div className="member-card" style={{ padding: ".6rem", marginInline: "auto" }}>
              <MemberQrCode
                value={SAMPLE_PREVIEW_VALUE}
                code="SAMPLE-PASS"
                memberName="Sample Preview"
                size={136}
                label="Sample QR Preview"
              />
            </div>
            <button
              type="button"
              className="quiet pill-btn"
              style={{ marginTop: ".75rem" }}
              onClick={() => setRevealed(false)}
            >
              Hide sample QR
            </button>
          </div>
        ) : (
          <button
            type="button"
            className="scan-ring-btn"
            onClick={() => setRevealed(true)}
            aria-label="Preview sample member QR pass"
          >
            <span className="scan-ring-outer" />
            <span className="scan-ring-inner">PREVIEW SAMPLE QR</span>
          </button>
        )}

        <div className="pedestal-ring" style={{ marginTop: "1rem" }} />
      </div>
    </div>
  );
}
