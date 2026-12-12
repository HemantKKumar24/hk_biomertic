"use client";

import Link from "next/link";
import { FormEvent, useEffect, useState } from "react";
import { ApiError, apiFetch } from "@/lib/api";

interface PublicGym {
  id: number;
  name: string;
  city: string;
}

export default function RequestAccountPage() {
  const [gyms, setGyms] = useState<PublicGym[]>([]);
  const [role, setRole] = useState<"USER" | "ADMIN">("USER");
  const [gymId, setGymId] = useState<string>("");
  const [requestedGymName, setRequestedGymName] = useState("");
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [city, setCity] = useState("");
  const [goal, setGoal] = useState("");
  const [done, setDone] = useState(false);
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    apiFetch<{ gyms: PublicGym[] }>("/api/public/gyms")
      .then((res) => {
        setGyms(res.gyms || []);
        if (res.gyms?.length) setGymId(String(res.gyms[0].id));
      })
      .catch(() => {});
  }, []);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setSaving(true);
    setError("");
    try {
      await apiFetch("/api/account-requests", {
        method: "POST",
        body: JSON.stringify({
          full_name: fullName,
          email,
          phone,
          city,
          goal,
          requested_role: role,
          gym_id: role === "USER" && gymId ? Number(gymId) : null,
          requested_gym_name: role === "ADMIN" ? requestedGymName : "",
        }),
      });
      setDone(true);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not submit account request.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <section className="wrap section portal">
      <h1>Request an account</h1>
      <div className="card glass-card">
        {done ? (
          <>
            <p className="notice" data-tone="success" role="status">
              Your account request is now <strong>PENDING</strong> Super Admin review. Once approved, you will receive a
              secure password setup link via email.
            </p>
            <Link className="button" href="/">
              Back to home
            </Link>
          </>
        ) : (
          <>
            <p>All new accounts start in PENDING status until reviewed and approved.</p>
            {error ? (
              <p className="notice" data-tone="error" role="alert">
                {error}
              </p>
            ) : null}
            <form onSubmit={handleSubmit}>
              <label>
                Account type
                <select value={role} onChange={(e) => setRole(e.target.value as "USER" | "ADMIN")}>
                  <option value="USER">Gym Member (USER)</option>
                  <option value="ADMIN">Gym Owner / Manager (ADMIN)</option>
                </select>
              </label>
              {role === "USER" && gyms.length > 0 ? (
                <label>
                  Select gym
                  <select value={gymId} onChange={(e) => setGymId(e.target.value)}>
                    {gyms.map((g) => (
                      <option key={g.id} value={g.id}>
                        {g.name} ({g.city})
                      </option>
                    ))}
                  </select>
                </label>
              ) : role === "ADMIN" ? (
                <label>
                  Gym name
                  <input
                    required
                    value={requestedGymName}
                    onChange={(e) => setRequestedGymName(e.target.value)}
                    placeholder="Your gym name"
                  />
                </label>
              ) : null}
              <label>
                Full name
                <input required value={fullName} onChange={(e) => setFullName(e.target.value)} />
              </label>
              <label>
                Email
                <input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
              </label>
              <label>
                Phone
                <input type="tel" value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="+91 ..." />
              </label>
              <label>
                City
                <input required value={city} onChange={(e) => setCity(e.target.value)} />
              </label>
              <label>
                Goal / Notes
                <input value={goal} onChange={(e) => setGoal(e.target.value)} />
              </label>
              <button type="submit" disabled={saving}>
                {saving ? "Submitting…" : "Submit request"}
              </button>
            </form>
          </>
        )}
      </div>
    </section>
  );
}
