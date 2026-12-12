"use client";

import { useState } from "react";
import {
  Activity,
  CalendarDays,
  Camera,
  CreditCard,
  Dumbbell,
  MessageCircle,
  QrCode,
  ShieldCheck,
  TrendingUp,
} from "@/components/Icons";
import { Reveal } from "@/components/Reveal";
import { TiltCard } from "@/components/TiltCard";

const FEATURE_GROUPS = [
  {
    title: "Membership management",
    state: "Available",
    description: "Add members, renew memberships, filter active/overdue/expired accounts, and issue or reset portal keys.",
    Icon: ShieldCheck,
  },
  {
    title: "Staff attendance & peak hours",
    state: "Available",
    description: "Camera, image upload, or pasted QR pass check-ins with HMAC verification, full member dossier lookup, and 7-day analytics.",
    Icon: Activity,
  },
  {
    title: "Member dashboard & workout log",
    state: "Available",
    description: "Downloadable HMAC-signed QR access pass, attendance streaks, editable weekly goals, workout/PR logbook, and visit history.",
    Icon: QrCode,
  },
  {
    title: "Class timetable & booking",
    state: "Available",
    description: "Live class schedule with capacity limits, coach assignments, and 1-click member booking or cancellation.",
    Icon: CalendarDays,
  },
  {
    title: "Payment & dues ledger",
    state: "Available",
    description: "Record UPI/Cash/Card payments, auto-extend expiry dates, and track today's & monthly collections.",
    Icon: CreditCard,
  },
  {
    title: "Lead CRM & WhatsApp reminders",
    state: "Available",
    description: "Move enquiries across New → Trial → Follow-up → Converted stages and open 1-click WhatsApp reminders.",
    Icon: MessageCircle,
  },
  {
    title: "1RM & Strength calculator",
    state: "Available",
    description: "Interactive Epley 1-Rep Max, training zone weights, and daily protein calculator right on the homepage.",
    Icon: TrendingUp,
  },
  {
    title: "Phone camera scanning",
    state: "Compatible devices",
    description: "Scan membership barcodes and QR codes containing a member code on supported browsers over HTTPS.",
    Icon: Camera,
  },
  {
    title: "Passkey sign-in",
    state: "Roadmap",
    description: "Sign in on a personal device using supported fingerprint or Face ID verification.",
    Icon: Dumbbell,
  },
] as const;

export default function FeaturesPage() {
  const [filter, setFilter] = useState<"all" | "ready" | "roadmap">("all");

  const visible = FEATURE_GROUPS.filter((item) => {
    const isRoadmap = item.state === "Roadmap";
    if (filter === "roadmap") return isRoadmap;
    if (filter === "ready") return !isRoadmap;
    return true;
  });

  return (
    <section className="wrap section info-page">
      <div className="banner-frame" style={{ marginBottom: "1.5rem" }}>
        <img src="/images/hero-2.png" alt="TEAM MUSCLE FITNESS training floor" />
        <div>
          <p className="eyebrow">CLUB CAPABILITIES</p>
          <h1 style={{ marginBottom: ".35rem" }}>Everything Inside the Club Portal</h1>
          <p style={{ margin: 0 }}>Built for members, coaches, and front-desk operations at TEAM MUSCLE FITNESS.</p>
        </div>
      </div>

      <div className="filter-buttons" data-feature-filters>
        <button
          type="button"
          className={filter === "all" ? "" : "quiet"}
          aria-pressed={filter === "all"}
          onClick={() => setFilter("all")}
        >
          All features
        </button>
        <button
          type="button"
          className={filter === "ready" ? "" : "quiet"}
          aria-pressed={filter === "ready"}
          onClick={() => setFilter("ready")}
        >
          Available now
        </button>
        <button
          type="button"
          className={filter === "roadmap" ? "" : "quiet"}
          aria-pressed={filter === "roadmap"}
          onClick={() => setFilter("roadmap")}
        >
          Roadmap
        </button>
      </div>
      <Reveal>
        <div className="grid feature-grid">
          {visible.map((item) => {
            const CardIcon = item.Icon;
            return (
              <TiltCard className="card feature-card" key={item.title}>
                <div className="record-heading" style={{ marginBottom: ".65rem" }}>
                  <div className="icon-tile" style={{ marginBottom: 0 }}>
                    <CardIcon size={20} aria-hidden="true" />
                  </div>
                  <span className="badge feature-badge" style={{ marginBottom: 0 }}>
                    {item.state}
                  </span>
                </div>
                <h2>{item.title}</h2>
                <p>{item.description}</p>
              </TiltCard>
            );
          })}
        </div>
      </Reveal>
    </section>
  );
}
