"use client";

import { useState } from "react";
import { MemberBarcode } from "@/components/MemberBarcode";

export function SpotlightPhoneCard({
  code = "HK-101",
  memberName = "Aarav Mehta",
  plan = "Strength Club",
}: {
  code?: string;
  memberName?: string;
  plan?: string;
}) {
  const [verified, setVerified] = useState(false);

  return (
    <div className="spotlight-stage">
      <div className="spotlight-beam" aria-hidden="true" />
      <div className="spotlight-phone">
        <div className="phone-notch" />
        <div className="phone-time">9:41</div>
        <p className="phone-sub">DIGITAL ENTRY PASS</p>

        {verified ? (
          <div className="phone-verified arrive">
            <span className="badge ok-badge" style={{ marginBottom: ".5rem" }}>
              Check-In Verified &middot; Active
            </span>
            <strong style={{ display: "block", fontSize: "1.1rem" }}>{memberName}</strong>
            <small style={{ color: "var(--muted)", display: "block", marginBottom: ".65rem" }}>{plan}</small>
            <div className="member-card" style={{ padding: ".55rem" }}>
              <MemberBarcode code={code} />
              <strong style={{ fontSize: ".9rem" }}>{code}</strong>
            </div>
            <button type="button" className="quiet pill-btn" style={{ marginTop: ".75rem" }} onClick={() => setVerified(false)}>
              Reset scanner
            </button>
          </div>
        ) : (
          <button
            type="button"
            className="scan-ring-btn"
            onClick={() => setVerified(true)}
            aria-label="Tap to simulate instant mobile check-in"
          >
            <span className="scan-ring-outer" />
            <span className="scan-ring-inner">TAP TO CHECK IN</span>
          </button>
        )}

        <div className="pedestal-ring" style={{ marginTop: "1rem" }} />
      </div>
    </div>
  );
}
