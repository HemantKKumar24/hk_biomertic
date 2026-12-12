"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { ArrowUpRight, CalendarDays, Clock, Users } from "@/components/Icons";
import { Reveal } from "@/components/Reveal";
import { SkeletonCard } from "@/components/Skeleton";
import { TiltCard } from "@/components/TiltCard";
import { apiFetch } from "@/lib/api";

interface GymClassItem {
  id: number;
  title: string;
  coach: string;
  day_of_week: string;
  start_time: string;
  duration_min: number;
  capacity: number;
  level: string;
  booked_count: number;
  spots_left: number;
}

export default function ClassesPage() {
  const [sessionDate, setSessionDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [levelFilter, setLevelFilter] = useState("");
  const [classes, setClasses] = useState<GymClassItem[]>([]);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async (targetDate: string) => {
    setLoading(true);
    try {
      const res = await apiFetch<{ session_date: string; classes: GymClassItem[] }>(
        `/api/classes?session_date=${encodeURIComponent(targetDate)}`,
        { cache: "no-store" }
      );
      setClasses(res.classes);
    } catch {
      setClasses([]);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load(sessionDate);
  }, [load, sessionDate]);

  const levels = Array.from(new Set(classes.map((c) => c.level)));
  const filtered = classes.filter((c) => !levelFilter || c.level === levelFilter);

  return (
    <section className="wrap section info-page">
      <div className="banner-frame">
        <img src="/images/gym-16.jpeg" alt="Group training floor at TEAM MUSCLE FITNESS" />
        <div>
          <p className="eyebrow">COACHED SESSIONS</p>
          <h1 style={{ marginBottom: ".4rem" }}>Weekly Class Timetable</h1>
          <p style={{ margin: 0 }}>Pick a date to check live spot availability, then reserve your spot inside the Member Portal.</p>
        </div>
      </div>

      <div className="record-heading" style={{ marginTop: "1.25rem" }}>
        <div className="filters">
          <label>
            Session date
            <input
              type="date"
              value={sessionDate}
              min={new Date().toISOString().slice(0, 10)}
              onChange={(e) => setSessionDate(e.target.value)}
            />
          </label>
          <label>
            Level
            <select value={levelFilter} onChange={(e) => setLevelFilter(e.target.value)}>
              <option value="">All levels</option>
              {levels.map((lvl) => (
                <option key={lvl} value={lvl}>
                  {lvl}
                </option>
              ))}
            </select>
          </label>
        </div>
        <Link className="button inline-icon-link" href="/member">
          <CalendarDays size={16} aria-hidden="true" />
          <span>Book a spot in Member Portal</span>
          <ArrowUpRight size={15} aria-hidden="true" />
        </Link>
      </div>

      {loading ? (
        <div className="grid-3" style={{ marginTop: "1.5rem" }}>
          <SkeletonCard lines={3} />
          <SkeletonCard lines={3} />
          <SkeletonCard lines={3} />
        </div>
      ) : (
        <Reveal>
          <div className="grid-3" style={{ marginTop: "1.5rem" }}>
            {filtered.map((cls) => {
              const pct = Math.min(100, Math.round((cls.booked_count / Math.max(1, cls.capacity)) * 100));
              return (
                <TiltCard className="card" key={cls.id}>
                  <div className="record-heading">
                    <span className="badge feature-badge" style={{ marginBottom: 0 }}>
                      {cls.level}
                    </span>
                    <span className={`badge ${cls.spots_left > 3 ? "ok-badge" : "warn-badge"}`}>
                      {cls.spots_left} spots left
                    </span>
                  </div>
                  <h2 style={{ marginTop: ".85rem" }}>{cls.title}</h2>
                  <p className="inline-icon-row" style={{ marginTop: ".5rem" }}>
                    <Clock size={14} color="var(--accent)" aria-hidden="true" />
                    <span>
                      <strong>{cls.day_of_week}</strong> &middot; {cls.start_time} ({cls.duration_min} min)
                    </span>
                  </p>
                  <p className="inline-icon-row" style={{ marginTop: ".25rem" }}>
                    <Users size={14} color="var(--accent)" aria-hidden="true" />
                    <span>Led by {cls.coach}</span>
                  </p>
                  <div className="pulse-bar-track" aria-label={`${cls.booked_count} of ${cls.capacity} spots booked`}>
                    <div className="pulse-bar-fill" style={{ width: `${pct}%` }} />
                  </div>
                  <p style={{ fontSize: ".85rem", marginTop: ".5rem" }}>
                    {cls.booked_count} / {cls.capacity} booked for {sessionDate}
                  </p>
                </TiltCard>
              );
            })}
          </div>
        </Reveal>
      )}
    </section>
  );
}
