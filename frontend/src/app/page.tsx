"use client";

import Link from "next/link";
import { AreaLineChart } from "@/components/AreaLineChart";
import { AttendanceChart, ChartDay } from "@/components/AttendanceChart";
import { DonutGauge } from "@/components/DonutGauge";
import {
  Activity,
  ChevronRight,
  ExternalLink,
  Lock,
  LogIn,
  QrCode,
  ShieldCheck,
  UserCheck,
} from "@/components/Icons";
import { Reveal } from "@/components/Reveal";
import { SpotlightPhoneCard } from "@/components/SpotlightPhoneCard";
import { TiltCard } from "@/components/TiltCard";
import { CLUB } from "@/lib/club";

// Strictly static showcase data — real member/gym data is only loaded after authenticated sign-in.
const SAMPLE_ATTENDANCE: ChartDay[] = [
  { day: "sample-mon", weekday: "Mon", date_label: "Sample Day 1", count: 1 },
  { day: "sample-tue", weekday: "Tue", date_label: "Sample Day 2", count: 1 },
  { day: "sample-wed", weekday: "Wed", date_label: "Sample Day 3", count: 0 },
  { day: "sample-thu", weekday: "Thu", date_label: "Sample Day 4", count: 1 },
  { day: "sample-fri", weekday: "Fri", date_label: "Sample Day 5", count: 1 },
  { day: "sample-sat", weekday: "Sat", date_label: "Sample Day 6", count: 1 },
  { day: "sample-sun", weekday: "Sun", date_label: "Sample Day 7", count: 0 },
];

const PORTAL_ROLES = [
  {
    title: "Member Portal",
    badge: "USER",
    desc: "View your personal HMAC-signed QR pass, attendance streaks, workout log, class bookings, and payment receipts.",
    href: "/login",
    cta: "Member Sign In",
    Icon: UserCheck,
  },
  {
    title: "Gym Admin Desk",
    badge: "ADMIN",
    desc: "Manage your gym's members, check-ins, scanner devices, payments, and contact settings in one isolated workspace.",
    href: "/login",
    cta: "Admin Sign In",
    Icon: ShieldCheck,
  },
  {
    title: "Entrance Scanner",
    badge: "KIOSK",
    desc: "Dedicated check-in kiosk paired to a gym for live camera QR scans, photo upload, or Member ID entry.",
    href: "/scanner",
    cta: "Open Scanner",
    Icon: QrCode,
  },
];

const CORE_CAPABILITIES = [
  {
    title: "Persisted QR Entry Pass",
    desc: "Each member receives a unique HMAC-SHA256 pass on sign-in. Screenshots of rotated passes are automatically rejected.",
    Icon: QrCode,
  },
  {
    title: "Attendance & Streak Tracking",
    desc: "Duplicate-safe daily check-ins, 7-day activity charts, weekly consistency goals, and method-tagged visit history.",
    Icon: Activity,
  },
  {
    title: "Role-Isolated Privacy",
    desc: "No live member, payment, or club statistics are shown publicly. Every account sees only its own authorized data.",
    Icon: Lock,
  },
  {
    title: "Multi-Tenant Security",
    desc: "HttpOnly rotating sessions, CSRF protection, Argon2id passwords, and mandatory TOTP MFA for Super Admins.",
    Icon: ShieldCheck,
  },
];

export default function PortalHomePage() {
  const sampleWeeklyTotal = SAMPLE_ATTENDANCE.reduce((sum, d) => sum + d.count, 0);

  return (
    <>
      <section className="hero" style={{ minHeight: "auto", paddingBlock: "4.5rem 3.5rem" }}>
        <div
          className="hero-bg-layer is-active"
          style={{ backgroundImage: 'url("/images/hero-1.png")', opacity: 0.25 }}
          aria-hidden="true"
        />
        <div className="hero-scrim" aria-hidden="true" />
        <div className="hero-glow" aria-hidden="true" />

        <div className="wrap hero-split" style={{ alignItems: "center" }}>
          <div className="hero-copy">
            <p className="eyebrow hero-label">
              {CLUB.name} &bull; {CLUB.portalSubdomain}
            </p>
            <h1>
              Membership &amp;
              <br />
              Attendance Portal
            </h1>
            <p>
              Sign in to access your private QR entry pass, check-in history, workouts, and membership records. Real
              data is never shown publicly — each role sees only its own workspace after authentication.
            </p>
            <div className="hero-actions">
              <Link className="button inline-icon-link" href="/login">
                <LogIn size={17} aria-hidden="true" />
                <span>Sign In to Portal</span>
              </Link>
              <Link className="nav-link inline-icon-link" href="/request-account">
                <UserCheck size={16} aria-hidden="true" />
                <span>Request Account</span>
              </Link>
              <a className="nav-link inline-icon-link" href={CLUB.mainSiteUrl} target="_blank" rel="noreferrer">
                <span>Main Website</span>
                <ExternalLink size={15} aria-hidden="true" />
              </a>
            </div>
          </div>

          <TiltCard className="hero-pulse">
            <div className="pulse-header">
              <strong>Sample Member View</strong>
              <span className="badge warn-badge">Sample Preview</span>
            </div>
            <div className="pulse-metrics">
              <div className="pulse-metric">
                <span>Member Code</span>
                <strong style={{ fontSize: "1.25rem" }}>TMF-DEMO</strong>
              </div>
              <div className="pulse-metric">
                <span>Status</span>
                <strong style={{ fontSize: "1.25rem", color: "#8be0a4" }}>ACTIVE</strong>
              </div>
              <div className="pulse-metric">
                <span>This Week (Sample)</span>
                <strong>{sampleWeeklyTotal} / 5</strong>
              </div>
              <div className="pulse-metric">
                <span>Week Streak (Sample)</span>
                <strong>6 wks</strong>
              </div>
            </div>
            <p style={{ margin: ".65rem 0 0", fontSize: ".84rem", color: "var(--muted)" }}>
              Illustrative preview only. Sign in to load your live profile, QR pass, and attendance.
            </p>
          </TiltCard>
        </div>
      </section>

      <Reveal>
        <section className="wrap section" id="portals">
          <div className="record-heading">
            <div>
              <p className="eyebrow">ROLE-BASED ACCESS</p>
              <h2>Open Your Workspace</h2>
            </div>
            <span className="badge ok-badge inline-icon-row">
              <Lock size={12} aria-hidden="true" />
              <span>Auth Required for Live Data</span>
            </span>
          </div>
          <div className="grid-3" style={{ marginTop: "1.25rem" }}>
            {PORTAL_ROLES.map((item) => {
              const RoleIcon = item.Icon;
              return (
                <TiltCard className="card role-card" key={item.title}>
                  <div className="record-heading" style={{ marginBottom: ".6rem" }}>
                    <div className="icon-tile" style={{ marginBottom: 0 }}>
                      <RoleIcon size={20} aria-hidden="true" />
                    </div>
                    <span className="badge active">{item.badge}</span>
                  </div>
                  <h3>{item.title}</h3>
                  <p>{item.desc}</p>
                  <Link className="inline-icon-row" href={item.href}>
                    <span>{item.cta}</span>
                    <ChevronRight size={16} aria-hidden="true" />
                  </Link>
                </TiltCard>
              );
            })}
          </div>
        </section>
      </Reveal>

      <Reveal>
        <section className="wrap section" id="sample-preview">
          <div className="record-heading">
            <div>
              <p className="eyebrow">INTERACTIVE FEATURE PREVIEW</p>
              <h2>See What&apos;s Inside After Sign-In</h2>
            </div>
            <span className="badge warn-badge">Sample Data Only — Not Live Records</span>
          </div>
          <p style={{ maxWidth: "46rem" }}>
            The charts and QR pass below use static sample values to demonstrate portal features without exposing real
            member, attendance, or gym financial data.
          </p>

          <div className="command-grid" style={{ marginTop: "1.25rem" }}>
            <AttendanceChart heading="Sample 7-Day Activity" series={SAMPLE_ATTENDANCE} />
            <TiltCard className="card command-donut-card">
              <DonutGauge percent={80} label="Sample Weekly Goal" sublabel="4 / 5 days (demo)" />
            </TiltCard>
            <AreaLineChart
              heading="Sample Training Curve"
              subtitle="Illustrative 7-day trend"
              points={SAMPLE_ATTENDANCE.map((day) => ({
                label: day.weekday,
                value: day.count,
                hint: day.date_label,
              }))}
            />
          </div>
        </section>
      </Reveal>

      <Reveal>
        <section className="wrap section" id="qr-preview">
          <div className="grid" style={{ alignItems: "center", gap: "1.5rem" }}>
            <div>
              <p className="eyebrow">PORTAL HIGHLIGHTS</p>
              <h2>Built for Fast, Private Check-Ins</h2>
              <div className="zone-list" style={{ marginTop: "1rem" }}>
                {CORE_CAPABILITIES.map((cap) => {
                  const CapIcon = cap.Icon;
                  return (
                    <div className="card glass-card" style={{ padding: ".9rem 1rem" }} key={cap.title}>
                      <strong className="inline-icon-row">
                        <CapIcon size={16} color="var(--accent)" aria-hidden="true" />
                        <span>{cap.title}</span>
                      </strong>
                      <p style={{ margin: ".25rem 0 0", fontSize: ".9rem" }}>{cap.desc}</p>
                    </div>
                  );
                })}
              </div>
            </div>

            <SpotlightPhoneCard />
          </div>
        </section>
      </Reveal>

      <Reveal>
        <section className="wrap section">
          <div className="card glass-card" style={{ display: "flex", flexWrap: "wrap", alignItems: "center", justifyContent: "space-between", gap: "1rem" }}>
            <div>
              <p className="eyebrow" style={{ marginBottom: ".2rem" }}>LOOKING FOR CLUB INFO?</p>
              <h2 style={{ margin: 0, fontSize: "1.4rem" }}>Plans, Class Schedule, Coaches &amp; Gallery</h2>
              <p style={{ margin: ".35rem 0 0", fontSize: ".92rem" }}>
                Public gym details, pricing, photos, and testimonials live on our main website so this portal stays
                focused on member tracking and access control.
              </p>
            </div>
            <a className="button inline-icon-link" href={CLUB.mainSiteUrl} target="_blank" rel="noreferrer">
              <span>Visit teammusclefitness.com</span>
              <ExternalLink size={16} aria-hidden="true" />
            </a>
          </div>
        </section>
      </Reveal>
    </>
  );
}
