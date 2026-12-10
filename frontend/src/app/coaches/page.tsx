import Link from "next/link";
import { ArrowUpRight, Award, CalendarDays, Flame, Trophy } from "@/components/Icons";
import { Reveal } from "@/components/Reveal";
import { TiltCard } from "@/components/TiltCard";

const CREDENTIALS = [
  "ACSM (American College of Sports Medicine)",
  "NSCA (National Strength and Conditioning Association)",
  "ACE (American Council on Exercise)",
  "Master Personal Trainer",
  "Diploma in Bodybuilding Specialist (London University)",
];

const SPECIALIZATIONS = [
  "Bodybuilding Transformation",
  "Strength Training & Powerlifting",
  "Clinical & Sports Nutrition",
  "CrossFit & HIIT",
  "Pain Management & Physiotherapy",
  "Women's Health & Wellbeing",
];

export default function CoachesPage() {
  return (
    <section className="wrap section info-page">
      <p className="eyebrow">MEET OUR EXPERT COACHES</p>
      <h1>World-Class Trainers Dedicated to Your Transformation</h1>

      <Reveal>
        <div className="grid" style={{ marginTop: "1.5rem", alignItems: "stretch" }}>
          <div className="coach-portrait">
            <img
              src="/images/coach-rahemath.jpeg"
              alt="Founder & Master Trainer Mohammed Rahemathkhan"
            />
            <div className="coach-caption">
              <span className="badge active inline-icon-row">
                <Trophy size={13} aria-hidden="true" />
                <span>Founder &amp; Master Trainer</span>
              </span>
              <h2 style={{ marginTop: ".45rem" }}>Mohammed Rahemathkhan</h2>
              <p style={{ margin: ".25rem 0 0", fontSize: ".9rem" }}>
                Master Personal Trainer &middot; Bodybuilding Specialist &middot; Certified Nutritionist
              </p>
            </div>
          </div>

          <TiltCard className="card role-card">
            <div className="stats" style={{ gridTemplateColumns: "repeat(3, 1fr)", marginTop: 0 }}>
              <div style={{ padding: ".75rem" }}>
                <span>Experience</span>
                <strong>23+ yrs</strong>
              </div>
              <div style={{ padding: ".75rem" }}>
                <span>Coached</span>
                <strong>2,500+</strong>
              </div>
              <div style={{ padding: ".75rem" }}>
                <span>Languages</span>
                <strong>4</strong>
              </div>
            </div>
            <p style={{ marginTop: "1.1rem" }}>
              With over 23 years of hands-on coaching experience, Mohammed Rahemathkhan crafts science-based strength,
              transformation, and clinical nutrition programs for in-person members in Hyderabad and online clients
              across the USA, Australia, Sweden, and Germany.
            </p>
            <p>
              <strong>Languages:</strong> English, Hindi, Telugu, Urdu
            </p>
            <div className="hero-actions" style={{ marginTop: "1rem" }}>
              <Link className="button inline-icon-link" href="/demo">
                <CalendarDays size={16} aria-hidden="true" />
                <span>Book a trial session</span>
              </Link>
              <Link className="quiet inline-icon-link" href="/classes">
                <span>View class timetable</span>
                <ArrowUpRight size={15} aria-hidden="true" />
              </Link>
            </div>
          </TiltCard>
        </div>
      </Reveal>

      <Reveal>
        <div className="grid" style={{ marginTop: "1.25rem" }}>
          <section className="card">
            <h2 className="icon-heading">
              <Award size={20} color="var(--accent)" aria-hidden="true" />
              <span>Certifications &amp; Credentials</span>
            </h2>
            <ul style={{ paddingLeft: "1.2rem", color: "var(--muted)", display: "grid", gap: ".45rem", marginTop: ".85rem" }}>
              {CREDENTIALS.map((c) => (
                <li key={c}>{c}</li>
              ))}
            </ul>
          </section>
          <section className="card">
            <h2 className="icon-heading">
              <Flame size={20} color="var(--accent)" aria-hidden="true" />
              <span>Specializations &amp; Programs</span>
            </h2>
            <ul style={{ paddingLeft: "1.2rem", color: "var(--muted)", display: "grid", gap: ".45rem", marginTop: ".85rem" }}>
              {SPECIALIZATIONS.map((s) => (
                <li key={s}>{s}</li>
              ))}
            </ul>
          </section>
        </div>
      </Reveal>
    </section>
  );
}
