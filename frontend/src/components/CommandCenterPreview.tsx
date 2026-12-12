"use client";

import Link from "next/link";
import { AreaLineChart } from "@/components/AreaLineChart";
import { AttendanceChart, ChartDay } from "@/components/AttendanceChart";
import { DonutGauge } from "@/components/DonutGauge";
import { ArrowUpRight } from "@/components/Icons";
import { SkeletonCard } from "@/components/Skeleton";
import { TiltCard } from "@/components/TiltCard";
import { CLUB } from "@/lib/club";

export interface PeakBucket {
  slot: string;
  label: string;
  count: number;
}

export function CommandCenterPreview({
  loading,
  totalMembers,
  activeMembers,
  activeRate,
  totalVisits,
  sessionsThisWeek,
  classesCount,
  attendanceSeries,
  peakHours,
}: {
  loading: boolean;
  totalMembers: number;
  activeMembers: number;
  activeRate: number;
  totalVisits: number;
  sessionsThisWeek: number;
  classesCount: number;
  attendanceSeries: ChartDay[];
  peakHours: PeakBucket[];
}) {
  const peakMax = Math.max(1, ...peakHours.map((p) => p.count));

  return (
    <section className="wrap section" id="command-center">
      <div className="record-heading">
        <div>
          <p className="eyebrow">REAL-TIME CLUB TELEMETRY</p>
          <h2>Live Attendance, Peak Windows &amp; Capacity</h2>
        </div>
        <Link className="nav-link inline-icon-link" href="/member">
          <span>Open Member Portal</span>
          <ArrowUpRight size={16} aria-hidden="true" />
        </Link>
      </div>
      <p>
        Every check-in, class reservation, and membership status updates live from the club database. Zero static
        placeholders—what you see reflects actual club activity.
      </p>

      <div className="command-monitor">
        <div className="monitor-topbar">
          <div className="monitor-dots" aria-hidden="true">
            <span />
            <span />
            <span />
          </div>
          <strong>{CLUB.name} &bull; LIVE SYSTEM PULSE</strong>
          <span className="pulse-dot">Live DB</span>
        </div>

        {loading ? (
          <div className="stats-4" style={{ marginTop: ".5rem" }}>
            <SkeletonCard lines={1} />
            <SkeletonCard lines={1} />
            <SkeletonCard lines={1} />
            <SkeletonCard lines={1} />
          </div>
        ) : (
          <div className="stats-4" style={{ marginTop: ".5rem" }}>
            <div className="command-kpi">
              <span>Active Members</span>
              <strong>{activeMembers}</strong>
            </div>
            <div className="command-kpi">
              <span>Sessions This Week</span>
              <strong>{sessionsThisWeek}</strong>
            </div>
            <div className="command-kpi">
              <span>All-Time Check-Ins</span>
              <strong>{totalVisits}</strong>
            </div>
            <div className="command-kpi">
              <span>Active Class Batches</span>
              <strong style={{ color: "var(--accent)" }}>{classesCount}</strong>
            </div>
          </div>
        )}

        <div className="command-grid">
          {attendanceSeries.length ? (
            <AttendanceChart heading="7-Day Club Check-Ins" series={attendanceSeries} />
          ) : (
            <SkeletonCard lines={3} />
          )}

          <TiltCard className="card command-donut-card">
            <DonutGauge
              percent={activeRate}
              label="Active Membership Rate"
              sublabel={totalMembers > 0 ? `${activeMembers}/${totalMembers} active` : "Ready for sign-ups"}
            />
          </TiltCard>

          {attendanceSeries.length ? (
            <AreaLineChart
              heading="Weekly Attendance Trend"
              subtitle="Live 7-day check-in curve"
              points={attendanceSeries.map((day) => ({
                label: day.weekday,
                value: day.count,
                hint: day.date_label,
              }))}
            />
          ) : (
            <SkeletonCard lines={3} />
          )}
        </div>

        {peakHours.length ? (
          <div className="card" style={{ background: "#120d0f", marginTop: "1rem" }}>
            <div className="record-heading">
              <h3 style={{ fontSize: "1.05rem" }}>Peak Training Windows</h3>
              <span style={{ fontSize: ".82rem", color: "var(--muted)" }}>Historical check-in distribution</span>
            </div>
            <ul className="chart chart-5" aria-label="Peak attendance windows">
              {peakHours.map((bucket) => {
                const height = Math.max(2, Math.round((bucket.count / peakMax) * 64));
                return (
                  <li key={bucket.slot}>
                    <span>{bucket.count}</span>
                    <svg viewBox="0 0 24 66" aria-hidden="true">
                      <rect x="2" y={66 - height} width="20" height={height} rx="3" />
                    </svg>
                    <time>{bucket.label}</time>
                  </li>
                );
              })}
            </ul>
          </div>
        ) : null}

        <div className="pedestal-ring" style={{ marginTop: "1.25rem" }} />
      </div>
    </section>
  );
}
