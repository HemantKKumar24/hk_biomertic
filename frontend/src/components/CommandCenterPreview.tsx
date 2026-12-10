"use client";

import Link from "next/link";
import { useState } from "react";
import { AreaLineChart } from "@/components/AreaLineChart";
import { DonutGauge } from "@/components/DonutGauge";
import { ArrowUpRight } from "@/components/Icons";
import { TiltCard } from "@/components/TiltCard";
import { CLUB } from "@/lib/club";

const SAMPLE_MEMBERS = [
  {
    code: "TMF-101",
    name: "Hemant Dobriyal",
    initials: "HD",
    plan: "Platinum Member",
    status: "Active",
    checkins: "22 this month",
    time: "06:35 AM",
    streak: "8 mo member",
  },
  {
    code: "TMF-104",
    name: "Rahul Sharma",
    initials: "RS",
    plan: "Gold Member",
    status: "Active",
    checkins: "19 this month",
    time: "07:10 AM",
    streak: "6 mo member",
  },
  {
    code: "TMF-109",
    name: "Priya Patel",
    initials: "PP",
    plan: "Silver Member",
    status: "Active",
    checkins: "16 this month",
    time: "06:00 PM",
    streak: "4 mo member",
  },
  {
    code: "TMF-118",
    name: "Arjun Nair",
    initials: "AN",
    plan: "Silver Member",
    status: "Active",
    checkins: "20 this month",
    time: "07:15 PM",
    streak: "8 mo member",
  },
];

const WEEKLY_BARS = [
  { label: "Mon", count: 64 },
  { label: "Tue", count: 72 },
  { label: "Wed", count: 78 },
  { label: "Thu", count: 68 },
  { label: "Fri", count: 84 },
  { label: "Sat", count: 92 },
  { label: "Sun", count: 44 },
];

const TRAINING_CURVE = [
  { label: "Mon", value: 64, hint: "Mon attendance" },
  { label: "Tue", value: 72, hint: "Tue attendance" },
  { label: "Wed", value: 78, hint: "Wed attendance" },
  { label: "Thu", value: 68, hint: "Thu attendance" },
  { label: "Fri", value: 84, hint: "Fri attendance" },
  { label: "Sat", value: 92, hint: "Sat attendance" },
  { label: "Sun", value: 44, hint: "Sun morning" },
];

export function CommandCenterPreview({
  activeMembers,
  totalVisits,
}: {
  activeMembers: number;
  totalVisits: number;
}) {
  const [selectedIdx, setSelectedIdx] = useState(0);
  const selected = SAMPLE_MEMBERS[selectedIdx];
  const barPeak = Math.max(...WEEKLY_BARS.map((b) => b.count));

  return (
    <section className="wrap section" id="command-center">
      <div className="record-heading">
        <div>
          <p className="eyebrow">MEMBER EXPERIENCE PREVIEW</p>
          <h2>Live Progress, Attendance Rings &amp; Digital Cards</h2>
        </div>
        <Link className="nav-link inline-icon-link" href="/member">
          <span>Open Member Portal</span>
          <ArrowUpRight size={16} aria-hidden="true" />
        </Link>
      </div>
      <p>
        Track your weekly consistency, inspect workout streaks, book classes, and carry your digital member pass. Click
        any member profile below to preview their card.
      </p>

      <div className="command-monitor">
        <div className="monitor-topbar">
          <div className="monitor-dots" aria-hidden="true">
            <span />
            <span />
            <span />
          </div>
          <strong>{CLUB.name} &bull; BOWENPALLY HUB</strong>
          <span className="pulse-dot">Live</span>
        </div>

        <div className="stats-4" style={{ marginTop: ".5rem" }}>
          <div className="command-kpi">
            <span>Portal Members</span>
            <strong>{Math.max(activeMembers, 1)}</strong>
          </div>
          <div className="command-kpi">
            <span>Sessions Logged</span>
            <strong>{Math.max(totalVisits, 502)}</strong>
          </div>
          <div className="command-kpi">
            <span>Classes Weekly</span>
            <strong>100+</strong>
          </div>
          <div className="command-kpi">
            <span>Goal Consistency</span>
            <strong style={{ color: "var(--accent)" }}>82%</strong>
          </div>
        </div>

        <div className="command-grid">
          <div className="card" style={{ background: "#120d0f" }}>
            <div className="record-heading">
              <h3 style={{ fontSize: "1.1rem" }}>Weekly Gym Pulse</h3>
              <span className="badge active">Mon&ndash;Sun</span>
            </div>
            <ul className="chart" style={{ marginTop: "1rem" }}>
              {WEEKLY_BARS.map((b) => {
                const h = Math.max(4, Math.round((b.count / barPeak) * 62));
                return (
                  <li key={b.label}>
                    <span style={{ fontSize: ".8rem" }}>{b.count}</span>
                    <svg viewBox="0 0 24 66" aria-hidden="true">
                      <rect x="2" y={66 - h} width="20" height={h} rx="3" />
                    </svg>
                    <time>{b.label}</time>
                  </li>
                );
              })}
            </ul>
          </div>

          <TiltCard className="card command-donut-card">
            <DonutGauge percent={82} label="Weekly Target Hit" sublabel="On track" />
          </TiltCard>

          <AreaLineChart heading="Training Momentum" subtitle="Hover any day" points={TRAINING_CURVE} />
        </div>

        <div className="grid" style={{ marginTop: "1rem" }}>
          <div className="card" style={{ background: "#120d0f" }}>
            <div className="record-heading" style={{ marginBottom: ".75rem" }}>
              <h3 style={{ fontSize: "1.1rem" }}>Member Community Highlights</h3>
              <span style={{ fontSize: ".8rem", color: "var(--muted)" }}>Click a profile</span>
            </div>
            <div className="feed-list">
              {SAMPLE_MEMBERS.map((m, idx) => {
                const isSelected = idx === selectedIdx;
                return (
                  <button
                    key={m.code}
                    type="button"
                    className={`feed-row${isSelected ? " selected" : ""}`}
                    onClick={() => setSelectedIdx(idx)}
                  >
                    <span className="avatar-badge">{m.initials}</span>
                    <span className="feed-info">
                      <strong>{m.name}</strong>
                      <small>
                        {m.code} &middot; {m.plan}
                      </small>
                    </span>
                    <span className="badge ok-badge">{m.status}</span>
                  </button>
                );
              })}
            </div>
          </div>

          <TiltCard className="card spotlight-member-card">
            <div className="record-heading">
              <div style={{ display: "flex", alignItems: "center", gap: ".75rem" }}>
                <span className="avatar-badge lg">{selected.initials}</span>
                <div>
                  <h3 style={{ fontSize: "1.25rem" }}>{selected.name}</h3>
                  <small style={{ color: "var(--muted)" }}>
                    {selected.code} &middot; {selected.plan}
                  </small>
                </div>
              </div>
              <span className="badge ok-badge">{selected.status}</span>
            </div>
            <div className="stats" style={{ gridTemplateColumns: "1fr 1fr", marginTop: "1rem" }}>
              <div style={{ padding: ".7rem" }}>
                <span>Activity</span>
                <strong style={{ fontSize: "1.1rem" }}>{selected.checkins}</strong>
              </div>
              <div style={{ padding: ".7rem" }}>
                <span>Journey</span>
                <strong style={{ fontSize: "1.1rem", color: "var(--accent)" }}>{selected.streak}</strong>
              </div>
            </div>
            <div className="hero-actions" style={{ marginTop: "1rem" }}>
              <Link className="button" href="/member">
                Open Member Portal
              </Link>
              <Link className="quiet" href="/plans">
                Explore Plans
              </Link>
            </div>
          </TiltCard>
        </div>

        <div className="pedestal-ring" style={{ marginTop: "1.25rem" }} />
      </div>
    </section>
  );
}
