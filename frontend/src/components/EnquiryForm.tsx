"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { FormEvent, Suspense, useEffect, useState } from "react";
import { ApiError, apiFetch, GYM_NAME } from "@/lib/api";

function EnquiryFormInner({ kind }: { kind: "signup" | "demo" }) {
  const params = useSearchParams();
  const planParam = params.get("plan") || "";
  const signup = kind === "signup";
  const title = signup ? "Join the club" : "Book a free trial";
  const description = signup
    ? "Request a membership at TEAM MUSCLE FITNESS. Staff will confirm your plan and send your access key."
    : "Request a 3-day trial walkthrough of our Bowenpally gym and member portal.";

  const [values, setValues] = useState({ name: "", email: "", phone: "", city: "Hyderabad", goal: "" });

  useEffect(() => {
    if (planParam) {
      setValues((prev) => (prev.goal ? prev : { ...prev, goal: `${planParam} Membership Plan` }));
    }
  }, [planParam]);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [banner, setBanner] = useState("");
  const [saving, setSaving] = useState(false);
  const [success, setSuccess] = useState(false);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setSaving(true);
    setBanner("");
    setErrors({});
    try {
      await apiFetch(`/api/enquiries/${kind}`, {
        method: "POST",
        body: JSON.stringify(values),
      });
      setSuccess(true);
    } catch (err) {
      if (err instanceof ApiError) {
        setBanner(err.message);
        setErrors(err.errors);
      } else {
        setBanner("Connection lost. Please try again.");
      }
    } finally {
      setSaving(false);
    }
  }

  if (success) {
    return (
      <div className="wrap section portal">
        <section className="card">
          <h1>Request received</h1>
          <p>The club team will follow up using the contact details you shared.</p>
          <p>Your request is pending staff review.</p>
          <Link className="button" href="/">
            Back to the club
          </Link>
        </section>
      </div>
    );
  }

  const fields = [
    { name: "name", label: "Your name", type: "text", maxLength: 80, autoComplete: "name", required: true },
    { name: "email", label: "Email address", type: "email", maxLength: 120, autoComplete: "email", required: true },
    { name: "phone", label: "Phone number (+91)", type: "tel", maxLength: 20, autoComplete: "tel", required: true },
    { name: "city", label: "City", type: "text", maxLength: 80, autoComplete: "address-level2", required: true },
    { name: "goal", label: "Training goal or what you’d like to see", type: "text", maxLength: 180, autoComplete: "off", required: false },
  ] as const;

  return (
    <section className="wrap section auth-layout">
      <div className={`auth-photo ${signup ? "photo-signup" : "photo-demo"}`}>
        <span>{GYM_NAME}</span>
      </div>
      <div className="card auth-panel">
        <h1>{title}</h1>
        <p>{description}</p>
        {banner ? (
          <p className="notice arrive" data-tone="error" role="alert">
            {banner}
          </p>
        ) : null}
        <form onSubmit={handleSubmit} noValidate>
          {fields.map((f) => {
            const err = errors[f.name] || "";
            return (
              <div key={f.name}>
                <label>
                  {f.label}
                  <input
                    type={f.type}
                    name={f.name}
                    value={values[f.name]}
                    onChange={(e) => setValues((prev) => ({ ...prev, [f.name]: e.target.value }))}
                    maxLength={f.maxLength}
                    autoComplete={f.autoComplete}
                    aria-describedby={`error-${f.name}`}
                    required={f.required}
                    aria-invalid={err ? "true" : undefined}
                  />
                </label>
                <span className="field-error" id={`error-${f.name}`}>
                  {err}
                </span>
              </div>
            );
          })}
          <p>
            See the club&rsquo;s <Link href="/privacy">Privacy Policy</Link> and{" "}
            <Link href="/terms">Terms &amp; Conditions</Link>.
          </p>
          <button type="submit" disabled={saving}>
            {saving ? "Submitting…" : signup ? "Request membership" : "Request my demo"}
          </button>
        </form>
        <p>
          Already a member? <Link href="/member">Sign in</Link>
        </p>
      </div>
    </section>
  );
}

export function EnquiryForm({ kind }: { kind: "signup" | "demo" }) {
  return (
    <Suspense
      fallback={
        <section className="wrap section portal">
          <p>Loading&hellip;</p>
        </section>
      }
    >
      <EnquiryFormInner kind={kind} />
    </Suspense>
  );
}
