"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Activity, CalendarDays, CreditCard, ShieldCheck } from "@/components/Icons";

interface PublicClass {
  id: number;
  title: string;
  coach: string;
  day_of_week: string;
  start_time: string;
  duration_min: number;
  capacity: number;
  level: string;
  upcoming_bookings: number;
}

const PILLARS = [
  {
    id: "qr",
    title: "Persisted User-Specific QR Passes",
    summary: "Generated once at first member sign-in, stored in SQLite, and revoked automatically on regeneration.",
    Icon: ShieldCheck,
  },
  {
    id: "classes",
    title: "Live Capacity-Enforced Classes",
    summary: "Browse coached sessions, check real spot counts, and reserve or cancel directly from your portal.",
    Icon: CalendarDays,
  },
  {
    id: "tracking",
    title: "Streaks, Goals & Workout Journal",
    summary: "Set weekly session targets, log sets and PRs, and inspect 7-day attendance consistency.",
    Icon: Activity,
  },
  {
    id: "billing",
    title: "Front-Desk Enrollment & Billing",
    summary: "Walk-in onboarding, locked plan rates, duplicate-safe receipt tracking, and in-app renewal alerts.",
    Icon: CreditCard,
  },
] as const;

export function InteractiveShowcase({
  classes,
  sessionsThisWeek,
  totalVisits,
}: {
  classes: PublicClass[];
  sessionsThisWeek: number;
  totalVisits: number;
}) {
  const [activeTab, setActiveTab] = useState(0);

  useEffect(() => {
    const timer = window.setInterval(() => {
      setActiveTab((prev) => (prev + 1) % PILLARS.length);
    }, 9000);
    return () => window.clearInterval(timer);
  }, [activeTab]);

  const current = PILLARS[activeTab];

  return (
    <section className="wrap section" id="experience">
      <p className="eyebrow">ENTERPRISE WORKFLOW</p>
      <h2>Built for Real Operations, Every Single Day</h2>
      <p>Select a pillar below to inspect how the member portal, class schedule, and front desk stay in sync.</p>

      <div className="showcase-grid">
        <div className="showcase-tabs" role="tablist" aria-label="Platform capabilities">
          {PILLARS.map((tab, idx) => {
            const active = idx === activeTab;
            return (
              <button
                key={tab.id}
                type="button"
                role="tab"
                aria-selected={active}
                className={`showcase-tab${active ? " active-tab" : ""}`}
                onClick={() => setActiveTab(idx)}
              >
                {tab.title}
                <small>{tab.summary}</small>
                <span className="tab-progress" key={active ? `active-${activeTab}` : tab.id} />
              </button>
            );
          })}
        </div>

        <div className="showcase-stage" role="tabpanel">
          {current.id === "qr" && (
            <>
              <div className="record-heading">
                <h3 style={{ fontSize: "1.3rem" }}>Unique Member Pass Lifecycle</h3>
                <span className="badge ok-badge">HMAC-SHA256</span>
              </div>
              <p style={{ margin: 0 }}>
                Unlike static codes or rotating timestamps, each member receives a unique persisted QR pass on their
                first login. It remains identical across page refreshes, logouts, and devices until explicitly
                regenerated or updated by staff.
              </p>
              <div className="zone-list">
                <div className="card" style={{ padding: ".85rem 1rem", background: "#120e10" }}>
                  <strong>1. First Sign-In Issuance</strong>
                  <p style={{ margin: ".25rem 0 0", fontSize: ".88rem" }}>
                    A unique cryptographic pass ID (`qid`) and signed payload are created once and saved to SQLite.
                  </p>
                </div>
                <div className="card" style={{ padding: ".85rem 1rem", background: "#120e10" }}>
                  <strong>2. Instant Revocation on Rotation</strong>
                  <p style={{ margin: ".25rem 0 0", fontSize: ".88rem" }}>
                    Regenerating a pass (by member or staff) increments the version and invalidates prior screenshots.
                  </p>
                </div>
              </div>
              <div className="hero-actions">
                <Link className="button" href="/member">
                  Sign in for my QR pass
                </Link>
                <Link className="quiet" href="/guide">
                  Read member guide
                </Link>
              </div>
            </>
          )}

          {current.id === "classes" && (
            <>
              <div className="record-heading">
                <h3 style={{ fontSize: "1.3rem" }}>Live Coached Class Batches</h3>
                <span className="badge active">{classes.length} Active</span>
              </div>
              {classes.length ? (
                <div className="zone-list">
                  {classes.slice(0, 4).map((cls) => (
                    <div className="card" style={{ padding: ".85rem 1rem", background: "#120e10" }} key={cls.id}>
                      <div className="record-heading">
                        <strong>{cls.title}</strong>
                        <span className="badge ok-badge">
                          {cls.start_time} &middot; {cls.duration_min}m
                        </span>
                      </div>
                      <p style={{ margin: ".3rem 0 0", fontSize: ".86rem" }}>
                        {cls.coach} &middot; {cls.day_of_week} &middot; {cls.capacity} spots ({cls.upcoming_bookings}{" "}
                        upcoming booked)
                      </p>
                    </div>
                  ))}
                </div>
              ) : (
                <p>No active classes scheduled yet.</p>
              )}
              <Link className="button" href="/classes">
                Check live timetable
              </Link>
            </>
          )}

          {current.id === "tracking" && (
            <>
              <div className="record-heading">
                <h3 style={{ fontSize: "1.3rem" }}>Attendance &amp; Workout Telemetry</h3>
                <span className="badge ok-badge">Live Database</span>
              </div>
              <div className="stats" style={{ gridTemplateColumns: "1fr 1fr", marginTop: 0 }}>
                <div style={{ padding: ".85rem" }}>
                  <span>Club Visits This Week</span>
                  <strong>{sessionsThisWeek}</strong>
                </div>
                <div style={{ padding: ".85rem" }}>
                  <span>Total Club Check-Ins</span>
                  <strong>{totalVisits}</strong>
                </div>
              </div>
              <p style={{ margin: 0 }}>
                Members configure a 1&ndash;7 day weekly training target, log lifts with duration and RPE feeling, and
                review personal 7-day attendance trends inside their dashboard.
              </p>
              <Link className="button" href="/member">
                Open workout journal
              </Link>
            </>
          )}

          {current.id === "billing" && (
            <>
              <div className="record-heading">
                <h3 style={{ fontSize: "1.3rem" }}>Walk-In, CRM &amp; Payment Integrity</h3>
                <span className="badge active">Role-Scoped</span>
              </div>
              <div className="zone-list">
                <div className="card" style={{ padding: ".85rem 1rem", background: "#120e10" }}>
                  <strong>Locked Price Snapshots</strong>
                  <p style={{ margin: ".25rem 0 0", fontSize: ".88rem" }}>
                    Updating a catalog plan price never alters existing members&apos; historical `purchased_price`.
                  </p>
                </div>
                <div className="card" style={{ padding: ".85rem 1rem", background: "#120e10" }}>
                  <strong>Idempotent Billing &amp; Owner Audit</strong>
                  <p style={{ margin: ".25rem 0 0", fontSize: ".88rem" }}>
                    Unique receipt references, 60-second duplicate cooldowns, and isolated owner refund/revenue reports.
                  </p>
                </div>
              </div>
              <div className="hero-actions">
                <Link className="button" href="/signup">
                  Request membership
                </Link>
                <Link className="quiet" href="/demo">
                  Book a 3-day trial
                </Link>
              </div>
            </>
          )}
        </div>
      </div>
    </section>
  );
}
