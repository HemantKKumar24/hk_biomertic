"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { FormEvent, Suspense, useEffect, useState } from "react";
import { MemberQrCode } from "@/components/MemberQrCode";
import { ApiError, apiFetch } from "@/lib/api";

interface PlanItem {
  slug: string;
  name: string;
  price: number;
  billing_period: string;
  duration_days: number;
  available: boolean;
}

interface MembershipDetails {
  code: string;
  name: string;
  expires: string;
  plan: string;
  payment_due: string;
  paused: boolean;
  status: string;
  start_date: string;
  purchased_price: number;
  plan_slug: string;
  email: string;
  phone: string;
  qr_payload?: string;
}

function MembershipInner() {
  const router = useRouter();
  const params = useSearchParams();
  const code = params.get("code") || "";

  const [member, setMember] = useState<MembershipDetails | null>(null);
  const [plans, setPlans] = useState<PlanItem[]>([]);
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [planSlug, setPlanSlug] = useState("");
  const [plan, setPlan] = useState("");
  const [startDate, setStartDate] = useState("");
  const [expires, setExpires] = useState("");
  const [paymentDue, setPaymentDue] = useState("");
  const [updatePriceFromPlan, setUpdatePriceFromPlan] = useState(false);
  const [loading, setLoading] = useState(true);
  const [notFound, setNotFound] = useState(false);
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    let active = true;
    async function load() {
      if (!code) {
        setNotFound(true);
        setLoading(false);
        return;
      }
      try {
        const [res, planRes] = await Promise.all([
          apiFetch<MembershipDetails>(`/api/staff/members/${encodeURIComponent(code)}`, {
            cache: "no-store",
          }),
          apiFetch<{ plans: PlanItem[] }>("/api/staff/plans", { cache: "no-store" }).catch(() => ({ plans: [] })),
        ]);
        if (!active) return;
        setMember(res);
        setPlans(planRes.plans || []);
        setName(res.name);
        setEmail(res.email || "");
        setPhone(res.phone || "");
        setPlanSlug(res.plan_slug || "");
        setPlan(res.plan);
        setStartDate(res.start_date || "");
        setExpires(res.expires);
        setPaymentDue(res.payment_due);
      } catch (err) {
        if (!active) return;
        if (err instanceof ApiError && err.status === 401) {
          router.replace("/admin");
          return;
        }
        setNotFound(true);
      } finally {
        if (active) setLoading(false);
      }
    }
    load();
    return () => {
      active = false;
    };
  }, [code, router]);

  async function saveProfile(e: FormEvent) {
    e.preventDefault();
    if (!member) return;
    setSaving(true);
    setError("");
    try {
      await apiFetch(`/api/staff/members/${encodeURIComponent(member.code)}/profile`, {
        method: "PUT",
        body: JSON.stringify({
          name,
          email,
          phone,
          plan_slug: planSlug,
          plan,
          start_date: startDate,
          expires,
          payment_due: paymentDue,
          paused: member.paused,
          update_price_from_plan: updatePriceFromPlan,
        }),
      });
      router.push("/desk?message=Member%20profile%20and%20membership%20updated");
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        router.replace("/admin");
        return;
      }
      setError(err instanceof ApiError ? err.message : "Could not update profile.");
    } finally {
      setSaving(false);
    }
  }

  async function submitAction(action: "activate" | "pause") {
    if (!member) return;
    setSaving(true);
    setError("");
    try {
      await apiFetch(`/api/staff/members/${encodeURIComponent(member.code)}`, {
        method: "POST",
        body: JSON.stringify({ action, plan, expires, payment_due: paymentDue }),
      });
      router.push("/desk?message=Membership%20updated");
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        router.replace("/admin");
        return;
      }
      setError(err instanceof ApiError ? err.message : "Could not update membership.");
    } finally {
      setSaving(false);
    }
  }

  if (loading) {
    return (
      <section className="wrap section portal">
        <p>Loading membership&hellip;</p>
      </section>
    );
  }

  if (notFound || !member) {
    return (
      <section className="wrap section portal">
        <Link href="/desk">Back to front desk</Link>
        <h1>Member not found</h1>
      </section>
    );
  }

  return (
    <section className="wrap section portal">
      <Link href="/desk">Back to front desk</Link>
      <h1>Manage member &amp; profile</h1>
      <p>
        {member.name} &middot; <code>{member.code}</code> &middot;{" "}
        <span className={`badge ${member.status === "Active" ? "ok-badge" : "expired"}`}>{member.status}</span>
        {member.purchased_price > 0 ? ` · Locked price ₹${member.purchased_price.toLocaleString("en-IN")}` : ""}
      </p>
      <div className="member-card" style={{ marginBottom: "1rem" }}>
        <MemberQrCode
          value={member.qr_payload || member.code}
          code={member.code}
          memberName={member.name}
          size={168}
          showDownload
          label="Member QR Access Pass"
        />
      </div>
      <section className="card">
        {error ? (
          <p className="notice" data-tone="error" role="alert">
            {error}
          </p>
        ) : null}
        <form onSubmit={saveProfile}>
          <div className="grid" style={{ marginTop: 0 }}>
            <label>
              Member full name
              <input name="name" value={name} onChange={(e) => setName(e.target.value)} maxLength={80} required />
            </label>
            <label>
              Email
              <input type="email" name="email" value={email} onChange={(e) => setEmail(e.target.value)} maxLength={120} />
            </label>
            <label>
              Phone
              <input name="phone" value={phone} onChange={(e) => setPhone(e.target.value)} maxLength={32} />
            </label>
          </div>

          <div className="grid" style={{ marginTop: ".4rem" }}>
            <label>
              Select catalog plan (optional)
              <select
                value={planSlug}
                onChange={(e) => {
                  const slug = e.target.value;
                  setPlanSlug(slug);
                  const found = plans.find((p) => p.slug === slug);
                  if (found) setPlan(found.name);
                }}
              >
                <option value="">Custom / legacy plan name</option>
                {plans.map((p) => (
                  <option key={p.slug} value={p.slug}>
                    {p.name} — &#8377;{p.price.toLocaleString("en-IN")} ({p.billing_period}
                    {!p.available ? ", unpublished" : ""})
                  </option>
                ))}
              </select>
            </label>
            <label>
              Displayed plan name
              <input name="plan" value={plan} onChange={(e) => setPlan(e.target.value)} maxLength={80} required />
            </label>
          </div>

          <div className="grid" style={{ marginTop: ".4rem" }}>
            <label>
              Start date
              <input type="date" name="start_date" value={startDate} onChange={(e) => setStartDate(e.target.value)} />
            </label>
            <label>
              Valid through
              <input type="date" name="expires" value={expires} onChange={(e) => setExpires(e.target.value)} required />
            </label>
            <label>
              Payment due date
              <input
                type="date"
                name="payment_due"
                value={paymentDue}
                onChange={(e) => setPaymentDue(e.target.value)}
                required
              />
            </label>
          </div>

          <label style={{ display: "flex", alignItems: "center", gap: ".5rem", flexDirection: "row", margin: ".5rem 0" }}>
            <input
              type="checkbox"
              checked={updatePriceFromPlan}
              onChange={(e) => setUpdatePriceFromPlan(e.target.checked)}
              style={{ width: "auto" }}
            />
            Update locked purchase price from selected catalog plan (leave unchecked to preserve historical price &#8377;
            {member.purchased_price.toLocaleString("en-IN")})
          </label>

          <p>After confirming payment, enter the new dates and choose Save profile or Activate/reactivate.</p>
          <div className="check-actions">
            <button type="submit" disabled={saving}>
              {saving ? "Saving…" : "Save profile"}
            </button>
            <button type="button" disabled={saving} onClick={() => submitAction("activate")}>
              Activate or reactivate
            </button>
            <button type="button" className="quiet" disabled={saving} onClick={() => submitAction("pause")}>
              Deactivate
            </button>
          </div>
        </form>
      </section>
    </section>
  );
}

export default function ManageMembershipPage() {
  return (
    <Suspense
      fallback={
        <section className="wrap section portal">
          <p>Loading&hellip;</p>
        </section>
      }
    >
      <MembershipInner />
    </Suspense>
  );
}
