"use client";

import Link from "next/link";
import { FormEvent, useCallback, useEffect, useState } from "react";
import { AreaLineChart } from "@/components/AreaLineChart";
import { PasswordInput } from "@/components/PasswordInput";
import { ApiError, apiFetch, OWNER_MIN_LENGTH } from "@/lib/api";

interface AdminAccount {
  username: string;
  active: boolean;
}

interface DevOverview {
  username: string;
  accounts: AdminAccount[];
  system: {
    total_members: number;
    active_members: number;
    total_visits: number;
    open_enquiries: number;
    total_revenue: number;
  };
}

interface RevenuePaymentItem {
  id: number;
  code: string;
  name: string;
  amount: number;
  method: string;
  note: string;
  paid_at: string;
  recorded_by: string;
  status: string;
  reference: string;
  kind: string;
  plan_name: string;
  plan_price_snapshot: number;
  refunded_amount: number;
  refund_reason: string;
  refunded_at: string;
  refunded_by: string;
}

interface RevenueReport {
  from_date: string;
  to_date: string;
  summary: {
    confirmed_gross: number;
    confirmed_only: number;
    refunded_total: number;
    net_collected: number;
    pending_amount: number;
    payment_count: number;
    confirmed_count: number;
    pending_count: number;
    refunded_count: number;
  };
  definitions: {
    confirmed_gross: string;
    refunded_total: string;
    net_collected: string;
    pending_amount: string;
  };
  by_method: Array<{ method: string; net: number; count: number }>;
  by_plan: Array<{ plan: string; net: number; count: number }>;
  daily_series: Array<{ day: string; label: string; date_label: string; amount: number }>;
  payments: RevenuePaymentItem[];
}

export default function DevConsolePage() {
  const [data, setData] = useState<DevOverview | null>(null);
  const [revenue, setRevenue] = useState<RevenueReport | null>(null);
  const [activeTab, setActiveTab] = useState<"revenue" | "team">("revenue");
  const [fromDate, setFromDate] = useState("");
  const [toDate, setToDate] = useState("");
  const [loading, setLoading] = useState(true);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [authError, setAuthError] = useState("");
  const [actionMsg, setActionMsg] = useState<{ text: string; tone: "success" | "error" } | null>(null);
  const [saving, setSaving] = useState(false);

  // Refund inline inputs keyed by payment id
  const [refundInputs, setRefundInputs] = useState<Record<number, { amount: string; reason: string }>>({});

  // Admin provisioning
  const [newUsername, setNewUsername] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [resetPasswords, setResetPasswords] = useState<Record<string, string>>({});

  // Own password update
  const [curPass, setCurPass] = useState("");
  const [nextPass, setNextPass] = useState("");

  const loadRevenue = useCallback(async (fromStr = "", toStr = "") => {
    const qs = new URLSearchParams();
    if (fromStr) qs.set("from_date", fromStr);
    if (toStr) qs.set("to_date", toStr);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    const rev = await apiFetch<RevenueReport>(`/api/dev/revenue${suffix}`, { cache: "no-store" });
    setRevenue(rev);
    setFromDate(rev.from_date);
    setToDate(rev.to_date);
  }, []);

  const loadOverview = useCallback(async () => {
    setLoading(true);
    try {
      const res = await apiFetch<DevOverview>("/api/dev/overview", { cache: "no-store" });
      setData(res);
      await loadRevenue();
    } catch {
      setData(null);
      setRevenue(null);
    } finally {
      setLoading(false);
    }
  }, [loadRevenue]);

  useEffect(() => {
    loadOverview();
  }, [loadOverview]);

  async function handleLogin(e: FormEvent) {
    e.preventDefault();
    setSaving(true);
    setAuthError("");
    try {
      await apiFetch("/api/dev/login", {
        method: "POST",
        body: JSON.stringify({ username, password }),
      });
      setPassword("");
      await loadOverview();
    } catch (err) {
      setAuthError(err instanceof ApiError ? err.message : "Authentication failed.");
    } finally {
      setSaving(false);
    }
  }

  async function handleLogout() {
    await apiFetch("/api/dev/logout", { method: "POST" }).catch(() => {});
    setData(null);
    setRevenue(null);
    setActionMsg(null);
  }

  async function handleFilterRevenue(e: FormEvent) {
    e.preventDefault();
    setSaving(true);
    setActionMsg(null);
    try {
      await loadRevenue(fromDate, toDate);
    } catch (err) {
      setActionMsg({ text: err instanceof ApiError ? err.message : "Could not load revenue report.", tone: "error" });
    } finally {
      setSaving(false);
    }
  }

  async function handleRefund(p: RevenuePaymentItem) {
    const draft = refundInputs[p.id];
    const remaining = Math.max(0, p.amount - p.refunded_amount);
    const amountVal = draft?.amount ? Number(draft.amount) : remaining;
    const reasonVal = draft?.reason?.trim() || "Front-desk refund";
    setSaving(true);
    setActionMsg(null);
    try {
      const res = await apiFetch<{ message: string }>(`/api/dev/payments/${p.id}/refund`, {
        method: "POST",
        body: JSON.stringify({ refund_amount: amountVal, reason: reasonVal }),
      });
      setActionMsg({ text: res.message, tone: "success" });
      await loadOverview();
      await loadRevenue(fromDate, toDate);
    } catch (err) {
      setActionMsg({ text: err instanceof ApiError ? err.message : "Refund failed.", tone: "error" });
    } finally {
      setSaving(false);
    }
  }

  async function handleCreateAdmin(e: FormEvent) {
    e.preventDefault();
    setSaving(true);
    setActionMsg(null);
    try {
      await apiFetch("/api/dev/team", {
        method: "POST",
        body: JSON.stringify({ action: "create", username: newUsername, password: newPassword }),
      });
      setNewUsername("");
      setNewPassword("");
      setActionMsg({ text: "Admin account created.", tone: "success" });
      await loadOverview();
    } catch (err) {
      setActionMsg({ text: err instanceof ApiError ? err.message : "Could not create admin.", tone: "error" });
    } finally {
      setSaving(false);
    }
  }

  async function handleToggle(acc: AdminAccount) {
    setSaving(true);
    setActionMsg(null);
    try {
      await apiFetch("/api/dev/team", {
        method: "POST",
        body: JSON.stringify({ action: acc.active ? "disable" : "enable", username: acc.username }),
      });
      setActionMsg({ text: `${acc.username} updated.`, tone: "success" });
      await loadOverview();
    } catch (err) {
      setActionMsg({ text: err instanceof ApiError ? err.message : "Update failed.", tone: "error" });
    } finally {
      setSaving(false);
    }
  }

  async function handleResetAdmin(e: FormEvent, targetUser: string) {
    e.preventDefault();
    setSaving(true);
    setActionMsg(null);
    try {
      await apiFetch("/api/dev/team", {
        method: "POST",
        body: JSON.stringify({
          action: "reset",
          username: targetUser,
          password: resetPasswords[targetUser] || "",
        }),
      });
      setResetPasswords((p) => ({ ...p, [targetUser]: "" }));
      setActionMsg({ text: `Password reset for ${targetUser}.`, tone: "success" });
      await loadOverview();
    } catch (err) {
      setActionMsg({ text: err instanceof ApiError ? err.message : "Reset failed.", tone: "error" });
    } finally {
      setSaving(false);
    }
  }

  async function handleChangeOwnPassword(e: FormEvent) {
    e.preventDefault();
    setSaving(true);
    setActionMsg(null);
    try {
      const res = await apiFetch<{ message: string }>("/api/dev/change-password", {
        method: "POST",
        body: JSON.stringify({ current_password: curPass, new_password: nextPass }),
      });
      setCurPass("");
      setNextPass("");
      setActionMsg({ text: res.message, tone: "success" });
    } catch (err) {
      setActionMsg({ text: err instanceof ApiError ? err.message : "Password update failed.", tone: "error" });
    } finally {
      setSaving(false);
    }
  }

  if (loading) {
    return (
      <section className="wrap section portal">
        <p>Loading&hellip;</p>
      </section>
    );
  }

  if (!data) {
    return (
      <section className="wrap section portal">
        <div className="card auth-panel">
          <p className="eyebrow">RESTRICTED ACCESS</p>
          <h1>Developer &amp; Owner Console</h1>
          <p>Authorized owner / superadmin sign-in only.</p>
          {authError ? (
            <p className="notice arrive" data-tone="error" role="alert">
              {authError}
            </p>
          ) : null}
          <form onSubmit={handleLogin}>
            <label>
              Operator username
              <input
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                required
                autoComplete="username"
              />
            </label>
            <PasswordInput
              label="Operator password"
              name="password"
              value={password}
              onChange={setPassword}
              minLength={OWNER_MIN_LENGTH}
              toggleLabel="password"
            />
            <button type="submit" disabled={saving}>
              {saving ? "Verifying…" : "Sign in"}
            </button>
          </form>
        </div>
      </section>
    );
  }

  return (
    <section className="wrap section info-page">
      <div className="desk-heading">
        <div>
          <p className="eyebrow">OWNER &amp; SUPERADMIN CONSOLE</p>
          <h1>Revenue Reports, Refunds &amp; Role Control</h1>
          <p>
            Signed in as <strong>{data.username}</strong> (hidden from public &amp; front-desk staff UI)
          </p>
        </div>
        <div className="staff-actions">
          <Link className="quiet" href="/desk">
            Front desk
          </Link>
          <button type="button" className="quiet" onClick={handleLogout}>
            Sign out
          </button>
        </div>
      </div>

      <div className="stats-4">
        <div>
          <span>Total Members</span>
          <strong>{data.system.total_members}</strong>
        </div>
        <div>
          <span>Active Members</span>
          <strong>{data.system.active_members}</strong>
        </div>
        <div>
          <span>Total Visits</span>
          <strong>{data.system.total_visits}</strong>
        </div>
        <div>
          <span>Net All-Time Revenue</span>
          <strong>&#8377;{data.system.total_revenue.toLocaleString("en-IN")}</strong>
        </div>
      </div>

      {actionMsg ? (
        <p className="notice arrive" data-tone={actionMsg.tone} role="status">
          {actionMsg.text}
        </p>
      ) : null}

      <div className="tab-strip" role="tablist" aria-label="Owner console sections">
        <button type="button" role="tab" aria-selected={activeTab === "revenue"} onClick={() => setActiveTab("revenue")}>
          Revenue Reports &amp; Refunds
        </button>
        <button type="button" role="tab" aria-selected={activeTab === "team"} onClick={() => setActiveTab("team")}>
          Staff Roles &amp; Security ({data.accounts.length})
        </button>
      </div>

      {activeTab === "revenue" && revenue && (
        <>
          <section className="card" style={{ marginBottom: "1rem" }}>
            <div className="record-heading">
              <div>
                <h2>Date-filtered revenue breakdown</h2>
                <p>
                  Showing collections between <strong>{revenue.from_date}</strong> and <strong>{revenue.to_date}</strong>.
                </p>
              </div>
              <form onSubmit={handleFilterRevenue} style={{ display: "flex", gap: ".6rem", alignItems: "end", flexWrap: "wrap" }}>
                <label style={{ margin: 0 }}>
                  From
                  <input type="date" value={fromDate} onChange={(e) => setFromDate(e.target.value)} required />
                </label>
                <label style={{ margin: 0 }}>
                  To
                  <input type="date" value={toDate} onChange={(e) => setToDate(e.target.value)} required />
                </label>
                <button type="submit" disabled={saving}>
                  Apply range
                </button>
              </form>
            </div>

            <div className="stats-4" style={{ marginTop: "1rem" }}>
              <div>
                <span>Net Collected ({revenue.summary.confirmed_count + revenue.summary.refunded_count} settled)</span>
                <strong>&#8377;{revenue.summary.net_collected.toLocaleString("en-IN")}</strong>
              </div>
              <div>
                <span>Confirmed Gross</span>
                <strong>&#8377;{revenue.summary.confirmed_gross.toLocaleString("en-IN")}</strong>
              </div>
              <div>
                <span>Refunded ({revenue.summary.refunded_count})</span>
                <strong>&#8377;{revenue.summary.refunded_total.toLocaleString("en-IN")}</strong>
              </div>
              <div>
                <span>Pending ({revenue.summary.pending_count})</span>
                <strong>&#8377;{revenue.summary.pending_amount.toLocaleString("en-IN")}</strong>
              </div>
            </div>

            <ul className="checklist" style={{ marginTop: "1rem", fontSize: ".86rem", color: "var(--muted)" }}>
              <li>
                <strong>Net Collected:</strong> {revenue.definitions.net_collected}
              </li>
              <li>
                <strong>Confirmed Gross:</strong> {revenue.definitions.confirmed_gross}
              </li>
              <li>
                <strong>Refunded Total:</strong> {revenue.definitions.refunded_total}
              </li>
              <li>
                <strong>Pending Amount:</strong> {revenue.definitions.pending_amount}
              </li>
            </ul>
          </section>

          <div className="grid" style={{ marginBottom: "1rem" }}>
            <AreaLineChart
              heading="Daily Net Collection Curve"
              subtitle={`${revenue.from_date} to ${revenue.to_date}`}
              points={revenue.daily_series.map((r) => ({
                label: r.label,
                value: r.amount,
                hint: r.date_label,
              }))}
              prefix="₹"
            />

            <section className="card">
              <h2>By method &amp; plan</h2>
              <div className="grid" style={{ marginTop: ".5rem" }}>
                <div>
                  <h3 style={{ fontSize: ".95rem" }}>Payment methods</h3>
                  {revenue.by_method.length ? (
                    <ul className="checklist">
                      {revenue.by_method.map((m) => (
                        <li key={m.method}>
                          {m.method}: <strong>&#8377;{m.net.toLocaleString("en-IN")}</strong> ({m.count})
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p style={{ color: "var(--muted)" }}>No settled payments in range.</p>
                  )}
                </div>
                <div>
                  <h3 style={{ fontSize: ".95rem" }}>Plans</h3>
                  {revenue.by_plan.length ? (
                    <ul className="checklist">
                      {revenue.by_plan.map((p) => (
                        <li key={p.plan}>
                          {p.plan}: <strong>&#8377;{p.net.toLocaleString("en-IN")}</strong> ({p.count})
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p style={{ color: "var(--muted)" }}>No settled plan revenue in range.</p>
                  )}
                </div>
              </div>
            </section>
          </div>

          <section className="card records">
            <h2>Payment ledger &amp; refunds ({revenue.payments.length})</h2>
            {revenue.payments.length ? (
              <div className="scroll">
                <table>
                  <thead>
                    <tr>
                      <th>Member</th>
                      <th>Plan / Kind</th>
                      <th>Amount &amp; Net</th>
                      <th>Method &amp; Ref</th>
                      <th>Status</th>
                      <th>Date</th>
                      <th>Refund</th>
                    </tr>
                  </thead>
                  <tbody>
                    {revenue.payments.map((p) => {
                      const remaining = Math.max(0, p.amount - p.refunded_amount);
                      const canRefund = p.status !== "pending" && remaining > 0;
                      const draft = refundInputs[p.id] || {
                        amount: String(remaining),
                        reason: "",
                      };
                      return (
                        <tr key={p.id}>
                          <td>
                            <strong>{p.name}</strong>
                            <div>
                              <code>{p.code}</code>
                            </div>
                          </td>
                          <td>
                            {p.plan_name || "—"} <small>({p.kind})</small>
                            {p.note ? <div style={{ fontSize: ".75rem", color: "var(--muted)" }}>{p.note}</div> : null}
                          </td>
                          <td>
                            &#8377;{p.amount.toLocaleString("en-IN")}
                            {p.refunded_amount > 0 ? (
                              <div style={{ fontSize: ".75rem", color: "#ff7e86" }}>
                                Refunded &#8377;{p.refunded_amount.toLocaleString("en-IN")} (Net &#8377;
                                {remaining.toLocaleString("en-IN")})
                              </div>
                            ) : null}
                          </td>
                          <td>
                            {p.method}
                            {p.reference ? (
                              <div style={{ fontSize: ".75rem", color: "var(--muted)" }}>Ref: {p.reference}</div>
                            ) : null}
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
                            {p.refund_reason ? (
                              <div style={{ fontSize: ".72rem", color: "var(--muted)" }}>{p.refund_reason}</div>
                            ) : null}
                          </td>
                          <td>
                            {p.paid_at}
                            <div style={{ fontSize: ".75rem", color: "var(--muted)" }}>by {p.recorded_by}</div>
                          </td>
                          <td>
                            {canRefund ? (
                              <div style={{ display: "flex", gap: ".35rem", flexWrap: "wrap", minWidth: "13rem" }}>
                                <input
                                  type="number"
                                  min={1}
                                  max={remaining}
                                  value={draft.amount}
                                  onChange={(e) =>
                                    setRefundInputs((prev) => ({
                                      ...prev,
                                      [p.id]: { ...draft, amount: e.target.value },
                                    }))
                                  }
                                  style={{ width: "5.5rem", padding: ".3rem" }}
                                  aria-label={`Refund amount for payment ${p.id}`}
                                />
                                <input
                                  type="text"
                                  placeholder="Reason"
                                  value={draft.reason}
                                  onChange={(e) =>
                                    setRefundInputs((prev) => ({
                                      ...prev,
                                      [p.id]: { ...draft, reason: e.target.value },
                                    }))
                                  }
                                  style={{ width: "7rem", padding: ".3rem" }}
                                  aria-label={`Refund reason for payment ${p.id}`}
                                />
                                <button
                                  type="button"
                                  className="quiet pill-btn"
                                  disabled={saving}
                                  onClick={() => handleRefund(p)}
                                >
                                  Refund
                                </button>
                              </div>
                            ) : p.status === "refunded" ? (
                              <small style={{ color: "var(--muted)" }}>Refunded {p.refunded_at}</small>
                            ) : (
                              "—"
                            )}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            ) : (
              <p>No payments found in the selected date range.</p>
            )}
          </section>
        </>
      )}

      {activeTab === "team" && (
        <div className="grid">
          <section className="card">
            <h2>Create front-desk admin</h2>
            <form onSubmit={handleCreateAdmin}>
              <label>
                Username
                <input
                  autoComplete="off"
                  minLength={3}
                  maxLength={32}
                  required
                  value={newUsername}
                  onChange={(e) => setNewUsername(e.target.value)}
                />
              </label>
              <p>3 to 32 lowercase letters, numbers, dots, underscores, or hyphens.</p>
              <label>
                Password ({OWNER_MIN_LENGTH}&ndash;128 characters)
                <input
                  type="password"
                  autoComplete="new-password"
                  minLength={OWNER_MIN_LENGTH}
                  maxLength={128}
                  required
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                />
              </label>
              <button type="submit" disabled={saving}>
                Create admin
              </button>
            </form>
          </section>

          <section className="card">
            <h2>Update superadmin password</h2>
            <form onSubmit={handleChangeOwnPassword}>
              <label>
                Current password
                <input
                  type="password"
                  required
                  value={curPass}
                  onChange={(e) => setCurPass(e.target.value)}
                  autoComplete="current-password"
                />
              </label>
              <label>
                New password ({OWNER_MIN_LENGTH}&ndash;128 characters)
                <input
                  type="password"
                  minLength={OWNER_MIN_LENGTH}
                  maxLength={128}
                  required
                  value={nextPass}
                  onChange={(e) => setNextPass(e.target.value)}
                  autoComplete="new-password"
                />
              </label>
              <button type="submit" disabled={saving}>
                Update password
              </button>
            </form>
          </section>

          {data.accounts.map((acc) => (
            <section className="card" key={acc.username}>
              <div className="record-heading">
                <h2>{acc.username}</h2>
                <span className={`badge ${acc.active ? "ok-badge" : "expired"}`}>
                  {acc.active ? "Active" : "Disabled"}
                </span>
              </div>
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  handleToggle(acc);
                }}
              >
                <button type="submit" className="quiet" disabled={saving}>
                  {acc.active ? "Disable account" : "Enable account"}
                </button>
              </form>
              <details>
                <summary>Reset admin password</summary>
                <form onSubmit={(e) => handleResetAdmin(e, acc.username)}>
                  <label>
                    New password ({OWNER_MIN_LENGTH}&ndash;128 characters)
                    <input
                      type="password"
                      autoComplete="new-password"
                      minLength={OWNER_MIN_LENGTH}
                      maxLength={128}
                      required
                      value={resetPasswords[acc.username] || ""}
                      onChange={(e) => setResetPasswords((p) => ({ ...p, [acc.username]: e.target.value }))}
                    />
                  </label>
                  <button type="submit" disabled={saving}>
                    Reset password
                  </button>
                </form>
              </details>
            </section>
          ))}
        </div>
      )}
    </section>
  );
}
