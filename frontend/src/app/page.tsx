"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { AnimatedCounter } from "@/components/AnimatedCounter";
import { ChartDay } from "@/components/AttendanceChart";
import { CommandCenterPreview, PeakBucket } from "@/components/CommandCenterPreview";
import { DualMarquee } from "@/components/DualMarquee";
import { HeroRotator } from "@/components/HeroRotator";
import { HexTunnelBackdrop } from "@/components/HexTunnelStage";
import {
  Activity,
  ArrowUpRight,
  CalendarDays,
  ChevronRight,
  Dumbbell,
  Flame,
  HeartPulse,
  Icon,
  MessageCircle,
  Sparkles,
  UserCheck,
  Utensils,
} from "@/components/Icons";
import { InteractiveShowcase } from "@/components/InteractiveShowcase";
import { Reveal } from "@/components/Reveal";
import { SkeletonCard, SkeletonLine } from "@/components/Skeleton";
import { SpotlightPhoneCard } from "@/components/SpotlightPhoneCard";
import { StrengthCalculator } from "@/components/StrengthCalculator";
import { TiltCard } from "@/components/TiltCard";
import { apiFetch } from "@/lib/api";
import { CLUB, DEVELOPER } from "@/lib/club";

interface PublicOverview {
  gym_name: string;
  whatsapp: string;
  stats: {
    total_members: number;
    active_members: number;
    active_rate: number;
    total_visits: number;
    sessions_this_week: number;
    classes_count: number;
    plans_count: number;
  };
  attendance_series: ChartDay[];
  peak_hours: PeakBucket[];
  classes: Array<{
    id: number;
    title: string;
    coach: string;
    day_of_week: string;
    start_time: string;
    duration_min: number;
    capacity: number;
    level: string;
    upcoming_bookings: number;
  }>;
  plans: Array<{
    slug: string;
    name: string;
    description: string;
    price: number;
    billing_period: string;
    duration_days: number;
    popular: boolean;
  }>;
}

const HERO_SLIDES = ["/images/hero-1.png", "/images/hero-2.png", "/images/hero-3.png"];

const CLUB_SPACES = [
  {
    title: "Personal Training",
    tag: "1-on-1 Coaching",
    desc: "Dedicated coaches guiding form, progression, and transformations.",
    img: "/images/gym-11.jpeg",
    Icon: Dumbbell,
  },
  {
    title: "Group Classes & HIIT",
    tag: "Daily Batches",
    desc: "Morning cardio, strength blocks, yoga, and metabolic conditioning.",
    img: "/images/gym-16.jpeg",
    Icon: Flame,
  },
  {
    title: "Pro Strength Floor",
    tag: "Bowenpally Hub",
    desc: "Heavy racks, calibrated plates, turf, and modern machines.",
    img: "/images/gym-18.jpeg",
    Icon: Activity,
  },
  {
    title: "Nutrition & Assessment",
    tag: "Holistic Results",
    desc: "Custom meal plans paired with regular body composition checkups.",
    img: "/images/gym-20.jpeg",
    Icon: Utensils,
  },
];

export default function HomePage() {
  const [overview, setOverview] = useState<PublicOverview | null>(null);
  const [loading, setLoading] = useState(true);
  const [heroIdx, setHeroIdx] = useState(0);

  useEffect(() => {
    apiFetch<PublicOverview>("/api/public/overview", { cache: "no-store" })
      .then(setOverview)
      .catch(() => setOverview(null))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    const timer = window.setInterval(() => {
      setHeroIdx((prev) => (prev + 1) % HERO_SLIDES.length);
    }, 5500);
    return () => window.clearInterval(timer);
  }, []);

  const whatsapp = overview?.whatsapp || CLUB.whatsappDigits;
  const whatsappValid = /^[1-9][0-9]{7,14}$/.test(whatsapp);
  const stats = overview?.stats || {
    total_members: 0,
    active_members: 0,
    active_rate: 0,
    total_visits: 0,
    sessions_this_week: 0,
    classes_count: 0,
    plans_count: 0,
  };

  return (
    <>
      <section className="hero">
        {HERO_SLIDES.map((src, idx) => (
          <div
            key={src}
            className={`hero-bg-layer${idx === heroIdx ? " is-active" : ""}`}
            style={{ backgroundImage: `url("${src}")` }}
            aria-hidden="true"
          />
        ))}
        <div className="hero-scrim" aria-hidden="true" />
        <div className="hero-glow" aria-hidden="true" />

        <div className="wrap hero-split">
          <div className="hero-copy">
            <p className="eyebrow hero-label">
              <Icon name="bolt" />
              {overview?.gym_name || CLUB.name} &bull; Bowenpally, Hyderabad
            </p>
            <h1>
              Transform.
              <br />
              <HeroRotator />
            </h1>
            <p>{CLUB.subtitle}</p>
            <div className="hero-actions">
              <Link className="button inline-icon-link" href="/plans">
                <Sparkles size={17} aria-hidden="true" />
                <span>Explore Membership Plans</span>
              </Link>
              <Link className="nav-link inline-icon-link" href="/demo">
                <CalendarDays size={16} aria-hidden="true" />
                <span>Book a 3-Day Free Trial</span>
              </Link>
              {whatsappValid ? (
                <a
                  className="nav-link inline-icon-link"
                  href={`https://wa.me/${whatsapp}`}
                  target="_blank"
                  rel="noreferrer"
                >
                  <MessageCircle size={16} aria-hidden="true" />
                  <span>WhatsApp Desk</span>
                </a>
              ) : null}
            </div>
          </div>

          <TiltCard className="hero-pulse">
            <HexTunnelBackdrop />
            <div className="pulse-header">
              <strong>Live Club Pulse</strong>
              <span className="pulse-dot">Live Sync</span>
            </div>
            <div className="pulse-metrics">
              <div className="pulse-metric">
                <span>Active Members</span>
                {loading ? <SkeletonLine width="4rem" height="1.5rem" /> : <AnimatedCounter target={stats.active_members} />}
              </div>
              <div className="pulse-metric">
                <span>Visits This Week</span>
                {loading ? <SkeletonLine width="4rem" height="1.5rem" /> : <AnimatedCounter target={stats.sessions_this_week} />}
              </div>
              <div className="pulse-metric">
                <span>Active Plans</span>
                {loading ? <SkeletonLine width="4rem" height="1.5rem" /> : <AnimatedCounter target={stats.plans_count} />}
              </div>
              <div className="pulse-metric">
                <span>Coached Classes</span>
                {loading ? <SkeletonLine width="4rem" height="1.5rem" /> : <AnimatedCounter target={stats.classes_count} />}
              </div>
            </div>
            <div className="hero-actions">
              <Link className="quiet inline-icon-link" href="/member">
                <UserCheck size={15} aria-hidden="true" />
                <span>Member sign-in</span>
                <ChevronRight size={15} aria-hidden="true" />
              </Link>
              <Link className="quiet inline-icon-link" href="/classes">
                <CalendarDays size={15} aria-hidden="true" />
                <span>View schedule</span>
                <ChevronRight size={15} aria-hidden="true" />
              </Link>
            </div>
          </TiltCard>
        </div>
      </section>

      <section className="metrics-band" aria-label="Live club statistics">
        <div className="wrap metrics-grid">
          <div className="metric-box">
            {loading ? <SkeletonLine width="5rem" height="2.2rem" /> : <AnimatedCounter target={stats.active_members} />}
            <span>Active memberships</span>
          </div>
          <div className="metric-box">
            {loading ? <SkeletonLine width="5rem" height="2.2rem" /> : <AnimatedCounter target={stats.total_visits} />}
            <span>Total check-ins recorded</span>
          </div>
          <div className="metric-box">
            {loading ? <SkeletonLine width="5rem" height="2.2rem" /> : <AnimatedCounter target={stats.classes_count} />}
            <span>Active group classes</span>
          </div>
          <div className="metric-box">
            {loading ? <SkeletonLine width="5rem" height="2.2rem" /> : <AnimatedCounter target={stats.active_rate} suffix="%" />}
            <span>Membership active rate</span>
          </div>
        </div>
      </section>

      <Reveal>
        <section className="wrap section" id="facilities">
          <div className="record-heading">
            <div>
              <p className="eyebrow">TRAINING ZONES &amp; SERVICES</p>
              <h2>Inside {CLUB.name}</h2>
            </div>
            <Link className="nav-link inline-icon-link" href="/coaches">
              <span>Meet our coaches</span>
              <ArrowUpRight size={16} aria-hidden="true" />
            </Link>
          </div>
          <div className="grid-4">
            {CLUB_SPACES.map((item) => {
              const SpaceIcon = item.Icon;
              return (
                <article className="photo-card" key={item.title}>
                  <img src={item.img} alt={item.title} />
                  <div className="photo-card-body">
                    <span className="badge active inline-icon-row">
                      <SpaceIcon size={13} aria-hidden="true" />
                      <span>{item.tag}</span>
                    </span>
                    <h3>{item.title}</h3>
                    <p>{item.desc}</p>
                  </div>
                </article>
              );
            })}
          </div>
        </section>
      </Reveal>

      <Reveal>
        <CommandCenterPreview
          loading={loading}
          totalMembers={stats.total_members}
          activeMembers={stats.active_members}
          activeRate={stats.active_rate}
          totalVisits={stats.total_visits}
          sessionsThisWeek={stats.sessions_this_week}
          classesCount={stats.classes_count}
          attendanceSeries={overview?.attendance_series || []}
          peakHours={overview?.peak_hours || []}
        />
      </Reveal>

      <section className="ambient-gym-band">
        <div className="ambient-gym-bg" aria-hidden="true" />
        <Reveal>
          <section className="wrap section" id="smart-entry">
            <div className="grid" style={{ alignItems: "center", gap: "1.5rem" }}>
              <div>
                <p className="eyebrow">SMART ENTRY &amp; PERSISTED QR PASS</p>
                <h2>One Unique Pass, Persisted Across Every Session</h2>
                <p>
                  When a {CLUB.name} member signs in for the first time, the backend issues and persists a unique
                  HMAC-signed QR credential. It never changes on refresh or across devices—and only rotates when you or
                  staff explicitly regenerate it.
                </p>
                <div className="zone-list" style={{ marginTop: "1rem" }}>
                  <div className="card glass-card" style={{ padding: ".9rem 1rem" }}>
                    <strong className="inline-icon-row">
                      <HeartPulse size={16} color="var(--accent)" aria-hidden="true" />
                      <span>1. Sample Preview vs Live Member Pass</span>
                    </strong>
                    <p style={{ margin: ".25rem 0 0", fontSize: ".9rem" }}>
                      Tap the preview ring on the right to inspect the sample QR format before signing in to claim your
                      own persisted pass.
                    </p>
                  </div>
                  <div className="card glass-card" style={{ padding: ".9rem 1rem" }}>
                    <strong className="inline-icon-row">
                      <Dumbbell size={16} color="var(--accent)" aria-hidden="true" />
                      <span>2. Personalized Training &amp; Nutrition</span>
                    </strong>
                    <p style={{ margin: ".25rem 0 0", fontSize: ".9rem" }}>
                      Combine Personal Training, Group Classes, Workout Logging, and Weekly Goals in one unified
                      workspace.
                    </p>
                  </div>
                </div>
                <div className="hero-actions" style={{ marginTop: "1.25rem" }}>
                  <Link className="button inline-icon-link" href="/member">
                    <UserCheck size={16} aria-hidden="true" />
                    <span>Open Member Portal</span>
                  </Link>
                  <Link className="quiet inline-icon-link" href="/coaches">
                    <span>Meet Master Trainer Rahemathkhan</span>
                    <ChevronRight size={15} aria-hidden="true" />
                  </Link>
                </div>
              </div>

              <SpotlightPhoneCard />
            </div>
          </section>
        </Reveal>
      </section>

      <Reveal>
        <InteractiveShowcase
          classes={overview?.classes || []}
          sessionsThisWeek={stats.sessions_this_week}
          totalVisits={stats.total_visits}
        />
      </Reveal>

      <Reveal>
        <StrengthCalculator />
      </Reveal>

      <Reveal>
        <section className="wrap section" id="plans-preview">
          <div className="record-heading">
            <div>
              <p className="eyebrow">MEMBERSHIP PLANS</p>
              <h2>Plans That Match Your Goals</h2>
            </div>
            <Link className="nav-link inline-icon-link" href="/plans">
              <span>Compare all plans</span>
              <ArrowUpRight size={16} aria-hidden="true" />
            </Link>
          </div>
          {loading ? (
            <div className="grid-4">
              <SkeletonCard lines={3} />
              <SkeletonCard lines={3} />
              <SkeletonCard lines={3} />
              <SkeletonCard lines={3} />
            </div>
          ) : overview?.plans?.length ? (
            <div className="grid-4">
              {overview.plans.map((plan) => (
                <TiltCard className={`card glass-card${plan.popular ? " role-card" : ""}`} key={plan.slug}>
                  <div className="record-heading">
                    <h3>{plan.name}</h3>
                    {plan.popular ? <span className="badge active">Popular</span> : null}
                  </div>
                  <p style={{ margin: ".5rem 0" }}>
                    <strong style={{ fontSize: "1.55rem", color: "var(--text)" }}>
                      &#8377;{plan.price.toLocaleString("en-IN")}
                    </strong>{" "}
                    <small>/ {plan.billing_period}</small>
                  </p>
                  <p style={{ fontSize: ".88rem" }}>{plan.description}</p>
                  <Link className="inline-icon-row" href={`/signup?plan=${encodeURIComponent(plan.name)}`}>
                    <span>Get started</span>
                    <ChevronRight size={15} aria-hidden="true" />
                  </Link>
                </TiltCard>
              ))}
            </div>
          ) : (
            <p style={{ marginTop: "1rem" }}>Published plans will appear here automatically from the catalog.</p>
          )}
        </section>
      </Reveal>

      <Reveal>
        <section className="wrap section" id="classes-preview">
          <div className="record-heading">
            <div>
              <p className="eyebrow">CLASS SCHEDULE</p>
              <h2>Coached Classes &amp; Daily Batches</h2>
            </div>
            <Link className="nav-link inline-icon-link" href="/classes">
              <span>See full timetable</span>
              <ArrowUpRight size={16} aria-hidden="true" />
            </Link>
          </div>
          {loading ? (
            <div className="grid-4">
              <SkeletonCard lines={2} />
              <SkeletonCard lines={2} />
              <SkeletonCard lines={2} />
              <SkeletonCard lines={2} />
            </div>
          ) : (
            <div className="grid-4">
              {(overview?.classes || []).slice(0, 4).map((cls) => (
                <TiltCard className="card glass-card" key={cls.id}>
                  <span className="badge feature-badge">{cls.level}</span>
                  <h3>{cls.title}</h3>
                  <p>
                    {cls.day_of_week} &middot; {cls.start_time} ({cls.duration_min} min)
                    <br />
                    {cls.coach} &middot; {cls.capacity} spots
                  </p>
                  <Link className="inline-icon-row" href="/classes">
                    <span>Check availability</span>
                    <ChevronRight size={15} aria-hidden="true" />
                  </Link>
                </TiltCard>
              ))}
            </div>
          )}
        </section>
      </Reveal>

      <DualMarquee />

      <Reveal>
        <section className="wrap section">
          <p className="eyebrow">YOUR JOURNEY</p>
          <h2>Ready to Transform at {CLUB.name}?</h2>
          <div className="grid">
            <TiltCard className="card role-card">
              <div className="icon-tile">
                <Icon name="calendar" />
              </div>
              <h3>New to the club?</h3>
              <p>
                Start with a 3-day free trial or request a membership plan in Bowenpally.
              </p>
              <Link className="inline-icon-row" href="/signup">
                <span>Request membership</span>
                <ChevronRight size={16} aria-hidden="true" />
              </Link>
            </TiltCard>
            <TiltCard className="card role-card">
              <div className="icon-tile">
                <Icon name="dumbbell" />
              </div>
              <h3>Already a member?</h3>
              <p>
                Sign in to claim your persisted QR pass, complete your profile, log workouts, and book group classes.
              </p>
              <Link className="inline-icon-row" href="/member">
                <span>Open the member portal</span>
                <ChevronRight size={16} aria-hidden="true" />
              </Link>
            </TiltCard>
          </div>
        </section>
      </Reveal>

      <section className="wrap section questions">
        <p className="eyebrow">FAQ</p>
        <h2>Before your first visit</h2>
        <details>
          <summary>What are your operating hours?</summary>
          <p>
            {CLUB.hours.weekdays} &middot; {CLUB.hours.sunday}.
          </p>
        </details>
        <details>
          <summary>Where is TEAM MUSCLE FITNESS located?</summary>
          <p>
            {CLUB.address}.{" "}
            <a href={CLUB.mapsUrl} target="_blank" rel="noreferrer">
              Open in Google Maps
            </a>
            .
          </p>
        </details>
        <details>
          <summary>Do you offer a free trial and personal training?</summary>
          <p>
            Yes! You can book a 3-day trial or connect with our certified trainers including Master Trainer Mohammed
            Rahemathkhan.
          </p>
        </details>
        <details>
          <summary>Who developed this platform?</summary>
          <p>
            Engineered by <strong>{DEVELOPER.name}</strong> ({DEVELOPER.role}, {DEVELOPER.location}).{" "}
            <Link href="/about#developer">View developer info &amp; contact</Link>.
          </p>
        </details>
      </section>
    </>
  );
}
