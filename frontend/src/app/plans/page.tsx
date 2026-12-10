"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ArrowUpRight, CheckCircle2, Sparkles } from "@/components/Icons";
import { Reveal } from "@/components/Reveal";
import { TiltCard } from "@/components/TiltCard";
import { apiFetch } from "@/lib/api";
import { TMF_PLANS } from "@/lib/club";

interface PlanItem {
  slug: string;
  name: string;
  description: string;
  price: number;
  billing_period: string;
  duration_days: number;
  benefits: string[];
  popular: boolean;
  available: boolean;
}

const FALLBACK_PLANS: PlanItem[] = TMF_PLANS.map((p) => ({
  slug: p.name.toLowerCase(),
  name: p.name,
  description: p.description,
  price: p.monthly,
  billing_period: "monthly",
  duration_days: 30,
  benefits: [...p.perks],
  popular: p.popular,
  available: true,
}));

export default function PlansPage() {
  const [plans, setPlans] = useState<PlanItem[]>(FALLBACK_PLANS);
  const [periodFilter, setPeriodFilter] = useState<string>("all");

  useEffect(() => {
    apiFetch<{ plans: PlanItem[] }>("/api/plans", { cache: "no-store" })
      .then((res) => {
        if (res.plans?.length) setPlans(res.plans);
      })
      .catch(() => {});
  }, []);

  const periods = Array.from(new Set(plans.map((p) => p.billing_period)));
  const visible = plans.filter((p) => periodFilter === "all" || p.billing_period === periodFilter);

  return (
    <section className="wrap section info-page">
      <div className="banner-frame" style={{ marginBottom: "1.5rem" }}>
        <img src="/images/gym-20.jpeg" alt="Strength equipment and nutrition at TEAM MUSCLE FITNESS" />
        <div>
          <p className="eyebrow">MEMBERSHIP PLANS</p>
          <h1 style={{ marginBottom: ".35rem" }}>Choose Your Membership Plan</h1>
          <p style={{ margin: 0 }}>
            Live membership tiers published directly from the TEAM MUSCLE FITNESS portal database.
          </p>
        </div>
      </div>

      {periods.length > 1 ? (
        <div className="filter-buttons" style={{ marginTop: "1rem" }}>
          <button
            type="button"
            className={periodFilter === "all" ? "" : "quiet"}
            aria-pressed={periodFilter === "all"}
            onClick={() => setPeriodFilter("all")}
          >
            All billing periods
          </button>
          {periods.map((period) => (
            <button
              key={period}
              type="button"
              className={periodFilter === period ? "" : "quiet"}
              aria-pressed={periodFilter === period}
              onClick={() => setPeriodFilter(period)}
            >
              {period.charAt(0).toUpperCase() + period.slice(1)}
            </button>
          ))}
        </div>
      ) : null}

      <Reveal>
        <div className="grid-4" style={{ marginTop: "1.5rem" }}>
          {visible.map((plan) => (
            <TiltCard className={`card${plan.popular ? " role-card" : ""}`} key={plan.slug}>
              <div className="record-heading">
                <h2>{plan.name}</h2>
                {plan.popular ? (
                  <span className="badge active inline-icon-row">
                    <Sparkles size={12} aria-hidden="true" />
                    <span>Popular</span>
                  </span>
                ) : null}
              </div>
              <p style={{ marginTop: ".5rem" }}>{plan.description}</p>
              <p style={{ margin: ".75rem 0" }}>
                <strong style={{ fontSize: "2rem", color: "var(--text)" }}>
                  &#8377;{plan.price.toLocaleString("en-IN")}
                </strong>{" "}
                <span style={{ color: "var(--muted)" }}>
                  / {plan.billing_period} ({plan.duration_days}d)
                </span>
              </p>
              <ul
                style={{
                  listStyle: "none",
                  padding: 0,
                  margin: "0 0 1.25rem",
                  color: "var(--muted)",
                  display: "grid",
                  gap: ".4rem",
                  fontSize: ".88rem",
                }}
              >
                {plan.benefits.map((perk) => (
                  <li key={perk} className="inline-icon-row" style={{ alignItems: "flex-start" }}>
                    <CheckCircle2
                      size={14}
                      color="var(--accent)"
                      style={{ marginTop: "3px", flexShrink: 0 }}
                      aria-hidden="true"
                    />
                    <span>{perk}</span>
                  </li>
                ))}
              </ul>
              <Link className="button inline-icon-link" href={`/signup?plan=${encodeURIComponent(plan.name)}`}>
                <span>Select {plan.name}</span>
                <ArrowUpRight size={15} aria-hidden="true" />
              </Link>
            </TiltCard>
          ))}
        </div>
      </Reveal>
    </section>
  );
}
