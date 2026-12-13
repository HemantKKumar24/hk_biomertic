"use client";

import { useRouter } from "next/navigation";
import { FormEvent, useCallback, useEffect, useState } from "react";
import { PasswordInput } from "@/components/PasswordInput";
import { PortalSkeleton } from "@/components/Skeleton";
import { ApiError, apiFetch } from "@/lib/api";

interface SaDashboard {
  operator: { id: number; email: string; full_name: string };
  stats: {
    total_gyms: number;
    active_gyms: number;
    total_admins: number;
    total_users: number;
    pending_requests: number;
    active_sessions: number;
    net_revenue: number;
    security_events_24h: number;
  };
}

type SaTab = "dashboard" | "requests" | "gyms" | "users" | "payments" | "audit" | "security" | "sessions" | "settings";

export default function SuperAdminPortalPage() {
  const router = useRouter();
  const [dash, setDash] = useState<SaDashboard | null>(null);
  const [tab, setTab] = useState<SaTab>("dashboard");
  const [loading, setLoading] = useState(true);
  const [notice, setNotice] = useState<{ text: string; tone: "success" | "error" | "info" } | null>(null);

  const [requests, setRequests] = useState<Array<{ id: number; full_name: string; email: string; requested_role: string; status: string; city: string; goal: string }>>([]);
  const [gyms, setGyms] = useState<Array<{ id: number; slug: string; name: string; city: string; phone: string; contact_email: string; website: string; status: string; admins_count: number; users_count: number }>>([]);
  const [users, setUsers] = useState<Array<{ id: number; email: string; full_name: string; role: string; status: string; gym_name: string | null }>>([]);
  const [payments, setPayments] = useState<Array<{ id: number; gym_name: string; full_name: string; amount: number; refunded_amount: number; status: string; paid_at: string }>>([]);
  const [audits, setAudits] = useState<Array<{ id: number; action: string; actor_user_id: number | null; target_user_id: number | null; ip_address: string; created_at: string }>>([]);
  const [secEvents, setSecEvents] = useState<Array<{ id: number; event_type: string; severity: string; ip_address: string; created_at: string }>>([]);
  const [sessions, setSessions] = useState<Array<{ id: string; email: string; role: string; device_name: string; ip_address: string; revoked_at: string | null }>>([]);

  const [gymName, setGymName] = useState("");
  const [gymCity, setGymCity] = useState("");
  const [gymContactEmail, setGymContactEmail] = useState("");
  const [gymWebsite, setGymWebsite] = useState("");
  const [editingGymId, setEditingGymId] = useState<number | null>(null);
  const [editGymName, setEditGymName] = useState("");
  const [editGymCity, setEditGymCity] = useState("");
  const [editGymEmail, setEditGymEmail] = useState("");
  const [editGymWebsite, setEditGymWebsite] = useState("");
  const [uName, setUName] = useState("");
  const [uEmail, setUEmail] = useState("");
  const [uRole, setURole] = useState<"ADMIN" | "USER">("ADMIN");
  const [uGymId, setUGymId] = useState("");

  // Re-authentication form for sensitive operations
  const [reauthPw, setReauthPw] = useState("");
  const [reauthTotp, setReauthTotp] = useState("");

  const loadAll = useCallback(async () => {
    try {
      const [d, reqs, gRes, uRes, pRes, aRes, sRes, sessRes] = await Promise.all([
        apiFetch<SaDashboard>("/api/super-admin/dashboard", { cache: "no-store" }),
        apiFetch<{ items: typeof requests }>("/api/super-admin/account-requests?page_size=50", { cache: "no-store" }),
        apiFetch<{ items: typeof gyms }>("/api/super-admin/gyms?page_size=50", { cache: "no-store" }),
        apiFetch<{ items: typeof users }>("/api/super-admin/users?page_size=50", { cache: "no-store" }),
        apiFetch<{ items: typeof payments }>("/api/super-admin/payments?page_size=50", { cache: "no-store" }),
        apiFetch<{ items: typeof audits }>("/api/super-admin/audit-logs?page_size=50", { cache: "no-store" }),
        apiFetch<{ items: typeof secEvents }>("/api/super-admin/security-events?page_size=50", { cache: "no-store" }),
        apiFetch<{ items: typeof sessions }>("/api/super-admin/sessions?page_size=50", { cache: "no-store" }),
      ]);
      setDash(d);
      setRequests(reqs.items || []);
      setGyms(gRes.items || []);
      if (gRes.items?.length) setUGymId((prev) => prev || String(gRes.items[0].id));
      setUsers(uRes.items || []);
      setPayments(pRes.items || []);
      setAudits(aRes.items || []);
      setSecEvents(sRes.items || []);
      setSessions(sessRes.items || []);
    } catch (err) {
      if (err instanceof ApiError && (err.status === 401 || err.status === 403)) {
        router.replace("/login");
      }
    } finally {
      setLoading(false);
    }
  }, [router]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  async function handleAction(fn: () => Promise<{ message?: string }>) {
    setNotice(null);
    try {
      const res = await fn();
      setNotice({ text: res.message || "Operation completed.", tone: "success" });
      await loadAll();
    } catch (err) {
      setNotice({ text: err instanceof ApiError ? err.message : "Operation failed.", tone: "error" });
    }
  }

  async function handleReauth(e: FormEvent) {
    e.preventDefault();
    await handleAction(async () => {
      await apiFetch("/api/auth/reauth", { method: "POST", body: JSON.stringify({ password: reauthPw, totp_code: reauthTotp }) });
      setReauthPw("");
      setReauthTotp("");
      return { message: "Super Admin MFA re-authentication refreshed for 15 minutes." };
    });
  }

  if (loading || !dash) return <PortalSkeleton title="Loading Super Admin console…" />;

  return (
    <div className="wrap section info-page">
      <div className="banner-frame portal-banner" style={{ marginTop: 0, marginBottom: "1.25rem", minHeight: "9rem" }}>
        <img src="/images/portal-gym-bg.jpg" alt="Super Admin console" />
        <div className="desk-heading" style={{ width: "100%" }}>
          <div>
            <p className="eyebrow" style={{ marginBottom: ".25rem" }}>SUPER ADMIN PLATFORM CONSOLE</p>
            <h1 style={{ fontSize: "clamp(1.8rem, 4.5vw, 2.9rem)", margin: 0 }}>Platform Governance &amp; Security</h1>
            <p style={{ margin: ".2rem 0 0" }}>Operator: {dash.operator.email}</p>
          </div>
          <button type="button" className="quiet" onClick={() => apiFetch("/api/auth/logout", { method: "POST" }).finally(() => router.replace("/login"))}>
            Sign out
          </button>
        </div>
      </div>

      {notice ? <p className="notice arrive" data-tone={notice.tone} role="status">{notice.text}</p> : null}

      <div className="tab-strip" role="tablist">
        {(
          [
            ["dashboard", "Dashboard"],
            ["requests", `Account Requests (${dash.stats.pending_requests})`],
            ["gyms", `Gyms (${dash.stats.total_gyms})`],
            ["users", `Admins & Users (${users.length})`],
            ["payments", "Payments & Refunds"],
            ["audit", "Audit Logs"],
            ["security", `Security (${dash.stats.security_events_24h})`],
            ["sessions", `Sessions (${dash.stats.active_sessions})`],
            ["settings", "MFA Re-Auth & Settings"],
          ] as Array<[SaTab, string]>
        ).map(([k, lbl]) => (
          <button key={k} type="button" role="tab" aria-selected={tab === k} onClick={() => setTab(k)}>{lbl}</button>
        ))}
      </div>

      {tab === "dashboard" && (
        <div className="stats-4">
          <div><span>Active Gyms</span><strong>{dash.stats.active_gyms} / {dash.stats.total_gyms}</strong></div>
          <div><span>Admins / Users</span><strong>{dash.stats.total_admins} / {dash.stats.total_users}</strong></div>
          <div><span>Pending Requests</span><strong>{dash.stats.pending_requests}</strong></div>
          <div><span>Platform Net Revenue</span><strong>₹{dash.stats.net_revenue.toLocaleString("en-IN")}</strong></div>
        </div>
      )}

      {tab === "requests" && (
        <section className="card records">
          <h2>Account Approval Queue</h2>
          <div className="scroll">
            <table>
              <thead><tr><th>Name</th><th>Email</th><th>Role</th><th>City / Goal</th><th>Status</th><th>Action</th></tr></thead>
              <tbody>
                {requests.map((r) => (
                  <tr key={r.id}>
                    <td>{r.full_name}</td>
                    <td>{r.email}</td>
                    <td>{r.requested_role}</td>
                    <td>{r.city} · {r.goal}</td>
                    <td><span className="badge active">{r.status}</span></td>
                    <td>
                      {r.status === "PENDING" ? (
                        <>
                          <button type="button" className="pill-btn" onClick={() => handleAction(() => apiFetch(`/api/super-admin/account-requests/${r.id}/approve`, { method: "POST", body: JSON.stringify({}) }))}>Approve</button>{" "}
                          <button type="button" className="quiet pill-btn" onClick={() => handleAction(() => apiFetch(`/api/super-admin/account-requests/${r.id}/reject`, { method: "POST", body: JSON.stringify({ reason: "Rejected by Super Admin" }) }))}>Reject</button>
                        </>
                      ) : "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {tab === "gyms" && (
        <div className="grid">
          <section className="card">
            <h2>Create Gym</h2>
            <form onSubmit={(e) => { e.preventDefault(); handleAction(() => apiFetch("/api/super-admin/gyms", { method: "POST", body: JSON.stringify({ name: gymName, city: gymCity, contact_email: gymContactEmail, website: gymWebsite }) }).then((r) => { setGymName(""); setGymCity(""); setGymContactEmail(""); setGymWebsite(""); return r as { message?: string }; })); }}>
              <label>Gym name<input required value={gymName} onChange={(e) => setGymName(e.target.value)} /></label>
              <label>City<input value={gymCity} onChange={(e) => setGymCity(e.target.value)} /></label>
              <label>Contact / Reply-To email<input type="email" required value={gymContactEmail} onChange={(e) => setGymContactEmail(e.target.value)} placeholder="contact@gym.com" /></label>
              <label>Website<input type="url" value={gymWebsite} onChange={(e) => setGymWebsite(e.target.value)} placeholder="https://example.com/" /></label>
              <button type="submit">Create gym</button>
            </form>
          </section>
          <section className="card">
            <h2>All Gyms</h2>
            <div className="zone-list">
              {gyms.map((g) => (
                <article className="card" style={{ background: "#120e10", padding: ".85rem" }} key={g.id}>
                  <div className="record-heading"><strong>{g.name} ({g.city || "—"})</strong><span className="badge ok-badge">{g.status}</span></div>
                  <p style={{ margin: ".3rem 0", fontSize: ".9rem" }}>
                    Contact: <code>{g.contact_email || "—"}</code>{g.website ? <> · {g.website}</> : null}
                  </p>
                  <p style={{ margin: ".3rem 0" }}>Admins: {g.admins_count} · Users: {g.users_count}</p>
                  <div className="hero-actions" style={{ marginTop: ".45rem" }}>
                    <button type="button" className="quiet pill-btn" onClick={() => { setEditingGymId(g.id); setEditGymName(g.name); setEditGymCity(g.city); setEditGymEmail(g.contact_email || ""); setEditGymWebsite(g.website || ""); }}>
                      Edit Details
                    </button>
                    <button type="button" className="quiet pill-btn" onClick={() => handleAction(() => apiFetch(`/api/super-admin/gyms/${g.id}`, { method: "PATCH", body: JSON.stringify({ status: g.status === "ACTIVE" ? "SUSPENDED" : "ACTIVE" }) }))}>
                      {g.status === "ACTIVE" ? "Suspend Gym" : "Reactivate Gym"}
                    </button>
                  </div>
                  {editingGymId === g.id ? (
                    <form style={{ marginTop: ".75rem" }} onSubmit={(e) => { e.preventDefault(); handleAction(() => apiFetch(`/api/super-admin/gyms/${g.id}`, { method: "PATCH", body: JSON.stringify({ name: editGymName, city: editGymCity, contact_email: editGymEmail, website: editGymWebsite }) }).then(() => { setEditingGymId(null); return { message: "Gym details updated." }; })); }}>
                      <label>Gym name<input required value={editGymName} onChange={(e) => setEditGymName(e.target.value)} /></label>
                      <label>City<input value={editGymCity} onChange={(e) => setEditGymCity(e.target.value)} /></label>
                      <label>Contact / Reply-To email<input type="email" value={editGymEmail} onChange={(e) => setEditGymEmail(e.target.value)} /></label>
                      <label>Website<input value={editGymWebsite} onChange={(e) => setEditGymWebsite(e.target.value)} /></label>
                      <div className="hero-actions">
                        <button type="submit" className="pill-btn">Save</button>
                        <button type="button" className="quiet pill-btn" onClick={() => setEditingGymId(null)}>Cancel</button>
                      </div>
                    </form>
                  ) : null}
                </article>
              ))}
            </div>
          </section>
        </div>
      )}

      {tab === "users" && (
        <>
          <section className="card" style={{ marginTop: "1rem" }}>
            <h2>Provision Admin or User</h2>
            <form onSubmit={(e) => { e.preventDefault(); handleAction(() => apiFetch("/api/super-admin/users", { method: "POST", body: JSON.stringify({ full_name: uName, email: uEmail, role: uRole, gym_id: Number(uGymId), send_invite_email: true }) }).then(() => { setUName(""); setUEmail(""); return { message: "Account provisioned & invitation dispatched." }; })); }}>
              <div className="grid" style={{ marginTop: 0 }}>
                <label>Full name<input required value={uName} onChange={(e) => setUName(e.target.value)} /></label>
                <label>Email<input type="email" required value={uEmail} onChange={(e) => setUEmail(e.target.value)} /></label>
                <label>Role<select value={uRole} onChange={(e) => setURole(e.target.value as "ADMIN" | "USER")}><option value="ADMIN">ADMIN</option><option value="USER">USER</option></select></label>
                <label>Gym<select value={uGymId} onChange={(e) => setUGymId(e.target.value)}>{gyms.map((g) => <option key={g.id} value={g.id}>{g.name}</option>)}</select></label>
              </div>
              <button type="submit">Create &amp; Invite</button>
            </form>
          </section>

          <section className="card records">
            <h2>All Platform Accounts</h2>
            <div className="scroll">
              <table>
                <thead><tr><th>Name</th><th>Email</th><th>Role</th><th>Gym</th><th>Status</th><th>Actions</th></tr></thead>
                <tbody>
                  {users.map((u) => (
                    <tr key={u.id}>
                      <td>{u.full_name}</td>
                      <td>{u.email}</td>
                      <td><code>{u.role}</code></td>
                      <td>{u.gym_name || "Platform"}</td>
                      <td><span className={`badge ${u.status === "ACTIVE" ? "ok-badge" : "expired"}`}>{u.status}</span></td>
                      <td>
                        <button type="button" className="quiet pill-btn" onClick={() => handleAction(() => apiFetch(`/api/super-admin/users/${u.id}/status`, { method: "POST", body: JSON.stringify({ status: u.status === "ACTIVE" ? "SUSPENDED" : "ACTIVE" }) }))}>
                          {u.status === "ACTIVE" ? "Suspend" : "Reactivate"}
                        </button>{" "}
                        <button type="button" className="quiet pill-btn" onClick={() => handleAction(() => apiFetch(`/api/super-admin/users/${u.id}/reset-password`, { method: "POST" }))}>
                          Reset PW
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </>
      )}

      {tab === "payments" && (
        <section className="card records">
          <h2>Platform Payments</h2>
          <div className="scroll">
            <table>
              <thead><tr><th>Gym</th><th>Member</th><th>Amount</th><th>Status</th><th>Date</th><th>Action</th></tr></thead>
              <tbody>
                {payments.map((p) => (
                  <tr key={p.id}>
                    <td>{p.gym_name}</td><td>{p.full_name}</td><td>₹{p.amount}</td><td>{p.status}</td><td>{p.paid_at}</td>
                    <td>{p.status === "confirmed" ? <button type="button" className="quiet pill-btn" onClick={() => handleAction(() => apiFetch(`/api/super-admin/payments/${p.id}/refund`, { method: "POST", body: JSON.stringify({}) }))}>Refund</button> : "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {tab === "audit" && (
        <section className="card records">
          <h2>Audit Logs</h2>
          <div className="scroll">
            <table>
              <thead><tr><th>Action</th><th>Actor ID</th><th>Target ID</th><th>IP</th><th>Timestamp</th></tr></thead>
              <tbody>{audits.map((a) => <tr key={a.id}><td><code>{a.action}</code></td><td>{a.actor_user_id ?? "—"}</td><td>{a.target_user_id ?? "—"}</td><td>{a.ip_address}</td><td>{a.created_at.slice(0, 19)}</td></tr>)}</tbody>
            </table>
          </div>
        </section>
      )}

      {tab === "security" && (
        <section className="card records">
          <h2>Security Events</h2>
          <div className="scroll">
            <table>
              <thead><tr><th>Event</th><th>Severity</th><th>IP</th><th>Timestamp</th></tr></thead>
              <tbody>{secEvents.map((s) => <tr key={s.id}><td><code>{s.event_type}</code></td><td><span className="badge expired">{s.severity}</span></td><td>{s.ip_address}</td><td>{s.created_at.slice(0, 19)}</td></tr>)}</tbody>
            </table>
          </div>
        </section>
      )}

      {tab === "sessions" && (
        <section className="card records">
          <h2>Global Sessions</h2>
          <div className="scroll">
            <table>
              <thead><tr><th>User</th><th>Role</th><th>Device</th><th>IP</th><th>Status</th><th>Action</th></tr></thead>
              <tbody>
                {sessions.map((s) => (
                  <tr key={s.id}>
                    <td>{s.email}</td><td>{s.role}</td><td>{s.device_name}</td><td>{s.ip_address}</td>
                    <td>{s.revoked_at ? "Revoked" : "Active"}</td>
                    <td>{!s.revoked_at ? <button type="button" className="quiet pill-btn" onClick={() => handleAction(() => apiFetch(`/api/super-admin/sessions/${s.id}`, { method: "DELETE" }))}>Revoke</button> : "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {tab === "settings" && (
        <section className="card portal">
          <h2>Super Admin MFA Re-Authentication</h2>
          <p>Sensitive operations (suspending users/gyms, role changes, refunds, password resets) require MFA verification within the last 15 minutes.</p>
          <form onSubmit={handleReauth}>
            <PasswordInput label="Your Super Admin password" name="reauth_pw" value={reauthPw} onChange={setReauthPw} />
            <label>6-digit TOTP code<input inputMode="numeric" maxLength={6} required value={reauthTotp} onChange={(e) => setReauthTotp(e.target.value)} /></label>
            <button type="submit">Verify MFA Re-Auth</button>
          </form>
        </section>
      )}
    </div>
  );
}
