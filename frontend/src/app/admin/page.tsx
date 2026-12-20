"use client";

import jsQR from "jsqr";
import { useRouter } from "next/navigation";
import { ChangeEvent, FormEvent, useCallback, useEffect, useState } from "react";
import { useAuth } from "@/components/AuthProvider";
import { AttendanceChart, ChartDay } from "@/components/AttendanceChart";
import { DonutGauge } from "@/components/DonutGauge";
import { MemberQrCode } from "@/components/MemberQrCode";
import { PasswordInput } from "@/components/PasswordInput";
import {
  accountBadgeClass,
  membershipBadgeClass,
  paymentRowBadgeClass,
  PaymentStatusBadge,
  PaymentSummary,
} from "@/components/PaymentStatusBadge";
import { ScannerPairingPanel, ScannerPairNotice } from "@/components/ScannerPairingPanel";
import { SessionStatusStrip } from "@/components/SessionStatusStrip";
import { PortalSkeleton } from "@/components/Skeleton";
import { TiltCard } from "@/components/TiltCard";
import { ApiError, apiFetch } from "@/lib/api";

interface AdminDashboard {
  admin: { id: number; email: string; full_name: string };
  gym: {
    id: number;
    slug: string;
    name: string;
    city: string;
    address: string;
    phone: string;
    email: string;
    contact_email: string;
    website: string;
  };
  stats: {
    total_members: number;
    active_memberships: number;
    active_rate: number;
    expiring_soon: number;
    today_checkins: number;
    pending_payments_amount: number;
    net_revenue: number;
  };
  chart: ChartDay[];
  peak_hours: Array<{ slot: string; label: string; count: number }>;
}

interface GymMemberItem {
  id: number;
  email: string;
  full_name: string;
  phone: string;
  code: string;
  account_status: string;
  login_count?: number;
  membership_status: string;
  plan: string;
  expires_at: string;
  has_qr_pass: boolean;
  qr_version: number;
  payment_summary?: PaymentSummary;
}

interface PlanItem {
  id: number;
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

interface PaymentItem {
  id: number;
  user_id: number;
  full_name: string;
  code: string;
  amount: number;
  method: string;
  status: string;
  reference: string;
  plan_name: string;
  plan_price_snapshot?: number;
  paid_at: string;
}

interface AttendanceItem {
  id: number;
  member_name: string;
  member_code: string;
  visit_day: string;
  checked_in_at: string;
  time_label: string;
  method: string;
  source_type: string;
  scanner_device: string;
}

interface ScannerItem {
  id: number;
  device_identifier: string;
  device_type: string;
  device_name: string;
  paired: boolean;
  status: string;
  last_seen_at: string;
  created_at: string;
}

type AdminTab = "dashboard" | "members" | "scanner" | "attendance" | "devices" | "plans" | "payments" | "settings";

export default function AdminPortalPage() {
  const router = useRouter();
  const { logout } = useAuth();
  const [dash, setDash] = useState<AdminDashboard | null>(null);
  const [tab, setTab] = useState<AdminTab>("dashboard");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [notice, setNotice] = useState<{ text: string; tone: "success" | "error" | "info" } | null>(null);

  // Members paginated list
  const [members, setMembers] = useState<GymMemberItem[]>([]);
  const [memberTotal, setMemberTotal] = useState(0);
  const [memberPage, setMemberPage] = useState(1);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");

  // Attendance log & Scanner devices
  const [attendance, setAttendance] = useState<AttendanceItem[]>([]);
  const [attTotal, setAttTotal] = useState(0);
  const [attPage, setAttPage] = useState(1);
  const [attSearch, setAttSearch] = useState("");
  const [attMethod, setAttMethod] = useState("");
  const [attFrom, setAttFrom] = useState("");
  const [attTo, setAttTo] = useState("");
  const [attScanner, setAttScanner] = useState("");
  const [scanners, setScanners] = useState<ScannerItem[]>([]);
  const [scnName, setScnName] = useState("");
  const [scnType, setScnType] = useState<"PHONE" | "QR_HARDWARE" | "BIOMETRIC_HARDWARE" | "NFC_HARDWARE">("PHONE");
  const [scnEmail, setScnEmail] = useState("");
  const [pairNotice, setPairNotice] = useState<ScannerPairNotice | null>(null);

  // Create member
  const [newName, setNewName] = useState("");
  const [newEmail, setNewEmail] = useState("");
  const [newPhone, setNewPhone] = useState("");
  const [newCode, setNewCode] = useState("");
  const [newPlanSlug, setNewPlanSlug] = useState("basic");
  const [newPayAmt, setNewPayAmt] = useState("1999");

  // Scanner
  const [scanInput, setScanInput] = useState("");
  const [scanResult, setScanResult] = useState<{
    access: { granted: boolean; reason: string; signature_valid: boolean | null; checked_in_today: boolean };
    qr_payload: string;
    qr_version: number;
    profile: { id: number; code: string; full_name: string; plan: string; expires_at: string; membership_status: string };
  } | null>(null);

  // Plans & Payments
  const [plans, setPlans] = useState<PlanItem[]>([]);
  const [payments, setPayments] = useState<PaymentItem[]>([]);
  const [payUserId, setPayUserId] = useState("");
  const [payAmount, setPayAmount] = useState("1999");
  const [payKind, setPayKind] = useState<"other" | "renewal">("other");
  const [payMethod, setPayMethod] = useState("UPI");
  const [payStatus, setPayStatus] = useState<"confirmed" | "pending">("confirmed");
  const [payRef, setPayRef] = useState("");

  // Gym settings & Password
  const [gymName, setGymName] = useState("");
  const [gymCity, setGymCity] = useState("");
  const [gymAddress, setGymAddress] = useState("");
  const [gymPhone, setGymPhone] = useState("");
  const [gymContactEmail, setGymContactEmail] = useState("");
  const [gymWebsite, setGymWebsite] = useState("");
  const [curPw, setCurPw] = useState("");
  const [newPw, setNewPw] = useState("");

  const loadDashboard = useCallback(async () => {
    try {
      const [d, pRes, payRes] = await Promise.all([
        apiFetch<AdminDashboard>("/api/admin/dashboard", { cache: "no-store" }),
        apiFetch<{ plans: PlanItem[] }>("/api/admin/plans", { cache: "no-store" }),
        apiFetch<{ items: PaymentItem[] }>("/api/admin/payments?page=1&page_size=25", { cache: "no-store" }),
      ]);
      setDash(d);
      setPlans(pRes.plans || []);
      setPayments(payRes.items || []);
      setGymName(d.gym.name);
      setGymCity(d.gym.city);
      setGymAddress(d.gym.address);
      setGymPhone(d.gym.phone);
      setGymContactEmail(d.gym.contact_email || d.gym.email || "");
      setGymWebsite(d.gym.website || "");
    } catch (err) {
      if (err instanceof ApiError && (err.status === 401 || err.status === 403)) {
        router.replace("/login");
      }
    } finally {
      setLoading(false);
    }
  }, [router]);

  const loadMembers = useCallback(async () => {
    try {
      const qs = new URLSearchParams({ page: String(memberPage), page_size: "15" });
      if (search.trim()) qs.set("search", search.trim());
      if (statusFilter) qs.set("status", statusFilter);
      const res = await apiFetch<{ total: number; items: GymMemberItem[] }>(`/api/admin/members?${qs}`, { cache: "no-store" });
      setMembers(res.items || []);
      setMemberTotal(res.total || 0);
    } catch {
      // handled by auth guard
    }
  }, [memberPage, search, statusFilter]);

  const loadAttendance = useCallback(async () => {
    try {
      const qs = new URLSearchParams({ page: String(attPage), page_size: "20" });
      if (attSearch.trim()) qs.set("search", attSearch.trim());
      if (attMethod) qs.set("method", attMethod);
      if (attFrom) qs.set("from_date", attFrom);
      if (attTo) qs.set("to_date", attTo);
      if (attScanner.trim()) qs.set("scanner_device_id", attScanner.trim());
      const res = await apiFetch<{ total: number; items: AttendanceItem[] }>(`/api/admin/attendance?${qs}`, { cache: "no-store" });
      setAttendance(res.items || []);
      setAttTotal(res.total || 0);
    } catch {
      // handled by auth guard
    }
  }, [attPage, attSearch, attMethod, attFrom, attTo, attScanner]);

  const loadScanners = useCallback(async () => {
    try {
      const res = await apiFetch<{ items: ScannerItem[] }>("/api/admin/scanners", { cache: "no-store" });
      setScanners(res.items || []);
    } catch {
      // handled by auth guard
    }
  }, []);

  useEffect(() => {
    loadDashboard();
  }, [loadDashboard]);

  useEffect(() => {
    if (dash) {
      loadMembers();
      loadAttendance();
      loadScanners();
    }
  }, [dash, loadMembers, loadAttendance, loadScanners]);

  async function handleCreateMember(e: FormEvent) {
    e.preventDefault();
    setSaving(true);
    setNotice(null);
    try {
      const res = await apiFetch<{ full_name: string; code: string; message?: string }>("/api/admin/members", {
        method: "POST",
        body: JSON.stringify({
          full_name: newName,
          email: newEmail,
          phone: newPhone,
          member_code: newCode,
          plan_slug: newPlanSlug,
          payment_amount: Number(newPayAmt || 0),
          send_setup_email: true,
        }),
      });
      setNewName("");
      setNewEmail("");
      setNewPhone("");
      setNewCode("");
      setNotice({
        text: res.message || `Created member ${res.full_name} (${res.code}) in PENDING status. Approve to activate.`,
        tone: "success",
      });
      await Promise.all([loadDashboard(), loadMembers()]);
    } catch (err) {
      setNotice({ text: err instanceof ApiError ? err.message : "Could not create member.", tone: "error" });
    } finally {
      setSaving(false);
    }
  }

  async function handleMemberStatus(userId: number, status: "ACTIVE" | "SUSPENDED" | "DEACTIVATED") {
    setSaving(true);
    try {
      const res = await apiFetch<{ message: string }>(`/api/admin/members/${userId}/status`, {
        method: "POST",
        body: JSON.stringify({ status }),
      });
      setNotice({ text: res.message, tone: "success" });
      await loadMembers();
    } catch (err) {
      setNotice({ text: err instanceof ApiError ? err.message : "Status update failed.", tone: "error" });
    } finally {
      setSaving(false);
    }
  }

  async function handleMemberAction(m: GymMemberItem, action: string) {
    if (action === "payment") {
      setPayUserId(String(m.id));
      if (m.payment_summary && m.payment_summary.pending_amount > 0) {
        setPayAmount(String(m.payment_summary.pending_amount));
        setPayKind("other");
      } else {
        setPayAmount(String(m.payment_summary?.plan_amount || 1999));
        setPayKind("renewal");
      }
      setTab("payments");
      return;
    }
    if (action === "approve") {
      setSaving(true);
      setNotice(null);
      try {
        const res = await apiFetch<{ message: string }>(`/api/admin/members/${m.id}/approve`, { method: "POST" });
        setNotice({ text: res.message, tone: "success" });
        await loadMembers();
      } catch (err) {
        setNotice({ text: err instanceof ApiError ? err.message : "Approval failed.", tone: "error" });
      } finally {
        setSaving(false);
      }
      return;
    }
    if (action === "activate" || action === "suspend" || action === "deactivate") {
      const status = action === "activate" ? "ACTIVE" : action === "suspend" ? "SUSPENDED" : "DEACTIVATED";
      await handleMemberStatus(m.id, status);
      return;
    }
    if (action === "delete") {
      if (
        !window.confirm(
          `PERMANENTLY DELETE member "${m.full_name}" (${m.code}) and their membership/payment records? This cannot be undone.`
        )
      ) {
        return;
      }
    }
    setSaving(true);
    setNotice(null);
    try {
      if (action === "reset_password") {
        const res = await apiFetch<{ message: string }>(`/api/admin/members/${m.id}/reset-password`, { method: "POST" });
        setNotice({ text: res.message, tone: "success" });
      } else if (action === "regen_qr") {
        const res = await apiFetch<{ message: string }>(`/api/admin/members/${m.id}/qr/regenerate`, { method: "POST" });
        setNotice({ text: res.message, tone: "success" });
        await loadMembers();
      } else if (action === "delete") {
        const res = await apiFetch<{ message: string }>(`/api/admin/members/${m.id}`, { method: "DELETE" });
        setNotice({ text: res.message, tone: "success" });
        await Promise.all([loadDashboard(), loadMembers()]);
      }
    } catch (err) {
      setNotice({ text: err instanceof ApiError ? err.message : "Member action failed.", tone: "error" });
    } finally {
      setSaving(false);
    }
  }

  async function handleScan(raw: string, autoCheckIn = false) {
    setSaving(true);
    setNotice(null);
    try {
      const res = await apiFetch<NonNullable<typeof scanResult>>("/api/admin/qr/scan", {
        method: "POST",
        body: JSON.stringify({ payload: raw, auto_check_in: autoCheckIn }),
      });
      setScanResult(res);
      setNotice({ text: `${res.profile.full_name}: ${res.access.reason}`, tone: res.access.granted ? "success" : "error" });
      if (autoCheckIn) await loadDashboard();
    } catch (err) {
      setScanResult(null);
      setNotice({ text: err instanceof ApiError ? err.message : "Scan verification failed.", tone: "error" });
    } finally {
      setSaving(false);
    }
  }

  async function handleQrImage(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    const url = URL.createObjectURL(file);
    const img = new Image();
    img.onload = () => {
      URL.revokeObjectURL(url);
      const canvas = document.createElement("canvas");
      canvas.width = img.naturalWidth;
      canvas.height = img.naturalHeight;
      const ctx = canvas.getContext("2d");
      if (!ctx) return;
      ctx.drawImage(img, 0, 0);
      const frame = ctx.getImageData(0, 0, canvas.width, canvas.height);
      const decoded = jsQR(frame.data, frame.width, frame.height);
      if (decoded?.data) handleScan(decoded.data, false);
      else setNotice({ text: "No QR found in image.", tone: "error" });
    };
    img.src = url;
  }

  async function handleRecordPayment(e: FormEvent) {
    e.preventDefault();
    setSaving(true);
    setNotice(null);
    try {
      const res = await apiFetch<{ message: string }>("/api/admin/payments", {
        method: "POST",
        body: JSON.stringify({
          user_id: Number(payUserId),
          amount: Number(payAmount),
          method: payMethod,
          status: payStatus,
          reference: payRef,
          kind: payKind,
        }),
      });
      setPayRef("");
      setNotice({ text: res.message, tone: "success" });
      await Promise.all([loadDashboard(), loadMembers()]);
    } catch (err) {
      setNotice({ text: err instanceof ApiError ? err.message : "Could not record payment.", tone: "error" });
    } finally {
      setSaving(false);
    }
  }

  async function handleLogout() {
    await logout(false);
    router.replace("/login");
  }

  if (loading || !dash) return <PortalSkeleton title="Loading gym admin workspace…" />;

  return (
    <div className="wrap section desk">
      <div className="banner-frame portal-banner" style={{ marginTop: 0, marginBottom: "1.25rem", minHeight: "9rem" }}>
        <img src="/images/portal-gym-bg.jpg" alt="Admin workspace backdrop" />
        <div className="desk-heading" style={{ width: "100%" }}>
          <div>
            <p className="eyebrow" style={{ marginBottom: ".25rem" }}>
              GYM ADMIN WORKSPACE &middot; {dash.gym.name}
            </p>
            <h1 style={{ fontSize: "clamp(1.9rem, 4.5vw, 3rem)", margin: 0 }}>{dash.gym.name}</h1>
          </div>
          <div className="staff-actions">
            <span>{dash.admin.email}</span>
            <button type="button" className="quiet" onClick={handleLogout}>Sign out</button>
          </div>
        </div>
      </div>

      {notice ? <p className="notice arrive" data-tone={notice.tone} role="status">{notice.text}</p> : null}

      <SessionStatusStrip />

      <div className="tab-strip" role="tablist">
        {(
          [
            ["dashboard", "Dashboard"],
            ["members", `Members (${dash.stats.total_members})`],
            ["scanner", "QR Check-In"],
            ["attendance", `Attendance (${attTotal})`],
            ["devices", `Scanners (${scanners.length})`],
            ["plans", `Plans (${plans.length})`],
            ["payments", "Payments"],
            ["settings", "Gym Settings & Security"],
          ] as Array<[AdminTab, string]>
        ).map(([k, lbl]) => (
          <button key={k} type="button" role="tab" aria-selected={tab === k} onClick={() => setTab(k)}>
            {lbl}
          </button>
        ))}
      </div>

      {tab === "dashboard" && (
        <>
          <div className="stats-4">
            <div><span>Total Members</span><strong>{dash.stats.total_members}</strong></div>
            <div><span>Active Memberships</span><strong>{dash.stats.active_memberships}</strong></div>
            <div><span>Today Check-Ins</span><strong>{dash.stats.today_checkins}</strong></div>
            <div><span>Gym Net Revenue</span><strong>₹{dash.stats.net_revenue.toLocaleString("en-IN")}</strong></div>
          </div>
          <div className="command-grid">
            <AttendanceChart heading="7-Day Gym Check-Ins" series={dash.chart} />
            <TiltCard className="card command-donut-card">
              <DonutGauge percent={dash.stats.active_rate} label="Active Rate" sublabel={`${dash.stats.active_memberships}/${dash.stats.total_members}`} />
            </TiltCard>
            <section className="card activity">
              <h2>Peak Windows</h2>
              <ul className="chart chart-5">
                {dash.peak_hours.map((b) => (
                  <li key={b.slot}><span>{b.count}</span><time>{b.label}</time></li>
                ))}
              </ul>
            </section>
          </div>
        </>
      )}

      {tab === "members" && (
        <>
          <section className="card" style={{ marginTop: "1rem" }}>
            <h2>Add Gym Member</h2>
            <form onSubmit={handleCreateMember}>
              <div className="grid" style={{ marginTop: 0 }}>
                <label>Full name<input required value={newName} onChange={(e) => setNewName(e.target.value)} /></label>
                <label>Email<input type="email" required value={newEmail} onChange={(e) => setNewEmail(e.target.value)} /></label>
                <label>Phone<input value={newPhone} onChange={(e) => setNewPhone(e.target.value)} /></label>
                <label>Member code (optional)<input value={newCode} onChange={(e) => setNewCode(e.target.value)} placeholder="TMF-101" /></label>
                <label>Plan<select value={newPlanSlug} onChange={(e) => setNewPlanSlug(e.target.value)}>{plans.map((p) => <option key={p.slug} value={p.slug}>{p.name} (₹{p.price})</option>)}</select></label>
                <label>Initial payment (₹)<input type="number" min={0} value={newPayAmt} onChange={(e) => setNewPayAmt(e.target.value)} /></label>
              </div>
              <button type="submit" disabled={saving}>{saving ? "Creating…" : "Create member (Pending approval)"}</button>
            </form>
          </section>

          <section className="card records">
            <div className="record-heading">
              <h2>Gym Members ({memberTotal})</h2>
              <div className="filters">
                <input type="search" placeholder="Search name, email, code…" value={search} onChange={(e) => { setSearch(e.target.value); setMemberPage(1); }} />
                <select value={statusFilter} onChange={(e) => { setStatusFilter(e.target.value); setMemberPage(1); }}>
                  <option value="">All account statuses</option>
                  <option value="ACTIVE">ACTIVE</option>
                  <option value="PENDING">PENDING</option>
                  <option value="SUSPENDED">SUSPENDED</option>
                  <option value="DEACTIVATED">DEACTIVATED</option>
                </select>
              </div>
            </div>
            <div className="scroll">
              <table>
                <thead><tr><th>Member</th><th>Code</th><th>Plan</th><th>Payment</th><th>Account</th><th>Membership</th><th>Logins</th><th>QR</th><th>Actions</th></tr></thead>
                <tbody>
                  {members.map((m) => (
                    <tr key={m.id}>
                      <td><strong>{m.full_name}</strong><div style={{ fontSize: ".78rem", color: "var(--muted)" }}>{m.email}</div></td>
                      <td><code>{m.code}</code></td>
                      <td>{m.plan} ({m.expires_at})</td>
                      <td>
                        <PaymentStatusBadge summary={m.payment_summary} />
                        {m.payment_summary && m.payment_summary.plan_amount > 0 ? (
                          <div style={{ fontSize: ".75rem", color: "var(--muted)", marginTop: ".18rem" }}>
                            Paid ₹{m.payment_summary.paid_amount.toLocaleString("en-IN")} / ₹{m.payment_summary.plan_amount.toLocaleString("en-IN")}
                          </div>
                        ) : null}
                        {m.payment_summary &&
                        m.payment_summary.pending_amount > 0 &&
                        m.payment_summary.grace_deadline ? (
                          <div
                            style={{
                              fontSize: ".72rem",
                              marginTop: ".12rem",
                              color: m.payment_summary.grace_expired ? "#ff6b7a" : "#fbbf24",
                            }}
                          >
                            {m.payment_summary.grace_expired
                              ? `Overdue past ${m.payment_summary.grace_deadline}`
                              : `7d due ${m.payment_summary.grace_deadline} (${Math.max(0, m.payment_summary.grace_days_left ?? 0)}d left)`}
                          </div>
                        ) : null}
                      </td>
                      <td><span className={`badge ${accountBadgeClass(m.account_status)}`}>{m.account_status}</span></td>
                      <td><span className={`badge ${membershipBadgeClass(m.membership_status)}`}>{m.membership_status}</span></td>
                      <td><code>{m.login_count ?? 0}</code></td>
                      <td>{m.has_qr_pass ? `v${m.qr_version}` : "Pending"}</td>
                      <td>
                        <select
                          aria-label={`Actions for member ${m.full_name}`}
                          defaultValue=""
                          disabled={saving}
                          onChange={(e) => {
                            const action = e.target.value;
                            e.currentTarget.value = "";
                            if (action) void handleMemberAction(m, action);
                          }}
                        >
                          <option value="">Select action…</option>
                          <option value="payment">Record Payment</option>
                          {m.account_status === "PENDING" ? <option value="approve">Approve (Activate &amp; Send Setup)</option> : null}
                          {m.account_status !== "ACTIVE" && m.account_status !== "PENDING" ? <option value="activate">Reactivate</option> : null}
                          {m.account_status === "ACTIVE" ? <option value="suspend">Suspend</option> : null}
                          {m.account_status !== "DEACTIVATED" ? <option value="deactivate">Deactivate</option> : null}
                          {m.account_status === "ACTIVE" ? <option value="reset_password">Reset Password</option> : null}
                          <option value="regen_qr">Regenerate QR Pass</option>
                          <option value="delete">Delete Permanently…</option>
                        </select>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="hero-actions" style={{ marginTop: "1rem" }}>
              <button type="button" className="quiet pill-btn" disabled={memberPage <= 1} onClick={() => setMemberPage((p) => p - 1)}>Prev</button>
              <span>Page {memberPage}</span>
              <button type="button" className="quiet pill-btn" disabled={memberPage * 15 >= memberTotal} onClick={() => setMemberPage((p) => p + 1)}>Next</button>
            </div>
          </section>
        </>
      )}

      {tab === "scanner" && (
        <div className="grid">
          <section className="card">
            <h2>QR Pass Verification &amp; Check-In</h2>
            <form onSubmit={(e) => { e.preventDefault(); handleScan(scanInput, true); }}>
              <label>Member code or signed QR payload<input value={scanInput} onChange={(e) => setScanInput(e.target.value)} required /></label>
              <div className="check-actions">
                <button type="submit" disabled={saving}>Verify &amp; Check In</button>
                <button type="button" className="quiet" disabled={saving} onClick={() => handleScan(scanInput, false)}>Lookup only</button>
                <label className="quiet pill-btn" style={{ margin: 0, cursor: "pointer" }}>
                  Upload QR PNG/JPG<input type="file" accept="image/*" onChange={handleQrImage} style={{ display: "none" }} />
                </label>
              </div>
            </form>
          </section>
          {scanResult ? (
            <section className="card">
              <div className="record-heading">
                <h2>{scanResult.profile.full_name}</h2>
                <span className={`badge ${scanResult.access.granted ? "ok-badge" : "expired"}`}>{scanResult.access.granted ? "GRANTED" : "DENIED"}</span>
              </div>
              <p>{scanResult.access.reason}</p>
              {scanResult.qr_payload ? (
                <div className="member-card"><MemberQrCode value={scanResult.qr_payload} code={scanResult.profile.code} memberName={scanResult.profile.full_name} size={150} label={`Pass v${scanResult.qr_version}`} /></div>
              ) : null}
              <button type="button" className="quiet pill-btn" style={{ marginTop: ".75rem" }} onClick={() => apiFetch(`/api/admin/members/${scanResult.profile.id}/qr/regenerate`, { method: "POST" }).then((r: unknown) => { const res = r as { message: string }; setNotice({ text: res.message, tone: "success" }); handleScan(scanResult.profile.code, false); })}>
                Regenerate member QR
              </button>
            </section>
          ) : null}
        </div>
      )}

      {tab === "attendance" && (
        <section className="card records" style={{ marginTop: "1rem" }}>
          <div className="record-heading">
            <h2>Gym Attendance ({attTotal})</h2>
            <div className="filters">
              <input type="search" placeholder="Member name or code…" value={attSearch} onChange={(e) => { setAttSearch(e.target.value); setAttPage(1); }} />
              <input type="date" value={attFrom} onChange={(e) => { setAttFrom(e.target.value); setAttPage(1); }} />
              <input type="date" value={attTo} onChange={(e) => { setAttTo(e.target.value); setAttPage(1); }} />
              <select value={attMethod} onChange={(e) => { setAttMethod(e.target.value); setAttPage(1); }}>
                <option value="">All methods</option>
                <option value="QR">QR</option>
                <option value="MEMBER_ID">MEMBER_ID</option>
                <option value="BIOMETRIC">BIOMETRIC</option>
              </select>
              <input type="search" placeholder="Scanner ID…" value={attScanner} onChange={(e) => { setAttScanner(e.target.value); setAttPage(1); }} />
            </div>
          </div>
          <div className="scroll">
            <table>
              <thead><tr><th>Date</th><th>Time</th><th>Member</th><th>Code</th><th>Method</th><th>Scanner</th></tr></thead>
              <tbody>
                {attendance.length ? attendance.map((a) => (
                  <tr key={a.id}>
                    <td>{a.visit_day}</td>
                    <td>{a.time_label}</td>
                    <td>{a.member_name}</td>
                    <td><code>{a.member_code}</code></td>
                    <td><code>{a.method}</code></td>
                    <td><code>{a.scanner_device}</code></td>
                  </tr>
                )) : <tr><td colSpan={6}>No matching attendance records.</td></tr>}
              </tbody>
            </table>
          </div>
          <div className="hero-actions" style={{ marginTop: "1rem" }}>
            <button type="button" className="quiet pill-btn" disabled={attPage <= 1} onClick={() => setAttPage((p) => p - 1)}>Prev</button>
            <span>Page {attPage}</span>
            <button type="button" className="quiet pill-btn" disabled={attPage * 20 >= attTotal} onClick={() => setAttPage((p) => p + 1)}>Next</button>
          </div>
        </section>
      )}

      {tab === "devices" && (
        <div className="grid">
          <section className="card">
            <h2>Register Gym Scanner Device</h2>
            <p>Register an entrance phone or hardware scanner, then scan the QR, open the pairing URL, or send it to an email inbox logged in on that device.</p>
            <form
              onSubmit={async (e) => {
                e.preventDefault();
                setSaving(true);
                try {
                  const res = await apiFetch<{
                    scanner: ScannerItem;
                    scanner_id: number;
                    pairing_token: string;
                    pairing_url: string;
                    emailed_to?: string;
                    pairing_expires_at: string;
                  }>("/api/admin/scanners", {
                    method: "POST",
                    body: JSON.stringify({ device_name: scnName, device_type: scnType, send_to_email: scnEmail }),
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
                  setNotice({
                    text: res.emailed_to
                      ? `Registered ${res.scanner.device_identifier} and emailed pairing link to ${res.emailed_to}.`
                      : `Registered ${res.scanner.device_identifier}. Scan QR or open the pairing link within 15 minutes.`,
                    tone: "success",
                  });
                  await loadScanners();
                } catch (err) {
                  setNotice({ text: err instanceof ApiError ? err.message : "Could not register scanner.", tone: "error" });
                } finally {
                  setSaving(false);
                }
              }}
            >
              <label>Device name<input required placeholder="Front Desk Phone" value={scnName} onChange={(e) => setScnName(e.target.value)} /></label>
              <label>Device type
                <select value={scnType} onChange={(e) => setScnType(e.target.value as typeof scnType)}>
                  <option value="PHONE">PHONE</option>
                  <option value="QR_HARDWARE">QR_HARDWARE</option>
                  <option value="BIOMETRIC_HARDWARE">BIOMETRIC_HARDWARE</option>
                  <option value="NFC_HARDWARE">NFC_HARDWARE</option>
                </select>
              </label>
              <label>Send pairing link to email (optional)<input type="email" placeholder="entrance-device@gmail.com" value={scnEmail} onChange={(e) => setScnEmail(e.target.value)} /></label>
              <button type="submit" disabled={saving}>Register Scanner</button>
            </form>
            {pairNotice ? (
              <ScannerPairingPanel
                pairNotice={pairNotice}
                onSendEmail={async (scannerId, email, publicBaseUrl) => {
                  try {
                    const res = await apiFetch<{
                      scanner_id: number;
                      device_identifier: string;
                      pairing_token: string;
                      pairing_url: string;
                      emailed_to?: string;
                      pairing_expires_at: string;
                    }>(`/api/admin/scanners/${scannerId}/pair-token`, {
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
                    setNotice({ text: `Pairing link sent to ${email}.`, tone: "success" });
                  } catch (err) {
                    setNotice({ text: err instanceof ApiError ? err.message : "Could not email pairing link.", tone: "error" });
                  }
                }}
              />
            ) : null}
          </section>
          <section className="card">
            <h2>Gym Scanners</h2>
            <div className="zone-list">
              {scanners.length ? scanners.map((s) => (
                <article className="card" style={{ background: "#120e10", padding: ".85rem" }} key={s.id}>
                  <div className="record-heading">
                    <strong>{s.device_identifier} · {s.device_name}</strong>
                    <span className={`badge ${s.status === "ACTIVE" ? "ok-badge" : "expired"}`}>{s.status}</span>
                  </div>
                  <p style={{ margin: ".3rem 0", fontSize: ".88rem" }}>
                    Type: <code>{s.device_type}</code> · {s.paired ? "Paired" : "Awaiting Pairing"} · Last seen: {s.last_seen_at ? s.last_seen_at.slice(0, 16) : "Never"}
                  </p>
                  <div className="hero-actions" style={{ marginTop: ".45rem" }}>
                    <button type="button" className="quiet pill-btn" onClick={async () => {
                      const res = await apiFetch<{
                        scanner_id: number;
                        device_identifier: string;
                        pairing_token: string;
                        pairing_url: string;
                        pairing_expires_at: string;
                      }>(`/api/admin/scanners/${s.id}/pair-token`, { method: "POST" });
                      setPairNotice({
                        scanner_id: res.scanner_id || s.id,
                        device_identifier: res.device_identifier,
                        pairing_token: res.pairing_token,
                        pairing_url: res.pairing_url,
                        expires_at: res.pairing_expires_at,
                      });
                    }}>Pair / Show QR &amp; Link</button>
                    {s.status === "ACTIVE" ? (
                      <button type="button" className="quiet pill-btn" onClick={() => apiFetch(`/api/admin/scanners/${s.id}`, { method: "PATCH", body: JSON.stringify({ status: "REVOKED" }) }).then(loadScanners)}>Revoke</button>
                    ) : (
                      <button type="button" className="quiet pill-btn" onClick={() => apiFetch(`/api/admin/scanners/${s.id}`, { method: "PATCH", body: JSON.stringify({ status: "ACTIVE" }) }).then(loadScanners)}>Activate</button>
                    )}
                  </div>
                </article>
              )) : <p>No scanner devices registered yet.</p>}
            </div>
          </section>
        </div>
      )}

      {tab === "plans" && (
        <section className="card" style={{ marginTop: "1rem" }}>
          <h2>Gym Membership Plans</h2>
          <div className="grid-3">
            {plans.map((p) => (
              <article className="card" style={{ background: "#120e10" }} key={p.id}>
                <h3>{p.name}</h3>
                <p><strong>₹{p.price.toLocaleString("en-IN")}</strong> / {p.billing_period} ({p.duration_days}d)</p>
                <p>{p.description}</p>
              </article>
            ))}
          </div>
        </section>
      )}

      {tab === "payments" && (
        <div className="grid">
          <section className="card">
            <h2>Record Gym Payment</h2>
            <form onSubmit={handleRecordPayment}>
              <label>Member User ID<input type="number" required value={payUserId} onChange={(e) => setPayUserId(e.target.value)} /></label>
              <label>Payment Type
                <select value={payKind} onChange={(e) => setPayKind(e.target.value as "other" | "renewal")}>
                  <option value="other">Balance / Partial Payment (keep current expiry)</option>
                  <option value="renewal">Plan Renewal (start new cycle)</option>
                </select>
              </label>
              <label>Amount (₹)<input type="number" min={1} required value={payAmount} onChange={(e) => setPayAmount(e.target.value)} /></label>
              <label>Method<select value={payMethod} onChange={(e) => setPayMethod(e.target.value)}><option value="UPI">UPI</option><option value="Cash">Cash</option><option value="Card">Card</option><option value="Bank transfer">Bank transfer</option></select></label>
              <label>Status<select value={payStatus} onChange={(e) => setPayStatus(e.target.value as "confirmed" | "pending")}><option value="confirmed">Confirmed</option><option value="pending">Pending</option></select></label>
              <label>Reference<input value={payRef} onChange={(e) => setPayRef(e.target.value)} /></label>
              <button type="submit" disabled={saving}>Record payment</button>
            </form>
          </section>
          <section className="card">
            <h2>Recent Gym Payments</h2>
            <div className="scroll">
              <table>
                <thead><tr><th>Member</th><th>Amount</th><th>Method</th><th>Status</th><th>Date</th></tr></thead>
                <tbody>
                  {payments.map((p) => {
                    const isPartial = p.status === "confirmed" && (p.plan_price_snapshot || 0) > 0 && p.amount < (p.plan_price_snapshot || 0);
                    return (
                      <tr key={p.id}>
                        <td>{p.full_name} ({p.code})</td>
                        <td>
                          ₹{p.amount.toLocaleString("en-IN")}
                          {isPartial ? (
                            <div style={{ fontSize: ".75rem", color: "var(--warn)" }}>
                              of ₹{(p.plan_price_snapshot || 0).toLocaleString("en-IN")} plan
                            </div>
                          ) : null}
                        </td>
                        <td>{p.method}</td>
                        <td><span className={`badge ${paymentRowBadgeClass(p.status, p.amount, p.plan_price_snapshot)}`}>{isPartial ? "partial" : p.status}</span></td>
                        <td>{p.paid_at}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </section>
        </div>
      )}

      {tab === "settings" && (
        <div className="grid">
          <section className="card">
            <h2>Gym Settings</h2>
            <form onSubmit={async (e) => { e.preventDefault(); await apiFetch("/api/admin/gym-settings", { method: "PUT", body: JSON.stringify({ name: gymName, city: gymCity, address: gymAddress, phone: gymPhone, contact_email: gymContactEmail, website: gymWebsite }) }); setNotice({ text: "Gym settings updated.", tone: "success" }); await loadDashboard(); }}>
              <label>Gym name<input required value={gymName} onChange={(e) => setGymName(e.target.value)} /></label>
              <label>Contact / Reply-To email<input type="email" value={gymContactEmail} onChange={(e) => setGymContactEmail(e.target.value)} placeholder="contact@yourgym.com" /></label>
              <label>Website<input type="url" value={gymWebsite} onChange={(e) => setGymWebsite(e.target.value)} placeholder="https://www.teammusclefitness.com/" /></label>
              <label>City<input value={gymCity} onChange={(e) => setGymCity(e.target.value)} /></label>
              <label>Address<input value={gymAddress} onChange={(e) => setGymAddress(e.target.value)} /></label>
              <label>Phone<input value={gymPhone} onChange={(e) => setGymPhone(e.target.value)} /></label>
              <button type="submit">Save gym settings</button>
            </form>
          </section>
          <section className="card">
            <h2>Change My Password</h2>
            <form onSubmit={async (e) => { e.preventDefault(); await apiFetch("/api/auth/change-password", { method: "POST", body: JSON.stringify({ current_password: curPw, new_password: newPw }) }); router.replace("/login"); }}>
              <PasswordInput label="Current password" name="cur" value={curPw} onChange={setCurPw} />
              <PasswordInput label="New password" name="new" value={newPw} onChange={setNewPw} minLength={12} autoComplete="new-password" />
              <button type="submit">Update password</button>
            </form>
          </section>
        </div>
      )}
    </div>
  );
}
