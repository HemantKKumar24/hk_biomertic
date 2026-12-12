"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { ArrowUpRight, CheckCircle2, Sparkles } from "@/components/Icons";
import { Reveal } from "@/components/Reveal";
import { SkeletonCard } from "@/components/Skeleton";
import { TiltCard } from "@/components/TiltCard";
import { apiFetch } from "@/lib/api";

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

export default function PlansPage() {
  const [plans, setPlans] = useState<PlanItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [periodFilter, setPeriodFilter] = useState<string>("all");

  const loadPlans = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const res = await apiFetch<{ plans: PlanItem[] }>("/api/plans", { cache: "no-store" });
      setPlans(res.plans || []);
    } catch {
      setError("Could not load live membership plans right now.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadPlans();
  }, [loadPlans]);

  const periods = Array.from(new Set(plans.map((p) => p.billing_period)));
  const visible = plans.filter((p) => periodFilter === "all" || p.billing_period === periodFilter);

  return (
    <section className="wrap section info-page">
      <div className="banner-frame parallax-banner" style={{ marginBottom: "1.5rem" }}>
        <img src="/images/gym-20.jpeg" alt="Strength equipment and nutrition at TEAM MUSCLE FITNESS" />
        <div>
          <p className="eyebrow">MEMBERSHIP PLANS</p>
          <h1 style={{ marginBottom: ".35rem" }}>Choose Your Membership Plan</h1>
          <p style={{ margin: 0 }}>
            Live membership tiers published directly from the TEAM MUSCLE FITNESS catalog.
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

      {loading ? (
        <div className="grid-4" style={{ marginTop: "1.5rem" }}>
          <SkeletonCard lines={4} />
          <SkeletonCard lines={4} />
          <SkeletonCard lines={4} />
          <SkeletonCard lines={4} />
        </div>
      ) : error ? (
        <div className="card" style={{ marginTop: "1.5rem" }}>
          <p className="notice" data-tone="error" role="alert">
            {error}
          </p>
          <button type="button" onClick={loadPlans} style={{ marginTop: ".75rem" }}>
            Retry
          </button>
        </div>
      ) : visible.length === 0 ? (
        <p style={{ marginTop: "1.5rem" }}>No published plans available right now. Check back shortly.</p>
      ) : (
        <Reveal>
          <div className="grid-4" style={{ marginTop: "1.5rem" }}>
            {visible.map((plan) => (
              <TiltCard className={`card glass-card${plan.popular ? " role-card" : ""}`} key={plan.slug}>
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
      )}
    </section>
  );
}
