import Link from "next/link";
import { ArrowUpRight, Clock, Code2, Mail, MapPin, Phone, Users } from "@/components/Icons";
import { Reveal } from "@/components/Reveal";
import { TiltCard } from "@/components/TiltCard";
import { CLUB, DEVELOPER } from "@/lib/club";

export default function AboutPage() {
  return (
    <section className="wrap section info-page policy">
      <div className="banner-frame" style={{ marginBottom: "1.5rem" }}>
        <img src="/images/gym-18.jpeg" alt="Strength training floor at TEAM MUSCLE FITNESS" />
        <div>
          <p className="eyebrow">BOWENPALLY, HYDERABAD</p>
          <h1 style={{ marginBottom: ".35rem" }}>About {CLUB.name}</h1>
          <p style={{ margin: 0 }}>{CLUB.tagline}</p>
        </div>
      </div>

      <Reveal>
        <p>
          {CLUB.name} is located in the heart of Bowenpally ({CLUB.address}), easily accessible across Hyderabad and
          Secunderabad.
        </p>
        <p>
          Led by Founder &amp; Master Trainer Mohammed Rahemathkhan, we combine state-of-the-art equipment, certified
          personal trainers, custom nutrition guidance, and an interactive digital member portal so every member stays
          consistent.
        </p>
        <h2 className="icon-heading" style={{ marginTop: "1.5rem" }}>
          <Clock size={22} color="var(--accent)" aria-hidden="true" />
          <span>Working Hours</span>
        </h2>
        <p>
          {CLUB.hours.weekdays}
          <br />
          {CLUB.hours.sunday}
        </p>
        <div className="hero-actions" style={{ marginTop: "1rem", marginBottom: "2.5rem" }}>
          <Link className="button inline-icon-link" href="/signup">
            <span>Request membership</span>
            <ArrowUpRight size={16} aria-hidden="true" />
          </Link>
          <Link className="quiet inline-icon-link" href="/coaches">
            <Users size={15} aria-hidden="true" />
            <span>Meet our coaches</span>
          </Link>
        </div>
      </Reveal>

      <Reveal>
        <TiltCard className="card role-card">
          <div id="developer">
            <span className="badge active inline-icon-row">
              <Code2 size={13} aria-hidden="true" />
              <span>Platform Engineering</span>
            </span>
            <h2 style={{ marginTop: ".75rem" }}>{DEVELOPER.name}</h2>
            <p className="inline-icon-row" style={{ marginTop: ".35rem" }}>
              <strong>{DEVELOPER.role}</strong>
            </p>
            <p className="inline-icon-row" style={{ marginTop: ".2rem" }}>
              <MapPin size={15} color="var(--accent)" aria-hidden="true" />
              <span>{DEVELOPER.location}</span>
            </p>
            <p>
              Designed and engineered this full-stack FastAPI &amp; Next.js gym portal—digital Code 39 member passes,
              workout &amp; streak tracking, class booking, and club management tools.
            </p>
            <div className="hero-actions" style={{ marginTop: ".85rem" }}>
              <a className="button inline-icon-link" href={`mailto:${DEVELOPER.email}`}>
                <Mail size={16} aria-hidden="true" />
                <span>{DEVELOPER.email}</span>
              </a>
              <a className="quiet inline-icon-link" href={DEVELOPER.phoneHref}>
                <Phone size={15} aria-hidden="true" />
                <span>{DEVELOPER.phoneDisplay}</span>
              </a>
            </div>
          </div>
        </TiltCard>
      </Reveal>
    </section>
  );
}
