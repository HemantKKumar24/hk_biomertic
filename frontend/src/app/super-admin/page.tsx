"use client";

import { useRouter } from "next/navigation";
import { FormEvent, useCallback, useEffect, useState } from "react";
import { useAuth } from "@/components/AuthProvider";
import { PasswordInput } from "@/components/PasswordInput";
import { accountBadgeClass, paymentRowBadgeClass } from "@/components/PaymentStatusBadge";
import { ScannerPairingPanel, ScannerPairNotice } from "@/components/ScannerPairingPanel";
import { SessionStatusStrip } from "@/components/SessionStatusStrip";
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

type SaTab = "dashboard" | "requests" | "gyms" | "users" | "attendance" | "scanners" | "payments" | "audit" | "security" | "sessions" | "settings";

export default function SuperAdminPortalPage() {
  const router = useRouter();
  const { user: authUser, logout, refreshSession } = useAuth();
  const [dash, setDash] = useState<SaDashboard | null>(null);
  const [tab, setTab] = useState<SaTab>("dashboard");
  const [loading, setLoading] = useState(true);
  const [notice, setNotice] = useState<{ text: string; tone: "success" | "error" | "info" } | null>(null);

  const [requests, setRequests] = useState<Array<{ id: number; full_name: string; email: string; requested_role: string; status: string; city: string; goal: string }>>([]);
  const [gyms, setGyms] = useState<Array<{ id: number; slug: string; name: string; city: string; phone: string; contact_email: string; website: string; status: string; admins_count: number; users_count: number }>>([]);
  const [users, setUsers] = useState<Array<{ id: number; email: string; full_name: string; role: string; status: string; login_count?: number; gym_id: number | null; gym_name: string | null }>>([]);
  const [payments, setPayments] = useState<Array<{ id: number; gym_name: string; full_name: string; amount: number; refunded_amount: number; plan_price_snapshot?: number; status: string; paid_at: string }>>([]);
  const [audits, setAudits] = useState<Array<{ id: number; action: string; actor_user_id: number | null; target_user_id: number | null; ip_address: string; created_at: string }>>([]);
  const [secEvents, setSecEvents] = useState<Array<{ id: number; event_type: string; severity: string; ip_address: string; created_at: string }>>([]);
  const [sessions, setSessions] = useState<Array<{ id: string; email: string; role: string; device_name: string; ip_address: string; revoked_at: string | null }>>([]);
  const [attendance, setAttendance] = useState<Array<{ id: number; gym_name: string; member_name: string; member_code: string; visit_day: string; time_label: string; method: string; scanner_device: string }>>([]);
  const [attTotal, setAttTotal] = useState(0);
  const [attGymId, setAttGymId] = useState("");
  const [attSearch, setAttSearch] = useState("");
  const [attMethod, setAttMethod] = useState("");
  const [attDate, setAttDate] = useState("");
  const [attScanner, setAttScanner] = useState("");
  const [scanners, setScanners] = useState<Array<{ id: number; device_identifier: string; gym_id: number; gym_name: string; device_type: string; device_name: string; paired: boolean; status: string; last_seen_at: string; created_at: string }>>([]);
  const [scnGymId, setScnGymId] = useState("");
  const [scnName, setScnName] = useState("");
  const [scnType, setScnType] = useState<"PHONE" | "QR_HARDWARE" | "BIOMETRIC_HARDWARE" | "NFC_HARDWARE">("PHONE");
  const [scnEmail, setScnEmail] = useState("");
  const [pairNotice, setPairNotice] = useState<ScannerPairNotice | null>(null);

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
      const attQs = new URLSearchParams({ page_size: "50" });
      if (attGymId) attQs.set("gym_id", attGymId);
      if (attSearch.trim()) attQs.set("search", attSearch.trim());
      if (attMethod) attQs.set("method", attMethod);
      if (attDate) {
        attQs.set("from_date", attDate);
        attQs.set("to_date", attDate);
      }
      if (attScanner.trim()) attQs.set("scanner_device_id", attScanner.trim());

      const [d, reqs, gRes, uRes, pRes, aRes, sRes, sessRes, attRes, scnRes] = await Promise.all([
        apiFetch<SaDashboard>("/api/super-admin/dashboard", { cache: "no-store" }),
        apiFetch<{ items: typeof requests }>("/api/super-admin/account-requests?page_size=50", { cache: "no-store" }),
        apiFetch<{ items: typeof gyms }>("/api/super-admin/gyms?page_size=50", { cache: "no-store" }),
        apiFetch<{ items: typeof users }>("/api/super-admin/users?page_size=50", { cache: "no-store" }),
        apiFetch<{ items: typeof payments }>("/api/super-admin/payments?page_size=50", { cache: "no-store" }),
        apiFetch<{ items: typeof audits }>("/api/super-admin/audit-logs?page_size=50", { cache: "no-store" }),
        apiFetch<{ items: typeof secEvents }>("/api/super-admin/security-events?page_size=50", { cache: "no-store" }),
        apiFetch<{ items: typeof sessions }>("/api/super-admin/sessions?page_size=50", { cache: "no-store" }),
        apiFetch<{ total: number; items: typeof attendance }>(`/api/super-admin/attendance?${attQs}`, { cache: "no-store" }),
        apiFetch<{ items: typeof scanners }>("/api/super-admin/scanners", { cache: "no-store" }),
      ]);
      setDash(d);
      setRequests(reqs.items || []);
      setGyms(gRes.items || []);
      if (gRes.items?.length) {
        setUGymId((prev) => prev || String(gRes.items[0].id));
        setScnGymId((prev) => prev || String(gRes.items[0].id));
      }
      setUsers(uRes.items || []);
      setPayments(pRes.items || []);
      setAudits(aRes.items || []);
      setSecEvents(sRes.items || []);
      setSessions(sessRes.items || []);
      setAttendance(attRes.items || []);
      setAttTotal(attRes.total || 0);
      setScanners(scnRes.items || []);
    } catch (err) {
      if (err instanceof ApiError && (err.status === 401 || err.status === 403)) {
        router.replace("/login");
      }
    } finally {
      setLoading(false);
    }
  }, [router, attGymId, attSearch, attMethod, attDate, attScanner]);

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

  function handleGymAction(g: (typeof gyms)[number], action: string) {
    if (action === "edit") {
      setEditingGymId(g.id);
      setEditGymName(g.name);
      setEditGymCity(g.city);
      setEditGymEmail(g.contact_email || "");
      setEditGymWebsite(g.website || "");
      return;
    }
    if (action === "suspend" || action === "activate") {
      const status = action === "suspend" ? "SUSPENDED" : "ACTIVE";
      void handleAction(() =>
        apiFetch(`/api/super-admin/gyms/${g.id}`, { method: "PATCH", body: JSON.stringify({ status }) })
      );
      return;
    }
    if (action === "deactivate") {
      if (!window.confirm(`Deactivate "${g.name}"? Gym admins and members will not be able to sign in.`)) return;
      void handleAction(() =>
        apiFetch(`/api/super-admin/gyms/${g.id}`, { method: "PATCH", body: JSON.stringify({ status: "DEACTIVATED" }) })
      );
      return;
    }
    if (action === "delete") {
      if (
        !window.confirm(
          `PERMANENTLY DELETE gym "${g.name}" along with all its admins, members, memberships, payments, visits, and scanners? This cannot be undone.`
        )
      ) {
        return;
      }
      void handleAction(() => apiFetch(`/api/super-admin/gyms/${g.id}`, { method: "DELETE" }));
    }
  }

  function handleUserAction(u: (typeof users)[number], action: string) {
    if (action === "approve") {
      void handleAction(() => apiFetch(`/api/super-admin/users/${u.id}/approve`, { method: "POST" }));
      return;
    }
    if (action === "activate" || action === "suspend" || action === "deactivate") {
      const status = action === "activate" ? "ACTIVE" : action === "suspend" ? "SUSPENDED" : "DEACTIVATED";
      void handleAction(() =>
        apiFetch(`/api/super-admin/users/${u.id}/status`, { method: "POST", body: JSON.stringify({ status }) })
      );
      return;
    }
    if (action === "reset_password") {
      void handleAction(() => apiFetch(`/api/super-admin/users/${u.id}/reset-password`, { method: "POST" }));
      return;
    }
    if (action === "make_admin" || action === "make_user") {
      const role = action === "make_admin" ? "ADMIN" : "USER";
      void handleAction(() =>
        apiFetch(`/api/super-admin/users/${u.id}/role`, {
          method: "POST",
          body: JSON.stringify({ role, gym_id: u.gym_id }),
        })
      );
      return;
    }
    if (action === "delete") {
      if (
        !window.confirm(
          `PERMANENTLY DELETE ${u.role} "${u.full_name}" (${u.email}) and their memberships/payments? This cannot be undone.`
        )
      ) {
        return;
      }
      void handleAction(() => apiFetch(`/api/super-admin/users/${u.id}`, { method: "DELETE" }));
    }
  }

  async function handleReauth(e: FormEvent) {
    e.preventDefault();
    await handleAction(async () => {
      const res = await apiFetch<{ reauth_minutes?: number }>("/api/auth/reauth", {
        method: "POST",
        body: JSON.stringify({ password: reauthPw, totp_code: reauthTotp }),
      });
      setReauthPw("");
      setReauthTotp("");
      await refreshSession({ silent: true });
      return {
        message: `Super Admin MFA re-authentication refreshed for ${res.reauth_minutes ?? 60} minutes.`,
      };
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
          <button type="button" className="quiet" onClick={() => void logout().then(() => router.replace("/login"))}>
            Sign out
          </button>
        </div>
      </div>

      {notice ? (
        <div
          className="notice arrive"
          data-tone={notice.tone}
          role="status"
          style={{ display: "flex", flexWrap: "wrap", alignItems: "center", justifyContent: "space-between", gap: ".6rem" }}
        >
          <span>{notice.text}</span>
          {notice.tone === "error" && notice.text.toLowerCase().includes("mfa") ? (
            <button type="button" className="pill-btn" onClick={() => setTab("settings")}>
              Open MFA Re-Auth
            </button>
          ) : null}
        </div>
      ) : null}

      <SessionStatusStrip onOpenReauth={() => setTab("settings")} />

      <div className="tab-strip" role="tablist">
        {(
          [
            ["dashboard", "Dashboard"],
            ["requests", `Account Requests (${dash.stats.pending_requests})`],
            ["gyms", `Gyms (${dash.stats.total_gyms})`],
            ["users", `Admins & Users (${users.length})`],
            ["attendance", `Attendance (${attTotal})`],
            ["scanners", `Scanners (${scanners.length})`],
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
                  <div className="hero-actions" style={{ marginTop: ".55rem" }}>
                    <select
                      aria-label={`Actions for gym ${g.name}`}
                      defaultValue=""
                      onChange={(e) => {
                        const action = e.target.value;
                        e.currentTarget.value = "";
                        if (action) handleGymAction(g, action);
                      }}
                    >
                      <option value="">Select action…</option>
                      <option value="edit">Edit Details</option>
                      {g.status === "ACTIVE" ? (
                        <option value="suspend">Suspend Gym</option>
                      ) : (
                        <option value="activate">Reactivate Gym</option>
                      )}
                      {g.status !== "DEACTIVATED" ? <option value="deactivate">Deactivate Gym</option> : null}
                      <option value="delete">Delete Permanently…</option>
                    </select>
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
            <form onSubmit={(e) => { e.preventDefault(); handleAction(() => apiFetch<{ message?: string }>("/api/super-admin/users", { method: "POST", body: JSON.stringify({ full_name: uName, email: uEmail, role: uRole, gym_id: Number(uGymId), send_invite_email: true }) }).then((res) => { setUName(""); setUEmail(""); return { message: res.message || "Account created in PENDING status. Approve to activate & dispatch setup link." }; })); }}>
              <div className="grid" style={{ marginTop: 0 }}>
                <label>Full name<input required value={uName} onChange={(e) => setUName(e.target.value)} /></label>
                <label>Email<input type="email" required value={uEmail} onChange={(e) => setUEmail(e.target.value)} /></label>
                <label>Role<select value={uRole} onChange={(e) => setURole(e.target.value as "ADMIN" | "USER")}><option value="ADMIN">ADMIN</option><option value="USER">USER</option></select></label>
                <label>Gym<select value={uGymId} onChange={(e) => setUGymId(e.target.value)}>{gyms.map((g) => <option key={g.id} value={g.id}>{g.name}</option>)}</select></label>
              </div>
              <button type="submit">Create (Pending Approval)</button>
            </form>
          </section>

          <section className="card records">
            <h2>All Platform Accounts</h2>
            <div className="scroll">
              <table>
                <thead><tr><th>Name</th><th>Email</th><th>Role</th><th>Gym</th><th>Logins</th><th>Status</th><th>Actions</th></tr></thead>
                <tbody>
                  {users.map((u) => (
                    <tr key={u.id}>
                      <td>{u.full_name}</td>
                      <td>{u.email}</td>
                      <td><code>{u.role}</code></td>
                      <td>{u.gym_name || "Platform"}</td>
                      <td><code>{u.login_count ?? 0}</code></td>
                      <td><span className={`badge ${accountBadgeClass(u.status)}`}>{u.status}</span></td>
                      <td>
                        {u.role === "SUPER_ADMIN" ? (
                          <span className="hint">Protected Super Admin</span>
                        ) : (
                          <select
                            aria-label={`Actions for ${u.full_name}`}
                            defaultValue=""
                            onChange={(e) => {
                              const action = e.target.value;
                              e.currentTarget.value = "";
                              if (action) handleUserAction(u, action);
                            }}
                          >
                            <option value="">Select action…</option>
                            {u.status === "PENDING" ? <option value="approve">Approve (Activate &amp; Send Setup)</option> : null}
                            {u.status !== "ACTIVE" && u.status !== "PENDING" ? <option value="activate">Reactivate</option> : null}
                            {u.status === "ACTIVE" ? <option value="suspend">Suspend</option> : null}
                            {u.status !== "DEACTIVATED" ? <option value="deactivate">Deactivate</option> : null}
                            {u.status === "ACTIVE" ? <option value="reset_password">Reset Password</option> : null}
                            {u.role === "USER" && u.gym_id ? <option value="make_admin">Promote to ADMIN</option> : null}
                            {u.role === "ADMIN" && u.gym_id ? <option value="make_user">Change to USER</option> : null}
                            <option value="delete">Delete Permanently…</option>
                          </select>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </>
      )}

      {tab === "attendance" && (
        <section className="card records">
          <div className="record-heading">
            <h2>Cross-Gym Attendance ({attTotal})</h2>
            <div className="filters">
              <select value={attGymId} onChange={(e) => setAttGymId(e.target.value)}>
                <option value="">All gyms</option>
                {gyms.map((g) => <option key={g.id} value={g.id}>{g.name}</option>)}
              </select>
              <input type="search" placeholder="Member name/code…" value={attSearch} onChange={(e) => setAttSearch(e.target.value)} />
              <input type="date" value={attDate} onChange={(e) => setAttDate(e.target.value)} />
              <select value={attMethod} onChange={(e) => setAttMethod(e.target.value)}>
                <option value="">All methods</option>
                <option value="QR">QR</option>
                <option value="MEMBER_ID">MEMBER_ID</option>
                <option value="BIOMETRIC">BIOMETRIC</option>
              </select>
              <input type="search" placeholder="Scanner ID…" value={attScanner} onChange={(e) => setAttScanner(e.target.value)} />
            </div>
          </div>
          <div className="scroll">
            <table>
              <thead><tr><th>Gym</th><th>Member</th><th>Member ID</th><th>Date</th><th>Time</th><th>Method</th><th>Scanner</th></tr></thead>
              <tbody>
                {attendance.length ? attendance.map((a) => (
                  <tr key={a.id}>
                    <td>{a.gym_name}</td><td>{a.member_name}</td><td><code>{a.member_code}</code></td>
                    <td>{a.visit_day}</td><td>{a.time_label}</td><td><code>{a.method}</code></td><td><code>{a.scanner_device}</code></td>
                  </tr>
                )) : <tr><td colSpan={7}>No matching attendance records.</td></tr>}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {tab === "scanners" && (
        <div className="grid">
          <section className="card">
            <h2>Register Scanner Device</h2>
            <p>Scan the generated QR code with a phone, copy/open the pairing link, or send it directly to an email inbox logged in on the entrance device.</p>
            <form onSubmit={(e) => {
              e.preventDefault();
              handleAction(async () => {
                const res = await apiFetch<{
                  scanner: { id: number; device_identifier: string };
                  scanner_id: number;
                  pairing_token: string;
                  pairing_url: string;
                  emailed_to?: string;
                  pairing_expires_at: string;
                }>("/api/super-admin/scanners", {
                  method: "POST",
                  body: JSON.stringify({ gym_id: Number(scnGymId), device_name: scnName, device_type: scnType, send_to_email: scnEmail }),
                });
                setScnName("");
                setScnEmail("");
                setPairNotice({
                  scanner_id: res.scanner_id || res.scanner.id,
                  device_identifier: res.scanner.device_identifier,
                  pairing_token: res.pairing_token,
                  pairing_url: res.pairing_url,
                  emailed_to: res.emailed_to,
                  expires_at: res.pairing_expires_at,
                });
                return {
                  message: res.emailed_to
                    ? `Scanner ${res.scanner.device_identifier} registered & pairing link emailed to ${res.emailed_to}.`
                    : `Scanner ${res.scanner.device_identifier} registered. Scan QR or open link to connect.`,
                };
              });
            }}>
              <label>Gym<select value={scnGymId} onChange={(e) => setScnGymId(e.target.value)}>{gyms.map((g) => <option key={g.id} value={g.id}>{g.name}</option>)}</select></label>
              <label>Device name<input required placeholder="Entrance Phone" value={scnName} onChange={(e) => setScnName(e.target.value)} /></label>
              <label>Device type
                <select value={scnType} onChange={(e) => setScnType(e.target.value as typeof scnType)}>
                  <option value="PHONE">PHONE</option>
                  <option value="QR_HARDWARE">QR_HARDWARE</option>
                  <option value="BIOMETRIC_HARDWARE">BIOMETRIC_HARDWARE</option>
                  <option value="NFC_HARDWARE">NFC_HARDWARE</option>
                </select>
              </label>
              <label>Send pairing link to email (optional)<input type="email" placeholder="entrance-device@gmail.com" value={scnEmail} onChange={(e) => setScnEmail(e.target.value)} /></label>
              <button type="submit">Register &amp; Generate Connect Link</button>
            </form>
            {pairNotice ? (
              <ScannerPairingPanel
                pairNotice={pairNotice}
                onSendEmail={async (scannerId, email, publicBaseUrl) => {
                  await handleAction(async () => {
                    const res = await apiFetch<{
                      scanner_id: number;
                      device_identifier: string;
                      pairing_token: string;
                      pairing_url: string;
                      emailed_to?: string;
                      pairing_expires_at: string;
                    }>(`/api/super-admin/scanners/${scannerId}/pair-token`, {
                      method: "POST",
                      body: JSON.stringify({ send_to_email: email, public_base_url: publicBaseUrl }),
                    });
                    setPairNotice({
                      scanner_id: res.scanner_id || scannerId,
                      device_identifier: res.device_identifier,
                      pairing_token: res.pairing_token,
                      pairing_url: res.pairing_url,
                      emailed_to: res.emailed_to,
                      expires_at: res.pairing_expires_at,
                    });
                    return { message: `Pairing link emailed to ${email}.` };
                  });
                }}
              />
            ) : null}
          </section>
          <section className="card">
            <h2>Scanner Fleet</h2>
            <div className="zone-list">
              {scanners.length ? scanners.map((s) => (
                <article className="card" style={{ background: "#120e10", padding: ".85rem" }} key={s.id}>
                  <div className="record-heading">
                    <strong>{s.device_identifier} · {s.device_name}</strong>
                    <span className={`badge ${s.status === "ACTIVE" ? "ok-badge" : "expired"}`}>{s.status}</span>
                  </div>
                  <p style={{ margin: ".3rem 0", fontSize: ".88rem" }}>
                    {s.gym_name} · <code>{s.device_type}</code> · {s.paired ? "Paired" : "Unpaired"} · Last seen: {s.last_seen_at ? s.last_seen_at.slice(0, 16) : "Never"}
                  </p>
                  <div className="hero-actions" style={{ marginTop: ".45rem" }}>
                    <button type="button" className="quiet pill-btn" onClick={() => handleAction(async () => {
                      const res = await apiFetch<{
                        scanner_id: number;
                        device_identifier: string;
                        pairing_token: string;
                        pairing_url: string;
                        pairing_expires_at: string;
                      }>(`/api/super-admin/scanners/${s.id}/pair-token`, { method: "POST" });
                      setPairNotice({
                        scanner_id: res.scanner_id || s.id,
                        device_identifier: res.device_identifier,
                        pairing_token: res.pairing_token,
                        pairing_url: res.pairing_url,
                        expires_at: res.pairing_expires_at,
                      });
                      return { message: `New connect QR & link generated for ${res.device_identifier}.` };
                    })}>Pair / Show QR &amp; Link</button>
                    {s.status === "ACTIVE" ? (
                      <>
                        <button type="button" className="quiet pill-btn" onClick={() => handleAction(() => apiFetch(`/api/super-admin/scanners/${s.id}`, { method: "PATCH", body: JSON.stringify({ status: "SUSPENDED" }) }))}>Suspend</button>
                        <button type="button" className="quiet pill-btn" onClick={() => handleAction(() => apiFetch(`/api/super-admin/scanners/${s.id}`, { method: "PATCH", body: JSON.stringify({ status: "REVOKED" }) }))}>Revoke</button>
                      </>
                    ) : (
                      <button type="button" className="quiet pill-btn" onClick={() => handleAction(() => apiFetch(`/api/super-admin/scanners/${s.id}`, { method: "PATCH", body: JSON.stringify({ status: "ACTIVE" }) }))}>Activate</button>
                    )}
                  </div>
                </article>
              )) : <p>No scanner devices registered.</p>}
            </div>
          </section>
        </div>
      )}

      {tab === "payments" && (
        <section className="card records">
          <h2>Platform Payments</h2>
          <div className="scroll">
            <table>
              <thead><tr><th>Gym</th><th>Member</th><th>Amount</th><th>Status</th><th>Date</th><th>Action</th></tr></thead>
              <tbody>
                {payments.map((p) => {
                  const isPartial = p.status === "confirmed" && (p.plan_price_snapshot || 0) > 0 && p.amount < (p.plan_price_snapshot || 0);
                  return (
                    <tr key={p.id}>
                      <td>{p.gym_name}</td>
                      <td>{p.full_name}</td>
                      <td>
                        ₹{p.amount.toLocaleString("en-IN")}
                        {isPartial ? (
                          <div style={{ fontSize: ".75rem", color: "var(--warn)" }}>
                            of ₹{(p.plan_price_snapshot || 0).toLocaleString("en-IN")}
                          </div>
                        ) : null}
                      </td>
                      <td><span className={`badge ${paymentRowBadgeClass(p.status, p.amount, p.plan_price_snapshot)}`}>{isPartial ? "partial" : p.status}</span></td>
                      <td>{p.paid_at}</td>
                      <td>{p.status === "confirmed" ? <button type="button" className="quiet pill-btn" onClick={() => handleAction(() => apiFetch(`/api/super-admin/payments/${p.id}/refund`, { method: "POST", body: JSON.stringify({}) }))}>Refund</button> : "—"}</td>
                    </tr>
                  );
                })}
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
          <p>
            Sensitive operations (approving/suspending/deleting users or gyms, role changes, refunds, password resets)
            require MFA verification within the last {authUser?.mfa_reauth_minutes ?? 60} minutes.
          </p>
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
