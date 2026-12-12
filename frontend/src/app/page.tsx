"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { AnimatedCounter } from "@/components/AnimatedCounter";
import { CommandCenterPreview } from "@/components/CommandCenterPreview";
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
import { SpotlightPhoneCard } from "@/components/SpotlightPhoneCard";
import { StrengthCalculator } from "@/components/StrengthCalculator";
import { TiltCard } from "@/components/TiltCard";
import { apiFetch } from "@/lib/api";
import { CLUB, DEVELOPER, TMF_PLANS } from "@/lib/club";

interface PublicOverview {
  gym_name: string;
  whatsapp: string;
  stats: {
    active_members: number;
    total_visits: number;
    sessions_this_week: number;
    classes_count: number;
  };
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
  plans?: Array<{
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
  const [heroIdx, setHeroIdx] = useState(0);

  useEffect(() => {
    apiFetch<PublicOverview>("/api/public/overview", { cache: "no-store" })
      .then(setOverview)
      .catch(() => {});
  }, []);

  useEffect(() => {
    const timer = window.setInterval(() => {
      setHeroIdx((prev) => (prev + 1) % HERO_SLIDES.length);
    }, 5500);
    return () => window.clearInterval(timer);
  }, []);

  const whatsapp = overview?.whatsapp || CLUB.whatsappDigits;
  const whatsappValid = /^[1-9][0-9]{7,14}$/.test(whatsapp);
  const stats = overview?.stats || { active_members: 1, total_visits: 12, sessions_this_week: 4, classes_count: 4 };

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
              {overview?.gym_name || CLUB.name} &bull; {CLUB.portalSubdomain}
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
              <span className="pulse-dot">Bowenpally Open</span>
            </div>
            <div className="pulse-metrics">
              <div className="pulse-metric">
                <span>Active Members</span>
                <AnimatedCounter target={5000} suffix="+" />
              </div>
              <div className="pulse-metric">
                <span>Expert Trainers</span>
                <AnimatedCounter target={50} suffix="+" />
              </div>
              <div className="pulse-metric">
                <span>Years Experience</span>
                <AnimatedCounter target={15} suffix="+" />
              </div>
              <div className="pulse-metric">
                <span>Classes Weekly</span>
                <AnimatedCounter target={100} suffix="+" />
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

      <section className="metrics-band" aria-label="Club statistics">
        <div className="wrap metrics-grid">
          <div className="metric-box">
            <AnimatedCounter target={5000} suffix="+" />
            <span>Active community members</span>
          </div>
          <div className="metric-box">
            <AnimatedCounter target={50} suffix="+" />
            <span>Certified trainers &amp; coaches</span>
          </div>
          <div className="metric-box">
            <AnimatedCounter target={15} suffix="+" />
            <span>Years transforming lives</span>
          </div>
          <div className="metric-box">
            <AnimatedCounter target={100} suffix="+" />
            <span>Classes &amp; coaching blocks weekly</span>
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
        <CommandCenterPreview activeMembers={stats.active_members} totalVisits={stats.total_visits} />
      </Reveal>

      <Reveal>
        <section className="wrap section" id="smart-entry">
          <div className="grid" style={{ alignItems: "center", gap: "1.5rem" }}>
            <div>
              <p className="eyebrow">SMART ENTRY &amp; DIGITAL PASS</p>
              <h2>Tap, Scan &amp; Walk Straight to the Gym Floor</h2>
              <p>
                Every {CLUB.name} member carries a live HMAC-signed QR access pass inside their Member Portal—automatically
                synced with their plan, renewal dates, and weekly training streaks.
              </p>
              <div className="zone-list" style={{ marginTop: "1rem" }}>
                <div className="card" style={{ padding: ".9rem 1rem" }}>
                  <strong className="inline-icon-row">
                    <HeartPulse size={16} color="var(--accent)" aria-hidden="true" />
                    <span>1. Tap the spotlight pass</span>
                  </strong>
                  <p style={{ margin: ".25rem 0 0", fontSize: ".9rem" }}>
                    Try tapping the glowing scanner ring on the right to preview instant mobile check-in.
                  </p>
                </div>
                <div className="card" style={{ padding: ".9rem 1rem" }}>
                  <strong className="inline-icon-row">
                    <Dumbbell size={16} color="var(--accent)" aria-hidden="true" />
                    <span>2. Personalized Training &amp; Nutrition</span>
                  </strong>
                  <p style={{ margin: ".25rem 0 0", fontSize: ".9rem" }}>
                    Combine Personal Training, Group Classes, Nutrition Plans, and Health Assessments in one place.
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

            <SpotlightPhoneCard code="TMF-101" memberName="Hemant Dobriyal" plan="Platinum Member" />
          </div>
        </section>
      </Reveal>

      <Reveal>
        <InteractiveShowcase />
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
          <div className="grid-4">
            {(overview?.plans && overview.plans.length
              ? overview.plans
              : TMF_PLANS.map((p) => ({
                  slug: p.name.toLowerCase(),
                  name: p.name,
                  description: p.description,
                  price: p.monthly,
                  billing_period: "monthly",
                  duration_days: 30,
                  popular: p.popular,
                }))
            ).map((plan) => (
              <TiltCard className={`card${plan.popular ? " role-card" : ""}`} key={plan.slug}>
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
          <div className="grid-4">
            {(overview?.classes || []).slice(0, 4).map((cls) => (
              <TiltCard className="card" key={cls.id}>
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
                Start with a 3-day free trial or request a Basic, Silver, Gold, or Platinum membership in Bowenpally.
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
                Sign in to view your QR pass, complete your profile, log workouts, and book group classes.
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
          <summary>Who developed this website?</summary>
          <p>
            Engineered by <strong>{DEVELOPER.name}</strong> ({DEVELOPER.role}, {DEVELOPER.location}).{" "}
            <Link href="/about#developer">View developer info &amp; contact</Link>.
          </p>
        </details>
      </section>
    </>
  );
}
