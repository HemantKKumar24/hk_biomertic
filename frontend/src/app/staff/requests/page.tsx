"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { FormEvent, useCallback, useEffect, useState } from "react";
import { ApiError, apiFetch } from "@/lib/api";

type Stage = "new" | "trial" | "followup" | "converted" | "archived";

interface EnquiryItem {
  id: number;
  kind: "signup" | "demo";
  name: string;
  email: string;
  phone: string;
  city: string;
  goal: string;
  submitted: string;
  resolved: boolean;
  stage: Stage;
  trial_date: string;
  notes: string;
}

interface IssuedMemberKey {
  code: string;
  name: string;
  key: string;
  valid_through: string;
}

export default function StaffRequestsPage() {
  const router = useRouter();
  const [requests, setRequests] = useState<EnquiryItem[]>([]);
  const [stageCounts, setStageCounts] = useState<Record<string, number>>({});
  const [stageFilter, setStageFilter] = useState<"open" | Stage>("open");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [issued, setIssued] = useState<IssuedMemberKey | null>(null);
  const [formState, setFormState] = useState<
    Record<number, { code: string; plan: string; expires: string; payment_due: string }>
  >({});
  const [crmState, setCrmState] = useState<Record<number, { stage: string; trial_date: string; notes: string }>>({});

  const loadRequests = useCallback(async () => {
    try {
      const res = await apiFetch<{
        open_count: number;
        stage_counts: Record<string, number>;
        requests: EnquiryItem[];
      }>("/api/staff/requests", { cache: "no-store" });
      setRequests(res.requests);
      setStageCounts(res.stage_counts || {});
      setFormState((prev) => {
        const next = { ...prev };
        for (const req of res.requests) {
          if (!next[req.id]) {
            next[req.id] = { code: "", plan: "General membership", expires: "", payment_due: "" };
          }
        }
        return next;
      });
      setCrmState((prev) => {
        const next = { ...prev };
        for (const req of res.requests) {
          if (!next[req.id]) {
            next[req.id] = {
              stage: req.stage === "converted" ? "followup" : req.stage,
              trial_date: req.trial_date || "",
              notes: req.notes || "",
            };
          }
        }
        return next;
      });
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        router.replace("/admin");
      }
    } finally {
      setLoading(false);
    }
  }, [router]);

  useEffect(() => {
    loadRequests();
  }, [loadRequests]);

  async function handleResolve(e: FormEvent, item: EnquiryItem) {
    e.preventDefault();
    setError("");
    setNotice("");
    const values = formState[item.id] || { code: "", plan: "General membership", expires: "", payment_due: "" };
    try {
      const res = await apiFetch<{
        resolved: boolean;
        kind: string;
        code: string | null;
        name: string | null;
        key: string | null;
        valid_through: string | null;
      }>(`/api/staff/requests/${item.id}/resolve`, {
        method: "POST",
        body: JSON.stringify(values),
      });
      if (res.key && res.code && res.name && res.valid_through) {
        setIssued({
          code: res.code,
          name: res.name,
          key: res.key,
          valid_through: res.valid_through,
        });
      } else {
        setNotice(`Marked ${item.name}'s request as handled.`);
      }
      await loadRequests();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Request could not be handled.");
    }
  }

  async function handleSaveCrm(item: EnquiryItem) {
    setError("");
    setNotice("");
    const crm = crmState[item.id] || { stage: "new", trial_date: "", notes: "" };
    try {
      await apiFetch(`/api/staff/requests/${item.id}/stage`, {
        method: "PATCH",
        body: JSON.stringify(crm),
      });
      setNotice(`Updated CRM stage for ${item.name}.`);
      await loadRequests();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not update lead stage.");
    }
  }

  if (loading) {
    return (
      <section className="wrap section info-page">
        <p>Loading requests&hellip;</p>
      </section>
    );
  }

  if (issued) {
    return (
      <div className="wrap section portal">
        <Link href="/desk">Back to front desk</Link>
        <h1>Member access</h1>
        <p>
          {issued.name} &middot; {issued.code}
        </p>
        <section className="card">
          <p className="notice" data-tone="success" role="status">
            New key issued. Save it now.
          </p>
          <label>
            Access key
            <input value={issued.key} readOnly spellCheck={false} />
          </label>
          <p>
            The key works through {issued.valid_through}. It is displayed only here. Existing member sessions have been
            signed out.
          </p>
          <p>Share the member code and key privately with the member.</p>
          <div className="hero-actions">
            <Link className="button" href="/desk">
              Back to front desk
            </Link>
            <button type="button" className="quiet" onClick={() => setIssued(null)}>
              Back to requests
            </button>
          </div>
        </section>
      </div>
    );
  }

  const visibleRequests = requests.filter((r) => {
    if (stageFilter === "open") return !r.resolved;
    return r.stage === stageFilter;
  });

  const openTotal = (stageCounts.new || 0) + (stageCounts.trial || 0) + (stageCounts.followup || 0);

  return (
    <section className="wrap section info-page">
      <Link href="/desk">Back to front desk</Link>
      <h1>Lead CRM &amp; Requests</h1>
      <p>Track walk-ins, free demos, and membership signups through your pipeline.</p>

      <div className="tab-strip">
        <button
          type="button"
          aria-selected={stageFilter === "open"}
          onClick={() => setStageFilter("open")}
        >
          Open Pipeline ({openTotal})
        </button>
        {(["new", "trial", "followup", "converted", "archived"] as Stage[]).map((st) => (
          <button
            key={st}
            type="button"
            aria-selected={stageFilter === st}
            onClick={() => setStageFilter(st)}
          >
            {st.charAt(0).toUpperCase() + st.slice(1)} ({stageCounts[st] || 0})
          </button>
        ))}
      </div>

      {error ? (
        <p className="notice" data-tone="error" role="alert">
          {error}
        </p>
      ) : null}
      {notice ? (
        <p className="notice" data-tone="success" role="status">
          {notice}
        </p>
      ) : null}

      <div className="grid">
        {visibleRequests.length ? (
          visibleRequests.map((item) => {
            const vals = formState[item.id] || {
              code: "",
              plan: "General membership",
              expires: "",
              payment_due: "",
            };
            const crm = crmState[item.id] || { stage: item.stage, trial_date: item.trial_date, notes: item.notes };
            const waDigits = item.phone.replace(/\D/g, "");
            const waLink =
              waDigits.length >= 10
                ? `https://wa.me/${waDigits}?text=${encodeURIComponent(
                    `Hi ${item.name}, thanks for reaching out to TEAM MUSCLE FITNESS! When would you like to drop by our Bowenpally gym for a session?`
                  )}`
                : null;

            return (
              <article className="card" key={item.id}>
                <div className="record-heading">
                  <span className="badge feature-badge" style={{ marginBottom: 0 }}>
                    {item.kind.toUpperCase()} &middot; {item.stage.toUpperCase()}
                  </span>
                  {waLink ? (
                    <a className="quiet pill-btn" href={waLink} target="_blank" rel="noreferrer">
                      WhatsApp lead
                    </a>
                  ) : null}
                </div>

                <h2 style={{ marginTop: ".75rem" }}>{item.name}</h2>
                <p>
                  {item.email} &middot; {item.phone}
                  <br />
                  {item.city} &middot; {item.submitted.slice(0, 10)}
                </p>
                {item.goal ? <p>Goal: {item.goal}</p> : null}

                {!item.resolved && (
                  <>
                    <div
                      className="card"
                      style={{ padding: ".85rem", background: "#120e10", marginTop: ".75rem" }}
                    >
                      <div className="grid" style={{ marginTop: 0 }}>
                        <label>
                          Pipeline stage
                          <select
                            value={crm.stage}
                            onChange={(e) =>
                              setCrmState((p) => ({ ...p, [item.id]: { ...crm, stage: e.target.value } }))
                            }
                          >
                            <option value="new">New</option>
                            <option value="trial">Trial Scheduled</option>
                            <option value="followup">Follow-Up</option>
                            <option value="archived">Archived</option>
                          </select>
                        </label>
                        <label>
                          Trial date
                          <input
                            type="date"
                            value={crm.trial_date}
                            onChange={(e) =>
                              setCrmState((p) => ({ ...p, [item.id]: { ...crm, trial_date: e.target.value } }))
                            }
                          />
                        </label>
                      </div>
                      <label style={{ marginTop: ".5rem" }}>
                        Staff notes
                        <input
                          value={crm.notes}
                          maxLength={300}
                          placeholder="Call notes or preferred time"
                          onChange={(e) =>
                            setCrmState((p) => ({ ...p, [item.id]: { ...crm, notes: e.target.value } }))
                          }
                        />
                      </label>
                      <button
                        type="button"
                        className="quiet"
                        style={{ marginTop: ".6rem" }}
                        onClick={() => handleSaveCrm(item)}
                      >
                        Update pipeline
                      </button>
                    </div>

                    <form onSubmit={(e) => handleResolve(e, item)}>
                      {item.kind === "signup" ? (
                        <>
                          <label>
                            Member code
                            <input
                              name="code"
                              maxLength={20}
                              required
                              value={vals.code}
                              onChange={(e) =>
                                setFormState((p) => ({ ...p, [item.id]: { ...vals, code: e.target.value } }))
                              }
                            />
                          </label>
                          <label>
                            Membership plan
                            <input
                              name="plan"
                              maxLength={80}
                              required
                              value={vals.plan}
                              onChange={(e) =>
                                setFormState((p) => ({ ...p, [item.id]: { ...vals, plan: e.target.value } }))
                              }
                            />
                          </label>
                          <div className="grid" style={{ marginTop: 0 }}>
                            <label>
                              Valid through
                              <input
                                type="date"
                                name="expires"
                                required
                                value={vals.expires}
                                onChange={(e) =>
                                  setFormState((p) => ({ ...p, [item.id]: { ...vals, expires: e.target.value } }))
                                }
                              />
                            </label>
                            <label>
                              Payment due date
                              <input
                                type="date"
                                name="payment_due"
                                required
                                value={vals.payment_due}
                                onChange={(e) =>
                                  setFormState((p) => ({
                                    ...p,
                                    [item.id]: { ...vals, payment_due: e.target.value },
                                  }))
                                }
                              />
                            </label>
                          </div>
                          <button type="submit">Activate membership</button>
                        </>
                      ) : (
                        <button type="submit">Mark handled</button>
                      )}
                    </form>
                  </>
                )}
              </article>
            );
          })
        ) : (
          <p>No requests in this view.</p>
        )}
      </div>
    </section>
  );
}
