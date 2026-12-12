"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { FormEvent, Suspense, useCallback, useEffect, useState } from "react";
import { AreaLineChart } from "@/components/AreaLineChart";
import { AttendanceChart, ChartDay } from "@/components/AttendanceChart";
import { DonutGauge } from "@/components/DonutGauge";
import { ChevronRight, Icon } from "@/components/Icons";
import { MemberQrCode } from "@/components/MemberQrCode";
import { PasswordInput } from "@/components/PasswordInput";
import { TiltCard } from "@/components/TiltCard";
import { ApiError, apiFetch, GYM_NAME } from "@/lib/api";

interface MemberData {
  code: string;
  name: string;
  email: string;
  phone: string;
  profile_complete: boolean;
  qr_payload?: string;
  start_date: string;
  expires: string;
  days_until_expiry: number;
  plan: string;
  plan_slug: string;
  purchased_price: number;
  payment_due: string;
  valid_through: string;
  status: string;
  key_renewal_reminder: boolean;
  total_visits: number;
  last_visit: string | null;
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
  workouts: Array<{
    id: number;
    day: string;
    title: string;
    exercises: string;
    duration_min: number;
    feeling: string;
  }>;
  bookings: Array<{
    id: number;
    class_id: number;
    title: string;
    coach: string;
    start_time: string;
    session_date: string;
  }>;
  payments: Array<{
    id: number;
    amount: number;
    method: string;
    note: string;
    paid_at: string;
    status: string;
    reference: string;
    plan_name: string;
    refunded_amount: number;
  }>;
  announcements: Array<{
    id: number;
    title: string;
    body: string;
    audience: string;
    created_at: string;
  }>;
  messages: Array<{
    id: number;
    kind: string;
    title: string;
    body: string;
    channel: string;
    read: boolean;
    created_at: string;
  }>;
  unread_messages_count: number;
  supported_message_channels: string[];
}

interface ClassSlot {
  id: number;
  title: string;
  coach: string;
  day_of_week: string;
  start_time: string;
  duration_min: number;
  capacity: number;
  level: string;
  booked_count: number;
  spots_left: number;
}

type MemberTab = "overview" | "workouts" | "classes" | "messages" | "account";

function safeNextPath(raw: string | null): string | null {
  if (!raw) return null;
  if (raw.startsWith("/") && !raw.startsWith("//") && !raw.startsWith("/\\")) return raw;
  return null;
}

function MemberPortalInner() {
  const router = useRouter();
  const params = useSearchParams();
  const tabParam = params.get("tab");
  const nextPath = safeNextPath(params.get("next"));

  const [loading, setLoading] = useState(true);
  const [member, setMember] = useState<MemberData | null>(null);
  const [tab, setTab] = useState<MemberTab>(
    tabParam === "workouts" || tabParam === "classes" || tabParam === "messages" || tabParam === "account"
      ? tabParam
      : "overview"
  );
  const [identifier, setIdentifier] = useState("");
  const [key, setKey] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState<{ text: string; tone: "success" | "error" | "info" } | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [rotatedKey, setRotatedKey] = useState<{ key: string; valid_through: string } | null>(null);

  // Goal & Profile forms
  const [weeklyTarget, setWeeklyTarget] = useState(4);
  const [focus, setFocus] = useState("Strength & Conditioning");
  const [profName, setProfName] = useState("");
  const [profEmail, setProfEmail] = useState("");
  const [profPhone, setProfPhone] = useState("");
  const [profGoal, setProfGoal] = useState("");
  const [profEmergency, setProfEmergency] = useState("");

  // Workout log form
  const [wTitle, setWTitle] = useState("");
  const [wExercises, setWExercises] = useState("");
  const [wDuration, setWDuration] = useState(45);
  const [wFeeling, setWFeeling] = useState("Strong");
  const [wDay, setWDay] = useState(() => new Date().toISOString().slice(0, 10));

  // Class booking state
  const [bookingDate, setBookingDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [classSlots, setClassSlots] = useState<ClassSlot[]>([]);

  const loadMember = useCallback(async () => {
    setLoading(true);
    try {
      const data = await apiFetch<MemberData>("/api/member/me", { cache: "no-store" });
      setMember(data);
      setWeeklyTarget(data.streak.weekly_target);
      setFocus(data.streak.focus);
      setProfName(data.name);
      setProfEmail(data.email || "");
      setProfPhone(data.phone || "");
      setProfGoal(data.streak.fitness_goal || "");
      setProfEmergency(data.streak.emergency_contact || "");
      setError("");
    } catch (err) {
      setMember(null);
      if (err instanceof ApiError && err.status === 403) {
        setError(err.message);
      }
    } finally {
      setLoading(false);
    }
  }, []);

  const loadClasses = useCallback(async (targetDate: string) => {
    try {
      const res = await apiFetch<{ classes: ClassSlot[] }>(
        `/api/classes?session_date=${encodeURIComponent(targetDate)}`,
        { cache: "no-store" }
      );
      setClassSlots(res.classes);
    } catch {
      setClassSlots([]);
    }
  }, []);

  useEffect(() => {
    loadMember();
  }, [loadMember]);

  useEffect(() => {
    if (member) {
      loadClasses(bookingDate);
    }
  }, [member, bookingDate, loadClasses]);

  async function handleLogin(e: FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    setError("");
    try {
      await apiFetch("/api/member/login", {
        method: "POST",
        body: JSON.stringify({ identifier, key }),
      });
      setKey("");
      setRotatedKey(null);
      if (nextPath && nextPath !== "/member") {
        router.push(nextPath);
        return;
      }
      await loadMember();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Connection lost. Try again.");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleLogout() {
    await apiFetch("/api/member/logout", { method: "POST" }).catch(() => {});
    setMember(null);
    setError("");
  }

  async function handleRotateKey() {
    setSubmitting(true);
    try {
      const res = await apiFetch<{ key: string; valid_through: string }>("/api/member/rotate", {
        method: "POST",
      });
      setRotatedKey(res);
      setMember(null);
    } catch (err) {
      setNotice({ text: err instanceof ApiError ? err.message : "Could not rotate access key.", tone: "error" });
    } finally {
      setSubmitting(false);
    }
  }

  async function handleUpdateGoal(e: FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    setNotice(null);
    try {
      await apiFetch("/api/member/goal", {
        method: "PUT",
        body: JSON.stringify({ weekly_target: weeklyTarget, focus }),
      });
      setNotice({ text: "Weekly training goal updated.", tone: "success" });
      await loadMember();
    } catch (err) {
      setNotice({ text: err instanceof ApiError ? err.message : "Could not update goal.", tone: "error" });
    } finally {
      setSubmitting(false);
    }
  }

  async function handleUpdateProfile(e: FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    setNotice(null);
    try {
      const res = await apiFetch<{ message: string }>("/api/member/profile", {
        method: "PUT",
        body: JSON.stringify({
          name: profName,
          email: profEmail,
          phone: profPhone,
          weekly_target: weeklyTarget,
          focus,
          fitness_goal: profGoal,
          emergency_contact: profEmergency,
        }),
      });
      setNotice({ text: res.message, tone: "success" });
      await loadMember();
    } catch (err) {
      setNotice({ text: err instanceof ApiError ? err.message : "Could not update profile.", tone: "error" });
    } finally {
      setSubmitting(false);
    }
  }

  async function handleAddWorkout(e: FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    setNotice(null);
    try {
      await apiFetch("/api/member/workouts", {
        method: "POST",
        body: JSON.stringify({
          day: wDay,
          title: wTitle,
          exercises: wExercises,
          duration_min: wDuration,
          feeling: wFeeling,
        }),
      });
      setWTitle("");
      setWExercises("");
      setNotice({ text: "Workout logged!", tone: "success" });
      await loadMember();
    } catch (err) {
      setNotice({ text: err instanceof ApiError ? err.message : "Could not save workout.", tone: "error" });
    } finally {
      setSubmitting(false);
    }
  }

  async function handleDeleteWorkout(id: number) {
    try {
      await apiFetch(`/api/member/workouts/${id}`, { method: "DELETE" });
      await loadMember();
    } catch (err) {
      setNotice({ text: err instanceof ApiError ? err.message : "Could not delete workout.", tone: "error" });
    }
  }

  async function handleBookClass(classId: number) {
    setSubmitting(true);
    setNotice(null);
    try {
      const res = await apiFetch<{ message: string }>("/api/member/bookings", {
        method: "POST",
        body: JSON.stringify({ class_id: classId, session_date: bookingDate }),
      });
      setNotice({ text: res.message, tone: "success" });
      await Promise.all([loadMember(), loadClasses(bookingDate)]);
    } catch (err) {
      setNotice({ text: err instanceof ApiError ? err.message : "Could not book class.", tone: "error" });
    } finally {
      setSubmitting(false);
    }
  }

  async function handleCancelBooking(bookingId: number) {
    setSubmitting(true);
    setNotice(null);
    try {
      await apiFetch(`/api/member/bookings/${bookingId}`, { method: "DELETE" });
      setNotice({ text: "Booking cancelled.", tone: "info" });
      await Promise.all([loadMember(), loadClasses(bookingDate)]);
    } catch (err) {
      setNotice({ text: err instanceof ApiError ? err.message : "Could not cancel booking.", tone: "error" });
    } finally {
      setSubmitting(false);
    }
  }

  async function handleMarkRead(msgId: number) {
    await apiFetch(`/api/member/messages/${msgId}/read`, { method: "POST" }).catch(() => {});
    await loadMember();
  }

  if (loading) {
    return (
      <div className="wrap section portal">
        <p>Loading member portal&hellip;</p>
      </div>
    );
  }

  if (rotatedKey) {
    return (
      <div className="wrap section portal">
        <h1>Reset member access</h1>
        <section className="card">
          <p className="notice" data-tone="success" role="status">
            New key issued. Save it now.
          </p>
          <label>
            Access key
            <input value={rotatedKey.key} readOnly spellCheck={false} />
          </label>
          <p>
            The key works through {rotatedKey.valid_through}. It is displayed only here. Existing member sessions have
            been signed out.
          </p>
          <button
            type="button"
            onClick={() => {
              setRotatedKey(null);
              setError("");
            }}
          >
            Sign in with new key
          </button>
        </section>
      </div>
    );
  }

  if (!member) {
    return (
      <div className="wrap section auth-layout">
        <div className="auth-photo">
          <span>{GYM_NAME}</span>
        </div>
        <section className="card auth-panel">
          <div className="icon-tile">
            <Icon name="users" />
          </div>
          <h1>Member sign-in</h1>
          <p>
            Use your email, phone or member code with your current access key.
            {nextPath ? " You will return automatically after signing in." : ""}
          </p>
          {error ? (
            <p className="notice arrive" data-tone="error" role="alert">
              {error}
            </p>
          ) : null}
          <form onSubmit={handleLogin}>
            <label>
              Email, phone or member code
              <input
                name="code"
                required
                maxLength={120}
                autoComplete="username"
                value={identifier}
                onChange={(e) => setIdentifier(e.target.value)}
              />
            </label>
            <PasswordInput
              label="Access key"
              name="key"
              value={key}
              onChange={setKey}
              toggleLabel="access key"
            />
            <button type="submit" disabled={submitting}>
              {submitting ? "Signing in…" : "Sign in"}
            </button>
          </form>
          <p>
            <Link href="/signup">Request membership</Link> &middot; <Link href="/plans">View plans</Link>
          </p>
          <p>
            <Link href="/terms">Terms &amp; Conditions</Link> &middot; <Link href="/privacy">Privacy Policy</Link>
          </p>
        </section>
      </div>
    );
  }

  const goalPct = Math.min(
    100,
    Math.round((member.streak.visits_this_week / Math.max(1, member.streak.weekly_target)) * 100)
  );

  return (
    <div className="wrap section portal member-portal">
      <div className="desk-heading">
        <div>
          <p className="eyebrow">MEMBER PORTAL</p>
          <h1>Hi, {member.name}</h1>
        </div>
        <button type="button" className="quiet" onClick={handleLogout}>
          Sign out
        </button>
      </div>

      {!member.profile_complete ? (
        <div className="notice" data-tone="info" role="status">
          <div className="record-heading">
            <span>Complete your member profile (email, mobile, and fitness goal) to personalize your training plan.</span>
            <button type="button" className="quiet pill-btn inline-icon-link" onClick={() => setTab("account")}>
              <span>Complete profile</span>
              <ChevronRight size={14} aria-hidden="true" />
            </button>
          </div>
        </div>
      ) : null}

      {member.days_until_expiry <= 7 ? (
        <p className="notice" data-tone="info" role="status">
          Your membership expires in {Math.max(0, member.days_until_expiry)} day(s) ({member.expires}). Contact the front
          desk to renew.
        </p>
      ) : null}

      {notice ? (
        <p className="notice arrive" data-tone={notice.tone} role="status">
          {notice.text}
        </p>
      ) : null}

      <div className="tab-strip" role="tablist" aria-label="Member portal sections">
        <button type="button" role="tab" aria-selected={tab === "overview"} onClick={() => setTab("overview")}>
          Overview &amp; Card
        </button>
        <button type="button" role="tab" aria-selected={tab === "classes"} onClick={() => setTab("classes")}>
          Classes &amp; Bookings ({member.bookings.length})
        </button>
        <button type="button" role="tab" aria-selected={tab === "workouts"} onClick={() => setTab("workouts")}>
          Workout Log ({member.workouts.length})
        </button>
        <button type="button" role="tab" aria-selected={tab === "messages"} onClick={() => setTab("messages")}>
          Messages{member.unread_messages_count > 0 ? ` (${member.unread_messages_count} new)` : ""}
        </button>
        <button type="button" role="tab" aria-selected={tab === "account"} onClick={() => setTab("account")}>
          Profile, Payments &amp; Key
        </button>
      </div>

      {tab === "overview" && (
        <>
          <div className="grid">
            <TiltCard className="card">
              <div className="record-heading">
                <h2>Membership card</h2>
                <span className={`badge ${member.status.toLowerCase()}`}>{member.status}</span>
              </div>
              <p>Show this HMAC-signed QR pass at the front desk for check-in &amp; instant profile verification.</p>
              <div className="member-card">
                <MemberQrCode
                  value={member.qr_payload || member.code}
                  code={member.code}
                  memberName={member.name}
                  size={196}
                  showDownload
                  label="HMAC-Signed Entry QR Pass"
                />
              </div>
              <p>
                {member.start_date ? (
                  <>
                    Start date <strong>{member.start_date}</strong> &middot;{" "}
                  </>
                ) : null}
                Valid through <strong>{member.expires}</strong> ({member.days_until_expiry} days left)
              </p>
              <p>
                <strong>Plan</strong> {member.plan}
                {member.purchased_price > 0
                  ? ` (₹${member.purchased_price.toLocaleString("en-IN")} locked rate)`
                  : ""}
                <br />
                <strong>Payment due</strong> {member.payment_due}
              </p>
            </TiltCard>

            <section className="card">
              <div className="record-heading">
                <h2>Consistency &amp; Weekly Goal</h2>
                <span className="badge ok-badge">{member.streak.week_streak}-week streak</span>
              </div>
              <div
                style={{
                  display: "grid",
                  gridTemplateColumns: "auto 1fr",
                  gap: "1rem",
                  alignItems: "center",
                  marginTop: ".85rem",
                }}
              >
                <DonutGauge
                  percent={goalPct}
                  label="Weekly Goal"
                  sublabel={`${member.streak.visits_this_week}/${member.streak.weekly_target} days`}
                  size={118}
                />
                <div className="stats" style={{ gridTemplateColumns: "1fr 1fr", marginTop: 0 }}>
                  <div style={{ padding: ".75rem" }}>
                    <span>This month</span>
                    <strong>{member.streak.visits_this_month}</strong>
                  </div>
                  <div style={{ padding: ".75rem" }}>
                    <span>All-time</span>
                    <strong>{member.total_visits}</strong>
                  </div>
                  <div style={{ padding: ".75rem", gridColumn: "1 / -1" }}>
                    <span>Focus</span>
                    <strong style={{ fontSize: "1.05rem" }}>{member.streak.focus}</strong>
                  </div>
                </div>
              </div>
              <details style={{ marginTop: ".75rem", paddingBottom: 0, borderBottom: 0 }}>
                <summary>Adjust weekly goal</summary>
                <form onSubmit={handleUpdateGoal}>
                  <label>
                    Sessions per week (1&ndash;7)
                    <input
                      type="number"
                      min={1}
                      max={7}
                      value={weeklyTarget}
                      onChange={(e) => setWeeklyTarget(Number(e.target.value))}
                    />
                  </label>
                  <label>
                    Current training focus
                    <input value={focus} maxLength={80} onChange={(e) => setFocus(e.target.value)} />
                  </label>
                  <button type="submit" disabled={submitting}>
                    Save goal
                  </button>
                </form>
              </details>
            </section>
          </div>

          <div className="grid">
            <AttendanceChart heading="My training activity" series={member.chart} />
            <AreaLineChart
              heading="7-Day Training Curve"
              subtitle="Hover a day"
              points={member.chart.map((c) => ({
                label: c.weekday,
                value: c.count,
                hint: c.date_label,
              }))}
            />
          </div>

          <section className="card records">
            <h2>My visit history</h2>
            {member.visits.length ? (
              <table>
                <thead>
                  <tr>
                    <th>Date</th>
                    <th>Time</th>
                  </tr>
                </thead>
                <tbody>
                  {member.visits.map((visit) => (
                    <tr key={`${visit.day}-${visit.time}`}>
                      <td>{visit.day}</td>
                      <td>{visit.time}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : (
              <p>No visits recorded yet.</p>
            )}
          </section>
        </>
      )}

      {tab === "workouts" && (
        <div className="grid">
          <section className="card">
            <h2>Log a workout</h2>
            <p>Record lifts, sets, or conditioning sessions to track your progress.</p>
            <form onSubmit={handleAddWorkout}>
              <label>
                Date
                <input type="date" value={wDay} onChange={(e) => setWDay(e.target.value)} required />
              </label>
              <label>
                Session title
                <input
                  value={wTitle}
                  onChange={(e) => setWTitle(e.target.value)}
                  maxLength={80}
                  placeholder="e.g. Lower Strength & Squats"
                  required
                />
              </label>
              <label>
                Exercises &amp; numbers
                <textarea
                  value={wExercises}
                  onChange={(e) => setWExercises(e.target.value)}
                  maxLength={400}
                  placeholder="Back Squat 5x5 @ 100kg, RDL 3x8 @ 85kg, Plank 3x60s"
                  required
                />
              </label>
              <div className="grid" style={{ marginTop: 0 }}>
                <label>
                  Duration (min)
                  <input
                    type="number"
                    min={5}
                    max={300}
                    value={wDuration}
                    onChange={(e) => setWDuration(Number(e.target.value))}
                  />
                </label>
                <label>
                  How it felt
                  <select value={wFeeling} onChange={(e) => setWFeeling(e.target.value)}>
                    <option value="Strong">Strong</option>
                    <option value="Steady">Steady</option>
                    <option value="Tough">Tough</option>
                    <option value="PR Day">PR Day</option>
                  </select>
                </label>
              </div>
              <button type="submit" disabled={submitting}>
                {submitting ? "Saving…" : "Save workout"}
              </button>
            </form>
          </section>

          <section className="card">
            <h2>Recent workout journal</h2>
            {member.workouts.length ? (
              <div className="zone-list">
                {member.workouts.map((w) => (
                  <article className="card" style={{ padding: ".9rem", background: "#120e10" }} key={w.id}>
                    <div className="record-heading">
                      <strong>{w.title}</strong>
                      <span className="badge active">
                        {w.feeling} &middot; {w.duration_min}m
                      </span>
                    </div>
                    <p style={{ margin: ".35rem 0", fontSize: ".88rem" }}>{w.exercises}</p>
                    <div className="record-heading">
                      <small style={{ color: "var(--muted)" }}>{w.day}</small>
                      <button type="button" className="quiet pill-btn" onClick={() => handleDeleteWorkout(w.id)}>
                        Delete
                      </button>
                    </div>
                  </article>
                ))}
              </div>
            ) : (
              <p>No workouts logged yet. Add your first session on the left.</p>
            )}
          </section>
        </div>
      )}

      {tab === "classes" && (
        <div className="grid">
          <section className="card">
            <div className="record-heading">
              <h2>Reserve a class</h2>
              <label style={{ fontWeight: 500, fontSize: ".85rem" }}>
                Date
                <input
                  type="date"
                  value={bookingDate}
                  min={new Date().toISOString().slice(0, 10)}
                  onChange={(e) => setBookingDate(e.target.value)}
                />
              </label>
            </div>
            <div className="zone-list" style={{ marginTop: "1rem" }}>
              {classSlots.map((cls) => {
                const alreadyBooked = member.bookings.some(
                  (b) => b.class_id === cls.id && b.session_date === bookingDate
                );
                return (
                  <article className="card" style={{ padding: ".95rem", background: "#120e10" }} key={cls.id}>
                    <div className="record-heading">
                      <strong>{cls.title}</strong>
                      <span className={`badge ${cls.spots_left > 0 ? "ok-badge" : "expired"}`}>
                        {cls.spots_left} spots left
                      </span>
                    </div>
                    <p style={{ margin: ".35rem 0 .6rem", fontSize: ".88rem" }}>
                      {cls.day_of_week} &middot; {cls.start_time} ({cls.duration_min}m) &middot; {cls.coach}
                    </p>
                    <button
                      type="button"
                      className={alreadyBooked ? "quiet" : ""}
                      disabled={alreadyBooked || cls.spots_left <= 0 || submitting}
                      onClick={() => handleBookClass(cls.id)}
                    >
                      {alreadyBooked ? "Booked" : cls.spots_left <= 0 ? "Session full" : "Book spot"}
                    </button>
                  </article>
                );
              })}
            </div>
          </section>

          <section className="card">
            <h2>My upcoming bookings</h2>
            {member.bookings.length ? (
              <div className="zone-list">
                {member.bookings.map((b) => (
                  <article className="card" style={{ padding: ".95rem", background: "#120e10" }} key={b.id}>
                    <div className="record-heading">
                      <strong>{b.title}</strong>
                      <span className="badge active">{b.session_date}</span>
                    </div>
                    <p style={{ margin: ".35rem 0 .6rem", fontSize: ".88rem" }}>
                      {b.start_time} &middot; {b.coach}
                    </p>
                    <button
                      type="button"
                      className="quiet pill-btn"
                      disabled={submitting}
                      onClick={() => handleCancelBooking(b.id)}
                    >
                      Cancel booking
                    </button>
                  </article>
                ))}
              </div>
            ) : (
              <p>No upcoming class bookings yet.</p>
            )}
          </section>
        </div>
      )}

      {tab === "messages" && (
        <div className="grid">
          <section className="card">
            <div className="record-heading">
              <h2>My Inbox &amp; Reminders</h2>
              <span className="badge active">Channel: {member.supported_message_channels.join(", ")}</span>
            </div>
            {member.messages.length ? (
              <div className="zone-list" style={{ marginTop: "1rem" }}>
                {member.messages.map((m) => (
                  <article className="card" style={{ padding: ".9rem", background: "#120e10" }} key={m.id}>
                    <div className="record-heading">
                      <strong>{m.title}</strong>
                      <span className={`badge ${m.read ? "ok-badge" : "warn-badge"}`}>
                        {m.read ? "Read" : "Unread"}
                      </span>
                    </div>
                    <p style={{ margin: ".35rem 0", fontSize: ".88rem" }}>{m.body}</p>
                    <div className="record-heading">
                      <small style={{ color: "var(--muted)" }}>{m.created_at}</small>
                      {!m.read ? (
                        <button type="button" className="quiet pill-btn" onClick={() => handleMarkRead(m.id)}>
                          Mark read
                        </button>
                      ) : null}
                    </div>
                  </article>
                ))}
              </div>
            ) : (
              <p>No personal reminders or messages yet.</p>
            )}
          </section>

          <section className="card">
            <h2>Club Announcements</h2>
            {member.announcements.length ? (
              <div className="zone-list" style={{ marginTop: "1rem" }}>
                {member.announcements.map((a) => (
                  <article className="card" style={{ padding: ".9rem", background: "#120e10" }} key={a.id}>
                    <div className="record-heading">
                      <strong>{a.title}</strong>
                      <small style={{ color: "var(--muted)" }}>{a.created_at}</small>
                    </div>
                    <p style={{ margin: ".35rem 0 0", fontSize: ".88rem" }}>{a.body}</p>
                  </article>
                ))}
              </div>
            ) : (
              <p>No active announcements right now.</p>
            )}
          </section>
        </div>
      )}

      {tab === "account" && (
        <div className="grid">
          <section className="card">
            <h2>Profile Setup &amp; Preferences</h2>
            <p>Keep your contact details, training target, and emergency contact up to date.</p>
            <form onSubmit={handleUpdateProfile}>
              <label>
                Full name
                <input value={profName} maxLength={80} required onChange={(e) => setProfName(e.target.value)} />
              </label>
              <label>
                Email address
                <input
                  type="email"
                  value={profEmail}
                  maxLength={120}
                  placeholder="you@example.com"
                  onChange={(e) => setProfEmail(e.target.value)}
                />
              </label>
              <label>
                Mobile number (+91)
                <input
                  type="tel"
                  value={profPhone}
                  maxLength={20}
                  placeholder="+91 9876543210"
                  onChange={(e) => setProfPhone(e.target.value)}
                />
              </label>
              <div className="grid" style={{ marginTop: 0 }}>
                <label>
                  Weekly target (days)
                  <input
                    type="number"
                    min={1}
                    max={7}
                    value={weeklyTarget}
                    onChange={(e) => setWeeklyTarget(Number(e.target.value))}
                  />
                </label>
                <label>
                  Training focus
                  <input value={focus} maxLength={80} onChange={(e) => setFocus(e.target.value)} />
                </label>
              </div>
              <label>
                Fitness goal
                <input
                  value={profGoal}
                  maxLength={160}
                  placeholder="e.g. Build lean strength & drop 5kg"
                  onChange={(e) => setProfGoal(e.target.value)}
                />
              </label>
              <label>
                Emergency contact
                <input
                  value={profEmergency}
                  maxLength={80}
                  placeholder="Name & phone number"
                  onChange={(e) => setProfEmergency(e.target.value)}
                />
              </label>
              <button type="submit" disabled={submitting}>
                {submitting ? "Saving…" : "Save profile"}
              </button>
            </form>
          </section>

          <div className="zone-list">
            <section className="card">
              <h2>Payment history</h2>
              {member.payments.length ? (
                <div className="scroll">
                  <table>
                    <thead>
                      <tr>
                        <th>Date</th>
                        <th>Plan / Ref</th>
                        <th>Amount</th>
                        <th>Status</th>
                      </tr>
                    </thead>
                    <tbody>
                      {member.payments.map((p) => (
                        <tr key={p.id}>
                          <td>{p.paid_at}</td>
                          <td>
                            {p.plan_name || p.method}
                            {p.reference ? ` · ${p.reference}` : ""}
                          </td>
                          <td>
                            &#8377;{p.amount.toLocaleString("en-IN")}
                            {p.refunded_amount > 0 ? ` (-₹${p.refunded_amount.toLocaleString("en-IN")})` : ""}
                          </td>
                          <td>
                            <span
                              className={`badge ${
                                p.status === "confirmed"
                                  ? "ok-badge"
                                  : p.status === "pending"
                                    ? "warn-badge"
                                    : "expired"
                              }`}
                            >
                              {p.status}
                            </span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <p>No payments recorded yet.</p>
              )}
            </section>

            <section className="card">
              <h2>Portal access key</h2>
              <p>Valid through {member.valid_through}.</p>
              {member.key_renewal_reminder ? (
                <p className="notice" data-tone="info" role="status">
                  Your access key is due for renewal. Rotate it now to keep signing in next month.
                </p>
              ) : null}
              <details open>
                <summary>Change my access key</summary>
                <p>
                  The app generates a new key. The previous key and active sessions will stop working immediately.
                </p>
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    handleRotateKey();
                  }}
                >
                  <button type="submit" disabled={submitting}>
                    {submitting ? "Generating…" : "Generate new key"}
                  </button>
                </form>
              </details>
            </section>
          </div>
        </div>
      )}
    </div>
  );
}

export default function MemberPortalPage() {
  return (
    <Suspense
      fallback={
        <div className="wrap section portal">
          <p>Loading&hellip;</p>
        </div>
      }
    >
      <MemberPortalInner />
    </Suspense>
  );
}
