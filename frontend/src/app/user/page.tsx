"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { FormEvent, Suspense, useCallback, useEffect, useState } from "react";
import { AreaLineChart } from "@/components/AreaLineChart";
import { AttendanceChart, ChartDay } from "@/components/AttendanceChart";
import { DonutGauge } from "@/components/DonutGauge";
import { MemberQrCode } from "@/components/MemberQrCode";
import { PasswordInput } from "@/components/PasswordInput";
import { PortalSkeleton } from "@/components/Skeleton";
import { TiltCard } from "@/components/TiltCard";
import { ApiError, apiFetch } from "@/lib/api";

interface UserDashboard {
  id: number;
  email: string;
  full_name: string;
  phone: string;
  code: string;
  gym_name: string;
  profile_complete: boolean;
  qr_payload: string;
  qr_version: number;
  qr_updated_at: string;
  membership: {
    plan: string;
    purchased_price: number;
    start_date: string;
    expires: string;
    payment_due: string;
    days_until_expiry: number;
    status: string;
  };
  total_visits: number;
  chart: ChartDay[];
  streak: {
    visits_this_week: number;
    visits_this_month: number;
    weekly_target: number;
    focus: string;
    fitness_goal: string;
    emergency_contact: string;
    week_streak: number;
  };
  visits: Array<{ day: string; time: string }>;
  workouts: Array<{ id: number; day: string; title: string; exercises: string; duration_min: number; feeling: string }>;
  bookings: Array<{ id: number; class_id: number; title: string; coach: string; start_time: string; session_date: string }>;
  payments: Array<{ id: number; amount: number; method: string; note: string; paid_at: string; status: string; reference: string; plan_name: string; refunded_amount: number }>;
  announcements: Array<{ id: number; title: string; body: string; created_at: string }>;
  messages: Array<{ id: number; title: string; body: string; read: boolean; created_at: string }>;
  unread_messages_count: number;
}

interface SessionItem {
  id: string;
  current: boolean;
  device_name: string;
  ip_address: string;
  created_at: string;
  last_activity_at: string;
  revoked_at: string | null;
}

interface ClassSlot {
  id: number;
  title: string;
  coach: string;
  day_of_week: string;
  start_time: string;
  duration_min: number;
  spots_left: number;
}

type TabKey = "dashboard" | "classes" | "workouts" | "messages" | "profile" | "security";

function UserPortalInner() {
  const router = useRouter();
  const params = useSearchParams();
  const tabParam = params.get("tab") as TabKey | null;

  const [data, setData] = useState<UserDashboard | null>(null);
  const [sessions, setSessions] = useState<SessionItem[]>([]);
  const [classes, setClasses] = useState<ClassSlot[]>([]);
  const [bookingDate, setBookingDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [tab, setTab] = useState<TabKey>(tabParam && ["dashboard", "classes", "workouts", "messages", "profile", "security"].includes(tabParam) ? tabParam : "dashboard");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [notice, setNotice] = useState<{ text: string; tone: "success" | "error" | "info" } | null>(null);

  const [fullName, setFullName] = useState("");
  const [phone, setPhone] = useState("");
  const [weeklyTarget, setWeeklyTarget] = useState(4);
  const [focus, setFocus] = useState("");
  const [fitnessGoal, setFitnessGoal] = useState("");
  const [emergencyContact, setEmergencyContact] = useState("");

  const [wTitle, setWTitle] = useState("");
  const [wExercises, setWExercises] = useState("");
  const [wDuration, setWDuration] = useState(45);
  const [wFeeling, setWFeeling] = useState("Strong");

  const [curPw, setCurPw] = useState("");
  const [newPw, setNewPw] = useState("");

  const loadAll = useCallback(async () => {
    try {
      const [me, sessRes] = await Promise.all([
        apiFetch<UserDashboard>("/api/user/me", { cache: "no-store" }),
        apiFetch<{ sessions: SessionItem[] }>("/api/auth/sessions", { cache: "no-store" }),
      ]);
      setData(me);
      setSessions(sessRes.sessions || []);
      setFullName(me.full_name);
      setPhone(me.phone || "");
      setWeeklyTarget(me.streak.weekly_target);
      setFocus(me.streak.focus);
      setFitnessGoal(me.streak.fitness_goal);
      setEmergencyContact(me.streak.emergency_contact);
    } catch (err) {
      if (err instanceof ApiError && (err.status === 401 || err.status === 403)) {
        router.replace("/login");
      }
    } finally {
      setLoading(false);
    }
  }, [router]);

  const loadClasses = useCallback(async (d: string) => {
    try {
      const res = await apiFetch<{ classes: ClassSlot[] }>(`/api/classes?session_date=${encodeURIComponent(d)}`);
      setClasses(res.classes || []);
    } catch {
      setClasses([]);
    }
  }, []);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  useEffect(() => {
    if (data) loadClasses(bookingDate);
  }, [data, bookingDate, loadClasses]);

  async function handleLogout(all = false) {
    await apiFetch(all ? "/api/auth/logout-all" : "/api/auth/logout", { method: "POST" }).catch(() => {});
    router.replace("/login");
  }

  async function handleRegenerateQr() {
    setSaving(true);
    setNotice(null);
    try {
      const res = await apiFetch<{ message: string; qr_payload: string; qr_version: number; qr_updated_at: string }>(
        "/api/user/qr/regenerate",
        { method: "POST" }
      );
      setData((prev) => (prev ? { ...prev, qr_payload: res.qr_payload, qr_version: res.qr_version, qr_updated_at: res.qr_updated_at } : prev));
      setNotice({ text: res.message, tone: "success" });
    } catch (err) {
      setNotice({ text: err instanceof ApiError ? err.message : "Failed to regenerate QR.", tone: "error" });
    } finally {
      setSaving(false);
    }
  }

  async function handleSaveProfile(e: FormEvent) {
    e.preventDefault();
    setSaving(true);
    setNotice(null);
    try {
      const res = await apiFetch<{ message: string }>("/api/user/profile", {
        method: "PUT",
        body: JSON.stringify({
          full_name: fullName,
          phone,
          weekly_target: weeklyTarget,
          training_focus: focus,
          fitness_goal: fitnessGoal,
          emergency_contact: emergencyContact,
        }),
      });
      setNotice({ text: res.message, tone: "success" });
      await loadAll();
    } catch (err) {
      setNotice({ text: err instanceof ApiError ? err.message : "Could not save profile.", tone: "error" });
    } finally {
      setSaving(false);
    }
  }

  async function handleAddWorkout(e: FormEvent) {
    e.preventDefault();
    setSaving(true);
    setNotice(null);
    try {
      await apiFetch("/api/user/workouts", {
        method: "POST",
        body: JSON.stringify({ title: wTitle, exercises: wExercises, duration_min: wDuration, feeling: wFeeling }),
      });
      setWTitle("");
      setWExercises("");
      setNotice({ text: "Workout logged.", tone: "success" });
      await loadAll();
    } catch (err) {
      setNotice({ text: err instanceof ApiError ? err.message : "Could not log workout.", tone: "error" });
    } finally {
      setSaving(false);
    }
  }

  async function handleBook(classId: number) {
    setSaving(true);
    setNotice(null);
    try {
      const res = await apiFetch<{ message: string }>("/api/user/bookings", {
        method: "POST",
        body: JSON.stringify({ class_id: classId, session_date: bookingDate }),
      });
      setNotice({ text: res.message, tone: "success" });
      await Promise.all([loadAll(), loadClasses(bookingDate)]);
    } catch (err) {
      setNotice({ text: err instanceof ApiError ? err.message : "Booking failed.", tone: "error" });
    } finally {
      setSaving(false);
    }
  }

  async function handleCancelBooking(id: number) {
    setSaving(true);
    try {
      await apiFetch(`/api/user/bookings/${id}`, { method: "DELETE" });
      await Promise.all([loadAll(), loadClasses(bookingDate)]);
    } finally {
      setSaving(false);
    }
  }

  async function handleChangePassword(e: FormEvent) {
    e.preventDefault();
    setSaving(true);
    setNotice(null);
    try {
      await apiFetch("/api/auth/change-password", {
        method: "POST",
        body: JSON.stringify({ current_password: curPw, new_password: newPw }),
      });
      router.replace("/login");
    } catch (err) {
      setNotice({ text: err instanceof ApiError ? err.message : "Password change failed.", tone: "error" });
    } finally {
      setSaving(false);
    }
  }

  async function handleRevokeSession(id: string) {
    await apiFetch(`/api/auth/sessions/${encodeURIComponent(id)}`, { method: "DELETE" });
    await loadAll();
  }

  if (loading || !data) return <PortalSkeleton title="Loading member dashboard…" />;

  const goalPct = Math.min(100, Math.round((data.streak.visits_this_week / Math.max(1, data.streak.weekly_target)) * 100));

  return (
    <div className="wrap section portal member-portal">
      <div className="banner-frame portal-banner" style={{ marginTop: 0, marginBottom: "1.25rem", minHeight: "9rem" }}>
        <img src="/images/portal-gym-bg.jpg" alt="Member portal backdrop" />
        <div className="desk-heading" style={{ width: "100%" }}>
          <div>
            <p className="eyebrow" style={{ marginBottom: ".25rem" }}>
              USER PORTAL &middot; {data.gym_name} &middot; {data.code}
            </p>
            <h1 style={{ fontSize: "clamp(1.9rem, 4.5vw, 3rem)", margin: 0 }}>Hi, {data.full_name}</h1>
          </div>
          <button type="button" className="quiet" onClick={() => handleLogout(false)}>
            Sign out
          </button>
        </div>
      </div>

      {notice ? (
        <p className="notice arrive" data-tone={notice.tone} role="status">
          {notice.text}
        </p>
      ) : null}

      <div className="tab-strip" role="tablist">
        {(
          [
            ["dashboard", "Dashboard & QR"],
            ["classes", `Classes (${data.bookings.length})`],
            ["workouts", `Workouts (${data.workouts.length})`],
            ["messages", `Messages${data.unread_messages_count ? ` (${data.unread_messages_count})` : ""}`],
            ["profile", "Profile & Payments"],
            ["security", "Security & Sessions"],
          ] as Array<[TabKey, string]>
        ).map(([key, label]) => (
          <button key={key} type="button" role="tab" aria-selected={tab === key} onClick={() => setTab(key)}>
            {label}
          </button>
        ))}
      </div>

      {tab === "dashboard" && (
        <>
          <div className="grid">
            <TiltCard className="card glass-card">
              <div className="record-heading">
                <h2>Persisted QR Pass</h2>
                <div style={{ display: "flex", gap: ".4rem" }}>
                  <span className="badge active">v{data.qr_version}</span>
                  <span className={`badge ${data.membership.status === "ACTIVE" ? "ok-badge" : "expired"}`}>
                    {data.membership.status}
                  </span>
                </div>
              </div>
              <p>Generated once on first sign-in and identical across refreshes and devices until regenerated.</p>
              <div className="member-card">
                <MemberQrCode
                  value={data.qr_payload || data.code}
                  code={data.code}
                  memberName={data.full_name}
                  size={190}
                  showDownload
                  label={`Persisted Pass · v${data.qr_version}`}
                />
              </div>
              <div className="hero-actions" style={{ marginTop: ".75rem" }}>
                <button type="button" className="quiet pill-btn" disabled={saving} onClick={handleRegenerateQr}>
                  {saving ? "Regenerating…" : "Regenerate QR pass"}
                </button>
              </div>
              <p style={{ marginTop: ".75rem" }}>
                <strong>Plan:</strong> {data.membership.plan}
                {data.membership.expires ? ` · Expires ${data.membership.expires} (${data.membership.days_until_expiry}d left)` : ""}
              </p>
            </TiltCard>

            <section className="card glass-card">
              <div className="record-heading">
                <h2>Weekly Consistency</h2>
                <span className="badge ok-badge">{data.streak.week_streak}-week streak</span>
              </div>
              <div style={{ display: "grid", gridTemplateColumns: "auto 1fr", gap: "1rem", alignItems: "center", marginTop: ".85rem" }}>
                <DonutGauge percent={goalPct} label="Weekly Goal" sublabel={`${data.streak.visits_this_week}/${data.streak.weekly_target}d`} size={118} />
                <div className="stats" style={{ gridTemplateColumns: "1fr 1fr", marginTop: 0 }}>
                  <div><span>This month</span><strong>{data.streak.visits_this_month}</strong></div>
                  <div><span>All-time</span><strong>{data.total_visits}</strong></div>
                  <div style={{ gridColumn: "1 / -1" }}><span>Focus</span><strong style={{ fontSize: "1rem" }}>{data.streak.focus}</strong></div>
                </div>
              </div>
            </section>
          </div>

          <div className="grid">
            <AttendanceChart heading="7-Day Activity" series={data.chart} />
            <AreaLineChart
              heading="Training Curve"
              points={data.chart.map((c) => ({ label: c.weekday, value: c.count, hint: c.date_label }))}
            />
          </div>
        </>
      )}

      {tab === "classes" && (
        <div className="grid">
          <section className="card">
            <div className="record-heading">
              <h2>Reserve a class</h2>
              <input type="date" value={bookingDate} min={new Date().toISOString().slice(0, 10)} onChange={(e) => setBookingDate(e.target.value)} style={{ width: "auto" }} />
            </div>
            <div className="zone-list">
              {classes.map((c) => {
                const booked = data.bookings.some((b) => b.class_id === c.id && b.session_date === bookingDate);
                return (
                  <article className="card" style={{ background: "#120e10", padding: ".85rem" }} key={c.id}>
                    <div className="record-heading">
                      <strong>{c.title}</strong>
                      <span className="badge ok-badge">{c.spots_left} spots left</span>
                    </div>
                    <p style={{ margin: ".35rem 0 .6rem", fontSize: ".88rem" }}>{c.day_of_week} · {c.start_time} · {c.coach}</p>
                    <button type="button" disabled={booked || c.spots_left <= 0 || saving} onClick={() => handleBook(c.id)}>
                      {booked ? "Booked" : c.spots_left <= 0 ? "Full" : "Book spot"}
                    </button>
                  </article>
                );
              })}
            </div>
          </section>
          <section className="card">
            <h2>Upcoming bookings</h2>
            <div className="zone-list">
              {data.bookings.length ? data.bookings.map((b) => (
                <article className="card" style={{ background: "#120e10", padding: ".85rem" }} key={b.id}>
                  <div className="record-heading"><strong>{b.title}</strong><span className="badge active">{b.session_date}</span></div>
                  <p style={{ margin: ".3rem 0 .5rem" }}>{b.start_time} · {b.coach}</p>
                  <button type="button" className="quiet pill-btn" onClick={() => handleCancelBooking(b.id)}>Cancel</button>
                </article>
              )) : <p>No upcoming bookings.</p>}
            </div>
          </section>
        </div>
      )}

      {tab === "workouts" && (
        <div className="grid">
          <section className="card">
            <h2>Log workout</h2>
            <form onSubmit={handleAddWorkout}>
              <label>Title<input required value={wTitle} onChange={(e) => setWTitle(e.target.value)} /></label>
              <label>Exercises<textarea required value={wExercises} onChange={(e) => setWExercises(e.target.value)} /></label>
              <div className="grid" style={{ marginTop: 0 }}>
                <label>Duration (min)<input type="number" min={5} max={300} value={wDuration} onChange={(e) => setWDuration(Number(e.target.value))} /></label>
                <label>Feeling<select value={wFeeling} onChange={(e) => setWFeeling(e.target.value)}><option value="Strong">Strong</option><option value="Steady">Steady</option><option value="Tough">Tough</option><option value="PR Day">PR Day</option></select></label>
              </div>
              <button type="submit" disabled={saving}>Save workout</button>
            </form>
          </section>
          <section className="card">
            <h2>Workout journal</h2>
            <div className="zone-list">
              {data.workouts.length ? data.workouts.map((w) => (
                <article className="card" style={{ background: "#120e10", padding: ".85rem" }} key={w.id}>
                  <div className="record-heading"><strong>{w.title}</strong><span className="badge active">{w.feeling} · {w.duration_min}m</span></div>
                  <p style={{ margin: ".3rem 0" }}>{w.exercises}</p>
                  <small style={{ color: "var(--muted)" }}>{w.day}</small>
                </article>
              )) : <p>No workouts logged yet.</p>}
            </div>
          </section>
        </div>
      )}

      {tab === "messages" && (
        <div className="grid">
          <section className="card">
            <h2>Direct Messages</h2>
            <div className="zone-list">
              {data.messages.length ? data.messages.map((m) => (
                <article className="card" style={{ background: "#120e10", padding: ".85rem" }} key={m.id}>
                  <div className="record-heading"><strong>{m.title}</strong><span className={`badge ${m.read ? "ok-badge" : "warn-badge"}`}>{m.read ? "Read" : "Unread"}</span></div>
                  <p>{m.body}</p>
                  {!m.read ? <button type="button" className="quiet pill-btn" onClick={() => apiFetch(`/api/user/messages/${m.id}/read`, { method: "POST" }).then(loadAll)}>Mark read</button> : null}
                </article>
              )) : <p>No messages yet.</p>}
            </div>
          </section>
          <section className="card">
            <h2>Club Announcements</h2>
            <div className="zone-list">
              {data.announcements.length ? data.announcements.map((a) => (
                <article className="card" style={{ background: "#120e10", padding: ".85rem" }} key={a.id}>
                  <strong>{a.title}</strong>
                  <p>{a.body}</p>
                </article>
              )) : <p>No active announcements.</p>}
            </div>
          </section>
        </div>
      )}

      {tab === "profile" && (
        <div className="grid">
          <section className="card">
            <h2>Profile &amp; Goals</h2>
            <form onSubmit={handleSaveProfile}>
              <label>Full name<input required value={fullName} onChange={(e) => setFullName(e.target.value)} /></label>
              <label>Phone<input value={phone} onChange={(e) => setPhone(e.target.value)} /></label>
              <label>Weekly target (1–7)<input type="number" min={1} max={7} value={weeklyTarget} onChange={(e) => setWeeklyTarget(Number(e.target.value))} /></label>
              <label>Training focus<input value={focus} onChange={(e) => setFocus(e.target.value)} /></label>
              <label>Fitness goal<input value={fitnessGoal} onChange={(e) => setFitnessGoal(e.target.value)} /></label>
              <label>Emergency contact<input value={emergencyContact} onChange={(e) => setEmergencyContact(e.target.value)} /></label>
              <button type="submit" disabled={saving}>Save profile</button>
            </form>
          </section>
          <section className="card">
            <h2>Payment History</h2>
            {data.payments.length ? (
              <div className="scroll">
                <table>
                  <thead><tr><th>Date</th><th>Plan</th><th>Amount</th><th>Status</th></tr></thead>
                  <tbody>
                    {data.payments.map((p) => (
                      <tr key={p.id}>
                        <td>{p.paid_at}</td>
                        <td>{p.plan_name || p.method}</td>
                        <td>₹{p.amount.toLocaleString("en-IN")}</td>
                        <td><span className="badge ok-badge">{p.status}</span></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : <p>No payments recorded.</p>}
          </section>
        </div>
      )}

      {tab === "security" && (
        <div className="grid">
          <section className="card">
            <h2>Change Password</h2>
            <p>Changing your password revokes all active sessions across devices.</p>
            <form onSubmit={handleChangePassword}>
              <PasswordInput label="Current password" name="cur" value={curPw} onChange={setCurPw} />
              <PasswordInput label="New password (12–128 chars)" name="new" value={newPw} onChange={setNewPw} minLength={12} autoComplete="new-password" />
              <button type="submit" disabled={saving}>Change password</button>
            </form>
          </section>
          <section className="card">
            <div className="record-heading">
              <h2>Active Sessions</h2>
              <button type="button" className="quiet pill-btn" onClick={() => handleLogout(true)}>Sign out all devices</button>
            </div>
            <div className="zone-list">
              {sessions.map((s) => (
                <article className="card" style={{ background: "#120e10", padding: ".8rem" }} key={s.id}>
                  <div className="record-heading">
                    <strong>{s.device_name || "Browser"} {s.current ? "(Current)" : ""}</strong>
                    <span className={`badge ${s.revoked_at ? "expired" : "ok-badge"}`}>{s.revoked_at ? "Revoked" : "Active"}</span>
                  </div>
                  <small style={{ color: "var(--muted)" }}>IP: {s.ip_address || "—"} · Last active: {s.last_activity_at.slice(0, 16)}</small>
                  {!s.revoked_at && !s.current ? (
                    <div style={{ marginTop: ".5rem" }}>
                      <button type="button" className="quiet pill-btn" onClick={() => handleRevokeSession(s.id)}>Revoke session</button>
                    </div>
                  ) : null}
                </article>
              ))}
            </div>
          </section>
        </div>
      )}
    </div>
  );
}

export default function UserPortalPage() {
  return (
    <Suspense fallback={<PortalSkeleton title="Loading user portal…" />}>
      <UserPortalInner />
    </Suspense>
  );
}
