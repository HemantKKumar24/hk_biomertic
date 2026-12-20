"use client";

import { AnimatePresence, motion } from "framer-motion";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { FormEvent, Suspense, useCallback, useEffect, useState } from "react";
import toast, { Toaster } from "react-hot-toast";
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  Bell,
  Calendar,
  CalendarDays,
  CheckCircle2,
  Clock,
  CreditCard,
  Dumbbell,
  ExternalLink,
  Flame,
  Gem,
  HelpCircle,
  LayoutDashboard,
  Lock,
  LogOut,
  Mail,
  MapPin,
  Maximize2,
  Menu,
  MessageCircle,
  Phone,
  QrCode,
  Receipt,
  RefreshCw,
  Search,
  Settings,
  ShieldCheck,
  Smartphone,
  Sparkles,
  Trash2,
  User as UserIcon,
  X,
} from "lucide-react";
import { useAuth } from "@/components/AuthProvider";
import { AreaLineChart } from "@/components/AreaLineChart";
import { AttendanceChart, ChartDay } from "@/components/AttendanceChart";
import { MemberQrCode } from "@/components/MemberQrCode";
import { PasswordInput } from "@/components/PasswordInput";
import { PaymentSummary } from "@/components/PaymentStatusBadge";
import { RadialRing } from "@/components/RadialRing";
import { SessionStatusStrip } from "@/components/SessionStatusStrip";
import { PortalSkeleton } from "@/components/Skeleton";
import { ApiError, apiFetch } from "@/lib/api";
import { CLUB } from "@/lib/club";

interface UserDashboard {
  id: number;
  email: string;
  full_name: string;
  phone: string;
  code: string;
  gym_name: string;
  login_count?: number;
  profile_complete: boolean;
  qr_payload: string;
  qr_version: number;
  qr_updated_at: string;
  payment_summary?: PaymentSummary;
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
  last_visit?: string | null;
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
  visits: Array<{ day: string; time: string; gym_name?: string; method?: string; source_type?: string }>;
  workouts: Array<{ id: number; day: string; title: string; exercises: string; duration_min: number; feeling: string }>;
  bookings: Array<{ id: number; class_id: number; title: string; coach: string; start_time: string; session_date: string }>;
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
  announcements: Array<{ id: number; title: string; body: string; audience?: string; created_at: string }>;
  messages: Array<{ id: number; kind?: string; title: string; body: string; read: boolean; created_at: string }>;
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
  capacity?: number;
  level?: string;
  booked_count?: number;
  spots_left: number;
}

type TabKey =
  | "dashboard"
  | "membership"
  | "classes"
  | "workouts"
  | "payments"
  | "notifications"
  | "profile"
  | "settings"
  | "support";

const TAB_ALIASES: Record<string, TabKey> = {
  dashboard: "dashboard",
  overview: "dashboard",
  membership: "membership",
  classes: "classes",
  workouts: "workouts",
  payments: "payments",
  history: "payments",
  notifications: "notifications",
  messages: "notifications",
  profile: "profile",
  settings: "settings",
  security: "settings",
  support: "support",
};

const FEELINGS = ["Strong", "Steady", "Tough", "PR Day"] as const;

const TOAST_OPTS = {
  style: {
    background: "#15151a",
    color: "#f9fafb",
    border: "1px solid rgba(239, 35, 60, 0.42)",
    borderRadius: "12px",
    fontSize: "0.86rem",
    boxShadow: "0 16px 36px rgba(0, 0, 0, 0.55)",
  },
  success: {
    iconTheme: { primary: "#22c55e", secondary: "#0b0b0e" },
    style: {
      background: "#15151a",
      color: "#f9fafb",
      border: "1px solid rgba(34, 197, 94, 0.42)",
      borderRadius: "12px",
      fontSize: "0.86rem",
    },
  },
  error: {
    iconTheme: { primary: "#ef233c", secondary: "#fff" },
  },
};

function CountUp({ target, suffix = "" }: { target: number; suffix?: string }) {
  const [val, setVal] = useState(0);
  useEffect(() => {
    const end = Math.max(0, target);
    const start = performance.now();
    const duration = 650;
    let raf = 0;
    const step = (now: number) => {
      const p = Math.min(1, (now - start) / duration);
      const eased = 1 - Math.pow(1 - p, 3);
      setVal(Math.round(end * eased));
      if (p < 1) raf = requestAnimationFrame(step);
    };
    raf = requestAnimationFrame(step);
    return () => cancelAnimationFrame(raf);
  }, [target]);
  return (
    <>
      {val.toLocaleString("en-IN")}
      {suffix}
    </>
  );
}

function getGreeting(): string {
  const hour = new Date().getHours();
  if (hour < 12) return "Good Morning";
  if (hour < 17) return "Good Afternoon";
  return "Good Evening";
}

function getInitials(name: string): string {
  return (
    name
      .trim()
      .split(/\s+/)
      .slice(0, 2)
      .map((p) => p[0]?.toUpperCase() || "")
      .join("") || "M"
  );
}

function membershipPillClass(status: string): string {
  if (status === "ACTIVE") return "mp-pill-green";
  if (status === "PAUSED") return "mp-pill-amber";
  return "mp-pill-red";
}

function paymentPillClass(status: string, amount?: number, planAmount?: number): string {
  if (status === "pending") return "mp-pill-red";
  if (status === "refunded") return "mp-pill-amber";
  if (status === "confirmed" && planAmount && planAmount > 0 && amount !== undefined && amount < planAmount) {
    return "mp-pill-amber";
  }
  return "mp-pill-green";
}

function computeMembershipProgress(startDate: string, expiresDate: string): number {
  if (!startDate || !expiresDate) return 0;
  const start = Date.parse(startDate);
  const end = Date.parse(expiresDate);
  const now = Date.now();
  if (Number.isNaN(start) || Number.isNaN(end) || end <= start) return 0;
  const elapsed = Math.max(0, Math.min(end - start, now - start));
  return Math.round((elapsed / (end - start)) * 100);
}

const cardMotion = {
  initial: { opacity: 0, y: 14 },
  animate: { opacity: 1, y: 0 },
  transition: { duration: 0.34, ease: [0.22, 1, 0.36, 1] as const },
};

function UserPortalInner() {
  const router = useRouter();
  const params = useSearchParams();
  const { logout } = useAuth();
  const rawTab = params.get("tab") || "";
  const initialTab: TabKey = TAB_ALIASES[rawTab] || "dashboard";

  const [data, setData] = useState<UserDashboard | null>(null);
  const [sessions, setSessions] = useState<SessionItem[]>([]);
  const [classes, setClasses] = useState<ClassSlot[]>([]);
  const [bookingDate, setBookingDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [tab, setTab] = useState<TabKey>(initialTab);
  const [classSubTab, setClassSubTab] = useState<"all" | "bookings">("all");
  const [notifSubTab, setNotifSubTab] = useState<"all" | "announcements" | "messages">("all");
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [qrModalOpen, setQrModalOpen] = useState(false);
  const [workoutQuery, setWorkoutQuery] = useState("");
  const [paymentQuery, setPaymentQuery] = useState("");

  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);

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
      const res = await apiFetch<{ classes: ClassSlot[] }>(`/api/user/classes?session_date=${encodeURIComponent(d)}`);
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

  function selectTab(next: TabKey) {
    setTab(next);
    setDrawerOpen(false);
  }

  async function handleLogout(all = false) {
    await logout(all);
    router.replace("/login");
  }

  async function handleRegenerateQr() {
    setSaving(true);
    try {
      const res = await apiFetch<{ message: string; qr_payload: string; qr_version: number; qr_updated_at: string }>(
        "/api/user/qr/regenerate",
        { method: "POST" }
      );
      setData((prev) =>
        prev
          ? { ...prev, qr_payload: res.qr_payload, qr_version: res.qr_version, qr_updated_at: res.qr_updated_at }
          : prev
      );
      toast.success(res.message);
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "Failed to regenerate QR.");
    } finally {
      setSaving(false);
    }
  }

  async function handleSaveProfile(e: FormEvent) {
    e.preventDefault();
    setSaving(true);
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
      toast.success(res.message);
      await loadAll();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "Could not save profile.");
    } finally {
      setSaving(false);
    }
  }

  async function handleAddWorkout(e: FormEvent) {
    e.preventDefault();
    setSaving(true);
    try {
      await apiFetch("/api/user/workouts", {
        method: "POST",
        body: JSON.stringify({ title: wTitle, exercises: wExercises, duration_min: wDuration, feeling: wFeeling }),
      });
      setWTitle("");
      setWExercises("");
      toast.success("Workout logged successfully!");
      await loadAll();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "Could not log workout.");
    } finally {
      setSaving(false);
    }
  }

  async function handleDeleteWorkout(id: number) {
    setSaving(true);
    try {
      await apiFetch(`/api/user/workouts/${id}`, { method: "DELETE" });
      toast("Workout entry removed.");
      await loadAll();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "Could not delete workout.");
    } finally {
      setSaving(false);
    }
  }

  async function handleBook(classId: number) {
    setSaving(true);
    try {
      const res = await apiFetch<{ message: string }>("/api/user/bookings", {
        method: "POST",
        body: JSON.stringify({ class_id: classId, session_date: bookingDate }),
      });
      toast.success(res.message);
      await Promise.all([loadAll(), loadClasses(bookingDate)]);
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "Booking failed.");
    } finally {
      setSaving(false);
    }
  }

  async function handleCancelBooking(id: number) {
    setSaving(true);
    try {
      await apiFetch(`/api/user/bookings/${id}`, { method: "DELETE" });
      toast("Class booking cancelled.");
      await Promise.all([loadAll(), loadClasses(bookingDate)]);
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "Could not cancel booking.");
    } finally {
      setSaving(false);
    }
  }

  async function handleMarkMessageRead(id: number) {
    try {
      await apiFetch(`/api/user/messages/${id}/read`, { method: "POST" });
      toast.success("Marked as read");
      await loadAll();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "Could not mark message as read.");
    }
  }

  async function handleChangePassword(e: FormEvent) {
    e.preventDefault();
    setSaving(true);
    try {
      await apiFetch("/api/auth/change-password", {
        method: "POST",
        body: JSON.stringify({ current_password: curPw, new_password: newPw }),
      });
      toast.success("Password updated. Signing out…");
      router.replace("/login");
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "Password change failed.");
    } finally {
      setSaving(false);
    }
  }

  async function handleRevokeSession(id: string) {
    try {
      await apiFetch(`/api/auth/sessions/${encodeURIComponent(id)}`, { method: "DELETE" });
      toast.success("Session revoked.");
      await loadAll();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "Could not revoke session.");
    }
  }

  if (loading || !data) return <PortalSkeleton title="Loading member dashboard…" />;

  const firstName = data.full_name.trim().split(/\s+/)[0] || "Member";
  const weeklyGoalPct = Math.min(
    100,
    Math.round((data.streak.visits_this_week / Math.max(1, data.streak.weekly_target)) * 100)
  );
  const membershipElapsedPct = computeMembershipProgress(data.membership.start_date, data.membership.expires);
  const daysLeftDisplay = Math.max(0, data.membership.days_until_expiry);
  const latestWorkout = data.workouts[0] || null;
  const nextBooking = data.bookings[0] || null;
  const whatsappValid = /^[1-9][0-9]{7,14}$/.test(CLUB.whatsappDigits);

  const filteredWorkouts = data.workouts.filter((w) => {
    const q = workoutQuery.trim().toLowerCase();
    if (!q) return true;
    return (
      w.title.toLowerCase().includes(q) ||
      w.exercises.toLowerCase().includes(q) ||
      w.feeling.toLowerCase().includes(q)
    );
  });

  const filteredPayments = data.payments.filter((p) => {
    const q = paymentQuery.trim().toLowerCase();
    if (!q) return true;
    return (
      (p.plan_name || "").toLowerCase().includes(q) ||
      (p.reference || "").toLowerCase().includes(q) ||
      p.method.toLowerCase().includes(q) ||
      p.status.toLowerCase().includes(q)
    );
  });

  const navItems: Array<{ key: TabKey; label: string; Icon: typeof LayoutDashboard; count?: number }> = [
    { key: "dashboard", label: "Dashboard", Icon: LayoutDashboard },
    { key: "membership", label: "Membership", Icon: Gem },
    { key: "classes", label: "Classes", Icon: CalendarDays, count: data.bookings.length || undefined },
    { key: "workouts", label: "Workouts", Icon: Dumbbell },
    { key: "payments", label: "Payments", Icon: CreditCard },
    {
      key: "notifications",
      label: "Notifications",
      Icon: Bell,
      count: data.unread_messages_count || undefined,
    },
    { key: "profile", label: "Profile", Icon: UserIcon },
    { key: "settings", label: "Settings", Icon: Settings },
    { key: "support", label: "Support", Icon: HelpCircle },
  ];

  const tabTitles: Record<TabKey, { title: string; sub: string }> = {
    dashboard: {
      title: `${getGreeting()}, ${firstName}`,
      sub: `Let's crush your fitness goals today · ${data.gym_name}`,
    },
    membership: {
      title: "Membership & Renewal",
      sub: "Plan validity, locked fee snapshot, and cycle progress",
    },
    classes: {
      title: "Classes & Booking",
      sub: "Reserve coached sessions with live remaining spot counts",
    },
    workouts: {
      title: "Workout Logging",
      sub: "Record training sessions, exercises, duration, and intensity",
    },
    payments: {
      title: "Payments & Invoices",
      sub: "Your personal fee ledger, receipts, and payment status",
    },
    notifications: {
      title: "Notifications & Announcements",
      sub: "Club updates and personal membership reminders",
    },
    profile: {
      title: "Profile & Fitness Goals",
      sub: "Keep your contact info, weekly target, and emergency contact up to date",
    },
    settings: {
      title: "Settings & Security",
      sub: "Manage password and active device sessions",
    },
    support: {
      title: "Support & Club Desk",
      sub: `Reach ${data.gym_name} front desk or visit the main website`,
    },
  };

  return (
    <div className="mp-shell">
      <Toaster position="top-right" toastOptions={TOAST_OPTS} />

      <div
        className={`mp-backdrop${drawerOpen ? " is-open" : ""}`}
        onClick={() => setDrawerOpen(false)}
        aria-hidden="true"
      />

      {/* ==================== SIDEBAR ==================== */}
      <aside className={`mp-sidebar${drawerOpen ? " is-open" : ""}`} aria-label="Member navigation">
        <div className="mp-brand">
          <Link href="/" className="mp-brand-left" style={{ textDecoration: "none" }}>
            <img src="/images/tmf-logo.png" alt={CLUB.name} className="mp-brand-mark" />
            <div>
              <span className="mp-brand-title">TMF</span>
              <span className="mp-brand-sub">Member Portal</span>
            </div>
          </Link>
          <button
            type="button"
            className="mp-close-drawer"
            aria-label="Close navigation"
            onClick={() => setDrawerOpen(false)}
          >
            <X size={20} />
          </button>
        </div>

        <nav className="mp-nav" role="tablist" aria-orientation="vertical">
          {navItems.map(({ key, label, Icon, count }) => {
            const active = tab === key;
            return (
              <button
                key={key}
                type="button"
                role="tab"
                aria-selected={active}
                className={`mp-nav-btn${active ? " is-active" : ""}`}
                onClick={() => selectTab(key)}
              >
                {active ? (
                  <motion.span
                    layoutId="mp-active-nav"
                    className="mp-nav-active-pill"
                    transition={{ type: "spring", stiffness: 420, damping: 32 }}
                  />
                ) : null}
                <span className="mp-nav-btn-left">
                  <Icon size={17} aria-hidden="true" />
                  <span>{label}</span>
                </span>
                {count ? <span className="mp-nav-count">{count}</span> : null}
              </button>
            );
          })}
        </nav>

        <div className="mp-sidebar-footer">
          <motion.button
            whileHover={{ x: 2 }}
            whileTap={{ scale: 0.98 }}
            type="button"
            className="mp-logout-btn"
            onClick={() => void handleLogout(false)}
          >
            <LogOut size={17} aria-hidden="true" />
            <span>Log out</span>
          </motion.button>
        </div>
      </aside>

      {/* ==================== MAIN CONTENT ==================== */}
      <main className="mp-main">
        <header className="mp-topbar">
          <div className="mp-topbar-left">
            <button
              type="button"
              className="mp-mobile-menu"
              aria-label="Open menu"
              onClick={() => setDrawerOpen(true)}
            >
              <Menu size={19} />
            </button>
            <motion.div
              key={tab}
              initial={{ opacity: 0, y: 6 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.25 }}
              style={{ minWidth: 0 }}
            >
              <h1 className="mp-greeting">{tabTitles[tab].title}</h1>
              <p className="mp-subtitle">{tabTitles[tab].sub}</p>
            </motion.div>
          </div>

          <div className="mp-topbar-right">
            <motion.button
              whileHover={{ scale: 1.06 }}
              whileTap={{ scale: 0.94 }}
              type="button"
              className="mp-icon-btn"
              aria-label="Expand QR Entry Pass"
              onClick={() => setQrModalOpen(true)}
              title="Quick QR Pass"
            >
              <QrCode size={18} />
            </motion.button>
            <motion.button
              whileHover={{ scale: 1.06 }}
              whileTap={{ scale: 0.94 }}
              type="button"
              className="mp-icon-btn"
              aria-label="Notifications"
              onClick={() => selectTab("notifications")}
            >
              <Bell size={18} className={data.unread_messages_count > 0 ? "mp-bell-ring" : ""} />
              {data.unread_messages_count > 0 ? (
                <span className="mp-bell-dot">{data.unread_messages_count}</span>
              ) : null}
            </motion.button>
            <motion.button
              whileHover={{ scale: 1.03 }}
              whileTap={{ scale: 0.97 }}
              type="button"
              className="mp-avatar-chip"
              onClick={() => selectTab("profile")}
              aria-label="Open profile"
            >
              <span className="mp-avatar">{getInitials(data.full_name)}</span>
              <span className="mp-avatar-meta">
                <strong>{firstName}</strong>
                <small>{data.code}</small>
              </span>
            </motion.button>
          </div>
        </header>

        <AnimatePresence mode="wait">
          <motion.div
            key={tab}
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -8 }}
            transition={{ duration: 0.24, ease: [0.22, 1, 0.36, 1] }}
            style={{ display: "flex", flexDirection: "column", gap: "1.1rem" }}
          >
            {data.payment_summary &&
            data.payment_summary.pending_amount > 0 &&
            (data.payment_summary.payment_status === "PARTIAL" || data.payment_summary.payment_status === "PENDING") &&
            (tab === "dashboard" || tab === "membership" || tab === "payments") ? (
              <motion.div
                initial={{ opacity: 0, y: -8 }}
                animate={{ opacity: 1, y: 0 }}
                role="alert"
                className="mp-card"
                style={{
                  borderColor: data.payment_summary.grace_expired
                    ? "rgba(239, 35, 60, 0.65)"
                    : "rgba(245, 158, 11, 0.55)",
                  background: data.payment_summary.grace_expired
                    ? "linear-gradient(125deg, rgba(239, 35, 60, 0.2), rgba(18, 12, 14, 0.95))"
                    : "linear-gradient(125deg, rgba(245, 158, 11, 0.16), rgba(18, 15, 10, 0.95))",
                  display: "flex",
                  flexWrap: "wrap",
                  alignItems: "center",
                  justifyContent: "space-between",
                  gap: ".85rem",
                  padding: ".95rem 1.15rem",
                }}
              >
                <div style={{ display: "flex", alignItems: "flex-start", gap: ".75rem", flex: "1 1 280px" }}>
                  <AlertTriangle
                    size={20}
                    color={data.payment_summary.grace_expired ? "#ff5d6e" : "#fbbf24"}
                    style={{ marginTop: "2px", flexShrink: 0 }}
                  />
                  <div>
                    <strong style={{ color: "#fff", fontSize: ".95rem", display: "block" }}>
                      {data.payment_summary.grace_expired
                        ? `Payment Overdue — ₹${data.payment_summary.pending_amount.toLocaleString("en-IN")} Pending`
                        : `Pending Balance: ₹${data.payment_summary.pending_amount.toLocaleString("en-IN")} Due`}
                    </strong>
                    <p style={{ margin: ".2rem 0 0", fontSize: ".83rem", color: "#e4e4e7" }}>
                      {data.payment_summary.grace_expired ? (
                        <>
                          Your 7-day grace period ended on{" "}
                          <strong>{data.payment_summary.grace_deadline || data.membership.payment_due}</strong>. Pay the
                          full remaining balance so an admin can restore access.
                        </>
                      ) : (
                        <>
                          {data.payment_summary.original_payment_date
                            ? `Original payment: ${data.payment_summary.original_payment_date} · `
                            : ""}
                          Please clear the full balance by{" "}
                          <strong>{data.payment_summary.grace_deadline || data.membership.payment_due}</strong>{" "}
                          {typeof data.payment_summary.grace_days_left === "number" ? (
                            <span className="mp-pill mp-pill-amber" style={{ marginLeft: ".25rem" }}>
                              {data.payment_summary.grace_days_left <= 0
                                ? "Due today!"
                                : data.payment_summary.grace_days_left === 1
                                  ? "1 day left"
                                  : `${data.payment_summary.grace_days_left} days left`}
                            </span>
                          ) : null}{" "}
                          to avoid automatic account suspension.
                        </>
                      )}
                    </p>
                  </div>
                </div>
                <div style={{ display: "flex", gap: ".5rem", flexWrap: "wrap" }}>
                  {tab !== "payments" ? (
                    <button type="button" className="mp-btn-ghost" onClick={() => selectTab("payments")}>
                      View Ledger
                    </button>
                  ) : null}
                  <button type="button" className="mp-btn" onClick={() => selectTab("support")}>
                    Pay at Front Desk
                  </button>
                </div>
              </motion.div>
            ) : null}

            {/* ==================== DASHBOARD ==================== */}
            {tab === "dashboard" && (
              <>
                {/* Row 1: 4 Animated KPI Stat Cards */}
                <section className="mp-kpi-grid" aria-label="Key metrics">
                  <motion.div
                    {...cardMotion}
                    transition={{ delay: 0.02, duration: 0.32 }}
                    whileHover={{ y: -3 }}
                    className="mp-kpi mp-kpi-accent"
                  >
                    <div className="mp-kpi-top">
                      <span className="mp-kpi-label">Membership Plan</span>
                      <span className="mp-kpi-icon">
                        <Gem size={16} />
                      </span>
                    </div>
                    <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: ".5rem" }}>
                      <span className="mp-kpi-val" style={{ fontSize: "1.22rem" }}>
                        {data.membership.plan}
                      </span>
                      <span className={`mp-pill ${membershipPillClass(data.membership.status)}`}>
                        {data.membership.status === "ACTIVE" ? <span className="mp-live-dot" /> : null}
                        {data.membership.status}
                      </span>
                    </div>
                    <div className="mp-kpi-foot">
                      <span>{data.membership.expires ? `Expires ${data.membership.expires}` : "No expiry date"}</span>
                    </div>
                  </motion.div>

                  <motion.div
                    {...cardMotion}
                    transition={{ delay: 0.07, duration: 0.32 }}
                    whileHover={{ y: -3 }}
                    className="mp-kpi"
                  >
                    <div className="mp-kpi-top">
                      <span className="mp-kpi-label">Days Remaining</span>
                      <span className="mp-kpi-icon">
                        <Clock size={16} />
                      </span>
                    </div>
                    <div className="mp-kpi-val">
                      <CountUp target={daysLeftDisplay} />
                    </div>
                    <div className="mp-kpi-foot">
                      <span>{data.membership.days_until_expiry < 0 ? "Membership expired" : "Until next renewal"}</span>
                    </div>
                  </motion.div>

                  <motion.div
                    {...cardMotion}
                    transition={{ delay: 0.12, duration: 0.32 }}
                    whileHover={{ y: -3 }}
                    className="mp-kpi"
                  >
                    <div className="mp-kpi-top">
                      <span className="mp-kpi-label">Attendance (This Month)</span>
                      <span className="mp-kpi-icon">
                        <Activity size={16} />
                      </span>
                    </div>
                    <div className="mp-kpi-val">
                      <CountUp target={data.streak.visits_this_month} />
                      <span style={{ fontSize: ".88rem", color: "#a1a1aa", fontWeight: 600 }}> visits</span>
                    </div>
                    <div>
                      <div className="mp-progress-track">
                        <motion.div
                          initial={{ width: 0 }}
                          animate={{ width: `${weeklyGoalPct}%` }}
                          transition={{ duration: 0.9, ease: [0.22, 1, 0.36, 1] }}
                          className="mp-progress-fill"
                        />
                      </div>
                      <div className="mp-kpi-foot" style={{ marginTop: ".3rem" }}>
                        <span>
                          Week: {data.streak.visits_this_week}/{data.streak.weekly_target}d
                        </span>
                        <span style={{ color: "#ff5d6e", fontWeight: 700 }}>{weeklyGoalPct}%</span>
                      </div>
                    </div>
                  </motion.div>

                  <motion.div
                    {...cardMotion}
                    transition={{ delay: 0.17, duration: 0.32 }}
                    whileHover={{ y: -3 }}
                    className="mp-kpi"
                  >
                    <div className="mp-kpi-top">
                      <span className="mp-kpi-label">Consistency Streak</span>
                      <span className="mp-kpi-icon">
                        <Flame size={16} />
                      </span>
                    </div>
                    <div className="mp-kpi-val">
                      <CountUp target={data.streak.week_streak} />
                      <span style={{ fontSize: ".88rem", color: "#a1a1aa", fontWeight: 600 }}> wks</span>
                    </div>
                    <div className="mp-kpi-foot">
                      <span>All-time: {data.total_visits} check-ins</span>
                    </div>
                  </motion.div>
                </section>

                {/* Row 2: Entry QR (Laser Scan) + Photo Workout Card + Photo Class Card */}
                <section className="mp-hero-grid">
                  <motion.div
                    {...cardMotion}
                    transition={{ delay: 0.1, duration: 0.36 }}
                    className="mp-card mp-card-glow"
                  >
                    <div className="mp-card-head">
                      <h2 className="mp-card-title">
                        <QrCode size={17} color="#ef233c" />
                        My Entry Pass
                      </h2>
                      <div style={{ display: "flex", alignItems: "center", gap: ".4rem" }}>
                        <span className="mp-pill mp-pill-neutral">v{data.qr_version}</span>
                        <button
                          type="button"
                          className="mp-icon-btn"
                          style={{ width: 28, height: 28, borderRadius: ".45rem" }}
                          onClick={() => setQrModalOpen(true)}
                          aria-label="Enlarge QR code"
                          title="Fullscreen QR"
                        >
                          <Maximize2 size={13} />
                        </button>
                      </div>
                    </div>
                    <div
                      className="mp-qr-frame"
                      onClick={() => setQrModalOpen(true)}
                      style={{ cursor: "pointer" }}
                      title="Click to enlarge QR pass"
                    >
                      <span className="mp-qr-laser" aria-hidden="true" />
                      <MemberQrCode
                        value={data.qr_payload || data.code}
                        code={data.code}
                        memberName={data.full_name}
                        size={156}
                        showDownload
                        label="Scan at Gym"
                      />
                    </div>
                    <p className="mp-qr-hint">Persisted HMAC-SHA256 pass · Tap QR to enlarge</p>
                    <div style={{ display: "flex", gap: ".5rem", justifyContent: "center", flexWrap: "wrap" }}>
                      <motion.button
                        whileHover={{ scale: 1.03 }}
                        whileTap={{ scale: 0.96 }}
                        type="button"
                        className="mp-btn-ghost"
                        disabled={saving}
                        onClick={handleRegenerateQr}
                      >
                        <RefreshCw size={14} className={saving ? "spin" : ""} />
                        <span>{saving ? "Rotating…" : "Regenerate Pass"}</span>
                      </motion.button>
                    </div>
                  </motion.div>

                  <motion.div
                    {...cardMotion}
                    transition={{ delay: 0.16, duration: 0.36 }}
                    whileHover={{ y: -3 }}
                    className="mp-card mp-photo-card"
                  >
                    <img src="/images/gym-18.jpeg" alt="" className="mp-photo-bg" aria-hidden="true" />
                    <div className="mp-photo-scrim" aria-hidden="true" />
                    <div className="mp-feature-box">
                      <div>
                        <div className="mp-card-head">
                          <h2 className="mp-card-title">
                            <Dumbbell size={17} color="#ef233c" />
                            Latest Workout
                          </h2>
                          {latestWorkout ? (
                            <span className="mp-pill mp-pill-red">{latestWorkout.feeling}</span>
                          ) : (
                            <span className="mp-pill mp-pill-neutral">Journal</span>
                          )}
                        </div>
                        {latestWorkout ? (
                          <div style={{ marginTop: ".6rem" }}>
                            <strong style={{ fontSize: "1.28rem", color: "#fff", display: "block" }}>
                              {latestWorkout.title}
                            </strong>
                            <p style={{ margin: ".3rem 0", fontSize: ".84rem", color: "#d4d4d8" }}>
                              {latestWorkout.duration_min} min · Logged {latestWorkout.day}
                            </p>
                            <p style={{ margin: ".45rem 0 0", fontSize: ".83rem", color: "#b4b4bc" }}>
                              {latestWorkout.exercises}
                            </p>
                          </div>
                        ) : (
                          <div style={{ marginTop: ".65rem" }}>
                            <strong style={{ fontSize: "1.18rem", color: "#fff", display: "block" }}>
                              Ready to train?
                            </strong>
                            <p style={{ margin: ".35rem 0 0", fontSize: ".85rem", color: "#c4c4cc" }}>
                              Log your exercises, sets, duration, and intensity to build your personal workout journal.
                            </p>
                          </div>
                        )}
                      </div>
                      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: ".5rem" }}>
                        <span style={{ fontSize: ".78rem", color: "#a1a1aa" }}>
                          {data.workouts.length} logged session{data.workouts.length === 1 ? "" : "s"}
                        </span>
                        <motion.button
                          whileHover={{ scale: 1.04 }}
                          whileTap={{ scale: 0.96 }}
                          type="button"
                          className="mp-btn"
                          onClick={() => selectTab("workouts")}
                        >
                          <span>{latestWorkout ? "Log Workout" : "Start Workout"}</span>
                          <ArrowRight size={15} />
                        </motion.button>
                      </div>
                    </div>
                  </motion.div>

                  <motion.div
                    {...cardMotion}
                    transition={{ delay: 0.22, duration: 0.36 }}
                    whileHover={{ y: -3 }}
                    className="mp-card mp-photo-card"
                  >
                    <img src="/images/gym-16.jpeg" alt="" className="mp-photo-bg" aria-hidden="true" />
                    <div className="mp-photo-scrim" aria-hidden="true" />
                    <div className="mp-feature-box">
                      <div>
                        <div className="mp-card-head">
                          <h2 className="mp-card-title">
                            <CalendarDays size={17} color="#ef233c" />
                            Upcoming Class
                          </h2>
                          {nextBooking ? (
                            <span className="mp-pill mp-pill-green">
                              <span className="mp-live-dot" />
                              Booked
                            </span>
                          ) : (
                            <span className="mp-pill mp-pill-neutral">Schedule</span>
                          )}
                        </div>
                        {nextBooking ? (
                          <div style={{ marginTop: ".6rem" }}>
                            <strong style={{ fontSize: "1.28rem", color: "#fff", display: "block" }}>
                              {nextBooking.title}
                            </strong>
                            <p style={{ margin: ".3rem 0", fontSize: ".84rem", color: "#d4d4d8" }}>
                              {nextBooking.session_date} · {nextBooking.start_time}
                            </p>
                            <p style={{ margin: ".3rem 0 0", fontSize: ".83rem", color: "#b4b4bc" }}>
                              Coach: {nextBooking.coach}
                            </p>
                          </div>
                        ) : (
                          <div style={{ marginTop: ".65rem" }}>
                            <strong style={{ fontSize: "1.18rem", color: "#fff", display: "block" }}>
                              Reserve your spot
                            </strong>
                            <p style={{ margin: ".35rem 0 0", fontSize: ".85rem", color: "#c4c4cc" }}>
                              Browse live coached classes and lock in your seat with real-time spot availability.
                            </p>
                          </div>
                        )}
                      </div>
                      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: ".5rem" }}>
                        <span style={{ fontSize: ".78rem", color: "#a1a1aa" }}>
                          {data.bookings.length} active booking{data.bookings.length === 1 ? "" : "s"}
                        </span>
                        <motion.button
                          whileHover={{ scale: 1.04 }}
                          whileTap={{ scale: 0.96 }}
                          type="button"
                          className="mp-btn"
                          onClick={() => selectTab("classes")}
                        >
                          <span>Book Class</span>
                          <ArrowRight size={15} />
                        </motion.button>
                      </div>
                    </div>
                  </motion.div>
                </section>

                {/* Row 3: Interactive Recharts + Circular Quick Actions */}
                <section className="mp-analytics-grid">
                  <AreaLineChart
                    heading="Attendance Trend"
                    subtitle="Your 7-day check-in curve"
                    points={data.chart.map((c) => ({ label: c.weekday, value: c.count, hint: c.date_label }))}
                  />
                  <AttendanceChart heading="Weekly Activity" series={data.chart} />
                  <div className="mp-card">
                    <div className="mp-card-head">
                      <h2 className="mp-card-title">
                        <Sparkles size={16} color="#ef233c" />
                        Quick Actions
                      </h2>
                    </div>
                    <div className="mp-quick-grid">
                      {[
                        { label: "Entry QR", Icon: QrCode, action: () => setQrModalOpen(true) },
                        { label: "Book Class", Icon: Calendar, action: () => selectTab("classes") },
                        { label: "Log Workout", Icon: Dumbbell, action: () => selectTab("workouts") },
                        { label: "Payments", Icon: CreditCard, action: () => selectTab("payments") },
                      ].map(({ label, Icon, action }) => (
                        <motion.button
                          key={label}
                          whileHover={{ y: -3, scale: 1.02 }}
                          whileTap={{ scale: 0.95 }}
                          type="button"
                          className="mp-quick-btn"
                          onClick={action}
                        >
                          <span className="mp-quick-circle">
                            <Icon size={18} />
                          </span>
                          <span>{label}</span>
                        </motion.button>
                      ))}
                    </div>
                  </div>
                </section>

                {/* Row 4: Recent Attendance History */}
                <section className="mp-card">
                  <div className="mp-card-head">
                    <h2 className="mp-card-title">
                      <CheckCircle2 size={17} color="#ef233c" />
                      My Attendance History
                    </h2>
                    <span className="mp-pill mp-pill-neutral">{data.total_visits} total</span>
                  </div>
                  {data.visits.length ? (
                    <div className="mp-table-wrap">
                      <table className="mp-table">
                        <thead>
                          <tr>
                            <th>Date</th>
                            <th>Time</th>
                            <th>Gym</th>
                            <th>Method</th>
                          </tr>
                        </thead>
                        <tbody>
                          {data.visits.slice(0, 20).map((v, idx) => (
                            <tr key={`${v.day}-${idx}`}>
                              <td>{v.day}</td>
                              <td>{v.time}</td>
                              <td>{v.gym_name || data.gym_name}</td>
                              <td>
                                <code>{v.method || "QR"}</code>
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  ) : (
                    <p style={{ margin: 0, color: "#a1a1aa", fontSize: ".88rem" }}>
                      No check-ins recorded yet. Show your Entry QR Pass at the gym entrance to log your first visit.
                    </p>
                  )}
                </section>
              </>
            )}

            {/* ==================== MEMBERSHIP ==================== */}
            {tab === "membership" && (
              <div className="mp-two-col">
                <section className="mp-card mp-card-glow mp-photo-card">
                  <img src="/images/portal-gym-bg.jpg" alt="" className="mp-photo-bg" aria-hidden="true" />
                  <div className="mp-photo-scrim" aria-hidden="true" />
                  <div className="mp-card-head">
                    <h2 className="mp-card-title">Your Membership</h2>
                    <span className={`mp-pill ${membershipPillClass(data.membership.status)}`}>
                      {data.membership.status === "ACTIVE" ? <span className="mp-live-dot" /> : null}
                      {data.membership.status}
                    </span>
                  </div>

                  <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "1rem", flexWrap: "wrap" }}>
                    <div>
                      <strong style={{ fontSize: "1.75rem", color: "#fff", display: "block" }}>
                        {data.membership.plan}
                      </strong>
                      <span style={{ color: "#c4c4cc", fontSize: ".88rem" }}>
                        {data.membership.purchased_price > 0
                          ? `₹${data.membership.purchased_price.toLocaleString("en-IN")} locked rate`
                          : "Assigned by front desk"}
                      </span>
                    </div>
                    <RadialRing percent={membershipElapsedPct} label="Elapsed" size={112} />
                  </div>

                  <div className="mp-info-grid" style={{ marginTop: "1rem" }}>
                    <div className="mp-info-tile">
                      <span>Started</span>
                      <strong>{data.membership.start_date || "—"}</strong>
                    </div>
                    <div className="mp-info-tile">
                      <span>Expires</span>
                      <strong>{data.membership.expires || "—"}</strong>
                    </div>
                    <div className="mp-info-tile">
                      <span>Payment Due</span>
                      <strong>{data.membership.payment_due || "—"}</strong>
                    </div>
                    <div className="mp-info-tile">
                      <span>Days Remaining</span>
                      <strong>{daysLeftDisplay} days</strong>
                    </div>
                  </div>

                  <div style={{ display: "flex", flexWrap: "wrap", gap: ".6rem", marginTop: "1.1rem" }}>
                    <motion.button whileTap={{ scale: 0.96 }} type="button" className="mp-btn" onClick={() => selectTab("payments")}>
                      <Receipt size={15} />
                      <span>View Payments</span>
                    </motion.button>
                    <motion.button whileTap={{ scale: 0.96 }} type="button" className="mp-btn-ghost" onClick={() => selectTab("support")}>
                      <Phone size={15} />
                      <span>Contact Desk to Renew</span>
                    </motion.button>
                  </div>
                </section>

                <section className="mp-card">
                  <div className="mp-card-head">
                    <h2 className="mp-card-title">Fee Summary</h2>
                    {data.payment_summary ? (
                      <span
                        className={`mp-pill ${
                          data.payment_summary.payment_status === "PAID"
                            ? "mp-pill-green"
                            : data.payment_summary.payment_status === "PARTIAL"
                              ? "mp-pill-amber"
                              : data.payment_summary.payment_status === "PENDING"
                                ? "mp-pill-red"
                                : "mp-pill-neutral"
                        }`}
                      >
                        {data.payment_summary.payment_status}
                      </span>
                    ) : null}
                  </div>
                  {data.payment_summary && data.payment_summary.payment_status !== "NONE" ? (
                    <div className="mp-list">
                      <div className="mp-row-card">
                        <span>Plan Amount</span>
                        <strong>₹{data.payment_summary.plan_amount.toLocaleString("en-IN")}</strong>
                      </div>
                      <div className="mp-row-card">
                        <span>Total Paid</span>
                        <strong style={{ color: "#4ade80" }}>
                          ₹{data.payment_summary.paid_amount.toLocaleString("en-IN")}
                        </strong>
                      </div>
                      <div className="mp-row-card">
                        <span>Pending Balance</span>
                        <strong style={{ color: data.payment_summary.pending_amount > 0 ? "#ff6b7a" : "#4ade80" }}>
                          ₹{data.payment_summary.pending_amount.toLocaleString("en-IN")}
                        </strong>
                      </div>
                    </div>
                  ) : (
                    <p style={{ color: "#a1a1aa", fontSize: ".88rem" }}>No active plan fee breakdown available.</p>
                  )}
                  <div className="mp-info-tile" style={{ marginTop: "1rem" }}>
                    <span>Training Focus</span>
                    <strong>{data.streak.focus}</strong>
                  </div>
                </section>
              </div>
            )}

            {/* ==================== CLASSES ==================== */}
            {tab === "classes" && (
              <section className="mp-card">
                <div className="mp-card-head" style={{ flexWrap: "wrap" }}>
                  <div className="mp-subtabs" style={{ marginBottom: 0 }}>
                    {(
                      [
                        ["all", `All Classes (${classes.length})`],
                        ["bookings", `My Bookings (${data.bookings.length})`],
                      ] as const
                    ).map(([k, lbl]) => (
                      <button
                        key={k}
                        type="button"
                        className={`mp-subtab${classSubTab === k ? " is-active" : ""}`}
                        onClick={() => setClassSubTab(k)}
                      >
                        {classSubTab === k ? (
                          <motion.span
                            layoutId="mp-class-subtab"
                            className="mp-subtab-pill"
                            transition={{ type: "spring", stiffness: 450, damping: 32 }}
                          />
                        ) : null}
                        <span>{lbl}</span>
                      </button>
                    ))}
                  </div>
                  {classSubTab === "all" ? (
                    <input
                      type="date"
                      value={bookingDate}
                      min={new Date().toISOString().slice(0, 10)}
                      onChange={(e) => setBookingDate(e.target.value)}
                      style={{
                        width: "auto",
                        padding: ".45rem .65rem",
                        background: "#0d0d11",
                        border: "1px solid rgba(255,255,255,0.14)",
                        borderRadius: ".55rem",
                        color: "#fff",
                      }}
                    />
                  ) : null}
                </div>

                <div className="mp-list">
                  {classSubTab === "all" ? (
                    classes.length ? (
                      classes.map((c, idx) => {
                        const booked = data.bookings.some((b) => b.class_id === c.id && b.session_date === bookingDate);
                        const totalCap = c.capacity || c.spots_left || 1;
                        const bookedCnt = c.booked_count ?? Math.max(0, totalCap - c.spots_left);
                        const pct = Math.min(100, Math.round((bookedCnt / totalCap) * 100));
                        return (
                          <motion.div
                            key={c.id}
                            initial={{ opacity: 0, y: 10 }}
                            animate={{ opacity: 1, y: 0 }}
                            transition={{ delay: idx * 0.04 }}
                            className="mp-row-card"
                          >
                            <div style={{ minWidth: 0, flex: "1 1 220px" }}>
                              <div style={{ display: "flex", alignItems: "center", gap: ".5rem", flexWrap: "wrap" }}>
                                <strong>{c.title}</strong>
                                {c.level ? <span className="mp-pill mp-pill-neutral">{c.level}</span> : null}
                              </div>
                              <p>
                                {c.day_of_week} · {c.start_time} ({c.duration_min} min) · Coach {c.coach}
                              </p>
                            </div>
                            <div style={{ display: "flex", alignItems: "center", gap: ".85rem" }}>
                              <div style={{ textAlign: "right" }}>
                                <span
                                  className={`mp-pill ${
                                    c.spots_left <= 0
                                      ? "mp-pill-red"
                                      : c.spots_left <= 3
                                        ? "mp-pill-amber"
                                        : "mp-pill-green"
                                  }`}
                                >
                                  {`${bookedCnt}/${totalCap}`}
                                </span>
                                <div className="mp-cap-bar">
                                  <div className="mp-cap-fill" style={{ width: `${pct}%` }} />
                                </div>
                              </div>
                              <motion.button
                                whileTap={{ scale: 0.95 }}
                                type="button"
                                className={booked || c.spots_left <= 0 ? "mp-btn-ghost" : "mp-btn"}
                                disabled={booked || c.spots_left <= 0 || saving}
                                onClick={() => handleBook(c.id)}
                              >
                                {booked ? "Booked" : c.spots_left <= 0 ? "Full" : "Book"}
                              </motion.button>
                            </div>
                          </motion.div>
                        );
                      })
                    ) : (
                      <p style={{ margin: 0, color: "#a1a1aa" }}>No active classes available in your gym.</p>
                    )
                  ) : data.bookings.length ? (
                    data.bookings.map((b) => (
                      <motion.div
                        key={b.id}
                        initial={{ opacity: 0, y: 8 }}
                        animate={{ opacity: 1, y: 0 }}
                        className="mp-row-card"
                      >
                        <div>
                          <strong>{b.title}</strong>
                          <p>
                            {b.session_date} · {b.start_time} · Coach {b.coach}
                          </p>
                        </div>
                        <motion.button
                          whileTap={{ scale: 0.95 }}
                          type="button"
                          className="mp-btn-danger"
                          disabled={saving}
                          onClick={() => handleCancelBooking(b.id)}
                        >
                          Cancel
                        </motion.button>
                      </motion.div>
                    ))
                  ) : (
                    <p style={{ margin: 0, color: "#a1a1aa" }}>No upcoming bookings yet.</p>
                  )}
                </div>
              </section>
            )}

            {/* ==================== WORKOUTS ==================== */}
            {tab === "workouts" && (
              <div className="mp-two-col">
                <section className="mp-card mp-card-glow">
                  <div className="mp-card-head">
                    <h2 className="mp-card-title">
                      <Dumbbell size={17} color="#ef233c" />
                      Log Workout
                    </h2>
                  </div>
                  <form onSubmit={handleAddWorkout}>
                    <label>
                      Session Title
                      <input
                        required
                        placeholder="e.g. Chest + Triceps"
                        value={wTitle}
                        onChange={(e) => setWTitle(e.target.value)}
                      />
                    </label>
                    <label>
                      Exercises &amp; Sets
                      <textarea
                        required
                        rows={4}
                        placeholder="Bench Press 4x10 @ 60kg, Incline DB Press 3x12, Cable Fly 3x15…"
                        value={wExercises}
                        onChange={(e) => setWExercises(e.target.value)}
                      />
                    </label>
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
                      Session Feeling
                      <div className="mp-feeling-row">
                        {FEELINGS.map((f) => (
                          <motion.button
                            key={f}
                            whileTap={{ scale: 0.94 }}
                            type="button"
                            className={`mp-feeling-btn${wFeeling === f ? " is-active" : ""}`}
                            onClick={() => setWFeeling(f)}
                          >
                            {f}
                          </motion.button>
                        ))}
                      </div>
                    </label>
                    <motion.button
                      whileHover={{ scale: 1.015 }}
                      whileTap={{ scale: 0.97 }}
                      type="submit"
                      className="mp-btn"
                      style={{ width: "100%", marginTop: ".5rem" }}
                      disabled={saving}
                    >
                      {saving ? "Saving…" : "Save Workout"}
                    </motion.button>
                  </form>
                </section>

                <section className="mp-card">
                  <div className="mp-card-head" style={{ flexWrap: "wrap" }}>
                    <h2 className="mp-card-title">Workout Journal</h2>
                    <div className="mp-search-wrap">
                      <Search size={14} className="mp-search-icon" />
                      <input
                        type="search"
                        className="mp-search-input"
                        placeholder="Search workouts…"
                        value={workoutQuery}
                        onChange={(e) => setWorkoutQuery(e.target.value)}
                      />
                    </div>
                  </div>
                  <div className="mp-list">
                    {filteredWorkouts.length ? (
                      filteredWorkouts.map((w, idx) => (
                        <motion.div
                          key={w.id}
                          initial={{ opacity: 0, y: 10 }}
                          animate={{ opacity: 1, y: 0 }}
                          transition={{ delay: idx * 0.03 }}
                          className="mp-row-card"
                          style={{ alignItems: "flex-start" }}
                        >
                          <div style={{ flex: "1 1 200px", minWidth: 0 }}>
                            <div style={{ display: "flex", alignItems: "center", gap: ".5rem", flexWrap: "wrap" }}>
                              <strong>{w.title}</strong>
                              <span className="mp-pill mp-pill-red">
                                {w.feeling} · {w.duration_min}m
                              </span>
                            </div>
                            <p style={{ color: "#d4d4d8", marginTop: ".35rem" }}>{w.exercises}</p>
                            <small style={{ color: "#71717a", fontSize: ".75rem" }}>{w.day}</small>
                          </div>
                          <motion.button
                            whileTap={{ scale: 0.92 }}
                            type="button"
                            className="mp-btn-danger"
                            aria-label={`Delete workout ${w.title}`}
                            disabled={saving}
                            onClick={() => void handleDeleteWorkout(w.id)}
                          >
                            <Trash2 size={13} />
                          </motion.button>
                        </motion.div>
                      ))
                    ) : (
                      <p style={{ margin: 0, color: "#a1a1aa" }}>
                        {workoutQuery ? "No matching workouts." : "No workouts logged yet. Add your first session on the left."}
                      </p>
                    )}
                  </div>
                </section>
              </div>
            )}

            {/* ==================== PAYMENTS ==================== */}
            {tab === "payments" && (
              <>
                {data.payment_summary && data.payment_summary.payment_status !== "NONE" ? (
                  <section className="mp-kpi-grid" style={{ gridTemplateColumns: "repeat(3, minmax(0, 1fr))" }}>
                    <div className="mp-kpi">
                      <span className="mp-kpi-label">Plan Amount</span>
                      <div className="mp-kpi-val">
                        ₹<CountUp target={data.payment_summary.plan_amount} />
                      </div>
                    </div>
                    <div className="mp-kpi">
                      <span className="mp-kpi-label">Total Paid</span>
                      <div className="mp-kpi-val" style={{ color: "#4ade80" }}>
                        ₹<CountUp target={data.payment_summary.paid_amount} />
                      </div>
                    </div>
                    <div className="mp-kpi mp-kpi-accent">
                      <span className="mp-kpi-label">Pending Due</span>
                      <div
                        className="mp-kpi-val"
                        style={{ color: data.payment_summary.pending_amount > 0 ? "#ff6b7a" : "#4ade80" }}
                      >
                        ₹<CountUp target={data.payment_summary.pending_amount} />
                      </div>
                    </div>
                  </section>
                ) : null}

                <section className="mp-card">
                  <div className="mp-card-head" style={{ flexWrap: "wrap" }}>
                    <h2 className="mp-card-title">
                      <Receipt size={17} color="#ef233c" />
                      Transactions &amp; Receipts
                    </h2>
                    <div className="mp-search-wrap">
                      <Search size={14} className="mp-search-icon" />
                      <input
                        type="search"
                        className="mp-search-input"
                        placeholder="Search receipt, plan, method…"
                        value={paymentQuery}
                        onChange={(e) => setPaymentQuery(e.target.value)}
                      />
                    </div>
                  </div>
                  {filteredPayments.length ? (
                    <div className="mp-table-wrap">
                      <table className="mp-table">
                        <thead>
                          <tr>
                            <th>Date</th>
                            <th>Plan / Item</th>
                            <th>Method</th>
                            <th>Reference</th>
                            <th>Amount</th>
                            <th>Status</th>
                          </tr>
                        </thead>
                        <tbody>
                          {filteredPayments.map((p) => (
                            <tr key={p.id}>
                              <td>{p.paid_at}</td>
                              <td>{p.plan_name || p.note || "Membership"}</td>
                              <td>{p.method}</td>
                              <td>{p.reference ? <code>{p.reference}</code> : "—"}</td>
                              <td>
                                <strong>₹{p.amount.toLocaleString("en-IN")}</strong>
                                {p.refunded_amount > 0 ? (
                                  <div style={{ fontSize: ".74rem", color: "#fbbf24" }}>
                                    Refunded ₹{p.refunded_amount.toLocaleString("en-IN")}
                                  </div>
                                ) : null}
                              </td>
                              <td>
                                <span
                                  className={`mp-pill ${paymentPillClass(
                                    p.status,
                                    p.amount,
                                    data.payment_summary?.plan_amount
                                  )}`}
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
                    <p style={{ margin: 0, color: "#a1a1aa" }}>
                      {paymentQuery ? "No matching payments found." : "No payments recorded yet."}
                    </p>
                  )}
                </section>
              </>
            )}

            {/* ==================== NOTIFICATIONS ==================== */}
            {tab === "notifications" && (
              <section className="mp-card">
                <div className="mp-card-head" style={{ flexWrap: "wrap" }}>
                  <div className="mp-subtabs" style={{ marginBottom: 0 }}>
                    {(
                      [
                        ["all", "All"],
                        ["announcements", `Announcements (${data.announcements.length})`],
                        ["messages", `Reminders (${data.unread_messages_count} unread)`],
                      ] as const
                    ).map(([k, lbl]) => (
                      <button
                        key={k}
                        type="button"
                        className={`mp-subtab${notifSubTab === k ? " is-active" : ""}`}
                        onClick={() => setNotifSubTab(k)}
                      >
                        {notifSubTab === k ? (
                          <motion.span
                            layoutId="mp-notif-subtab"
                            className="mp-subtab-pill"
                            transition={{ type: "spring", stiffness: 450, damping: 32 }}
                          />
                        ) : null}
                        <span>{lbl}</span>
                      </button>
                    ))}
                  </div>
                </div>

                <div className="mp-list">
                  {(notifSubTab === "all" || notifSubTab === "messages") &&
                    data.messages.map((m) => (
                      <motion.div
                        key={`msg-${m.id}`}
                        initial={{ opacity: 0, y: 8 }}
                        animate={{ opacity: 1, y: 0 }}
                        className="mp-row-card"
                      >
                        <div style={{ flex: "1 1 220px", minWidth: 0 }}>
                          <div style={{ display: "flex", alignItems: "center", gap: ".5rem", flexWrap: "wrap" }}>
                            <strong>{m.title}</strong>
                            <span className={`mp-pill ${m.read ? "mp-pill-green" : "mp-pill-amber"}`}>
                              {m.read ? "Read" : "Unread"}
                            </span>
                          </div>
                          <p>{m.body}</p>
                          <small style={{ color: "#71717a", fontSize: ".74rem" }}>{m.created_at}</small>
                        </div>
                        {!m.read ? (
                          <motion.button
                            whileTap={{ scale: 0.95 }}
                            type="button"
                            className="mp-btn-ghost"
                            onClick={() => void handleMarkMessageRead(m.id)}
                          >
                            Mark read
                          </motion.button>
                        ) : null}
                      </motion.div>
                    ))}

                  {(notifSubTab === "all" || notifSubTab === "announcements") &&
                    data.announcements.map((a) => (
                      <motion.div
                        key={`ann-${a.id}`}
                        initial={{ opacity: 0, y: 8 }}
                        animate={{ opacity: 1, y: 0 }}
                        className="mp-row-card"
                      >
                        <div>
                          <div style={{ display: "flex", alignItems: "center", gap: ".5rem", flexWrap: "wrap" }}>
                            <strong>{a.title}</strong>
                            <span className="mp-pill mp-pill-red">Announcement</span>
                          </div>
                          <p>{a.body}</p>
                          <small style={{ color: "#71717a", fontSize: ".74rem" }}>{a.created_at}</small>
                        </div>
                      </motion.div>
                    ))}

                  {data.messages.length === 0 && data.announcements.length === 0 ? (
                    <p style={{ margin: 0, color: "#a1a1aa" }}>
                      You&apos;re all caught up — no announcements or reminders.
                    </p>
                  ) : null}
                </div>
              </section>
            )}

            {/* ==================== PROFILE ==================== */}
            {tab === "profile" && (
              <div className="mp-two-col">
                <section className="mp-card">
                  <div className="mp-card-head">
                    <h2 className="mp-card-title">
                      <UserIcon size={17} color="#ef233c" />
                      Edit Profile &amp; Goals
                    </h2>
                    <span className={`mp-pill ${data.profile_complete ? "mp-pill-green" : "mp-pill-amber"}`}>
                      {data.profile_complete ? "Complete" : "Incomplete"}
                    </span>
                  </div>
                  <form onSubmit={handleSaveProfile}>
                    <label>
                      Full Name
                      <input required value={fullName} onChange={(e) => setFullName(e.target.value)} />
                    </label>
                    <label>
                      Phone
                      <input value={phone} onChange={(e) => setPhone(e.target.value)} />
                    </label>
                    <div className="grid" style={{ marginTop: 0 }}>
                      <label>
                        Weekly Target (1–7 days)
                        <input
                          type="number"
                          min={1}
                          max={7}
                          value={weeklyTarget}
                          onChange={(e) => setWeeklyTarget(Number(e.target.value))}
                        />
                      </label>
                      <label>
                        Training Focus
                        <input value={focus} onChange={(e) => setFocus(e.target.value)} />
                      </label>
                    </div>
                    <label>
                      Fitness Goal
                      <input value={fitnessGoal} onChange={(e) => setFitnessGoal(e.target.value)} />
                    </label>
                    <label>
                      Emergency Contact
                      <input value={emergencyContact} onChange={(e) => setEmergencyContact(e.target.value)} />
                    </label>
                    <motion.button whileTap={{ scale: 0.97 }} type="submit" className="mp-btn" disabled={saving}>
                      {saving ? "Saving…" : "Save Profile"}
                    </motion.button>
                  </form>
                </section>

                <section className="mp-card">
                  <div className="mp-card-head">
                    <h2 className="mp-card-title">Account Summary</h2>
                  </div>
                  <div className="mp-list">
                    <div className="mp-row-card">
                      <span>Member Code</span>
                      <code>{data.code}</code>
                    </div>
                    <div className="mp-row-card">
                      <span>Email</span>
                      <strong>{data.email}</strong>
                    </div>
                    <div className="mp-row-card">
                      <span>Gym Branch</span>
                      <strong>{data.gym_name}</strong>
                    </div>
                    <div className="mp-row-card">
                      <span>Total Logins</span>
                      <strong>{data.login_count ?? 0}</strong>
                    </div>
                    <div className="mp-row-card">
                      <span>Last Check-In</span>
                      <strong>{data.last_visit || "None yet"}</strong>
                    </div>
                  </div>
                </section>
              </div>
            )}

            {/* ==================== SETTINGS / SECURITY ==================== */}
            {tab === "settings" && (
              <>
                <SessionStatusStrip />
                <div className="mp-two-col">
                  <section className="mp-card">
                    <div className="mp-card-head">
                      <h2 className="mp-card-title">
                        <Lock size={17} color="#ef233c" />
                        Change Password
                      </h2>
                    </div>
                    <p style={{ marginTop: 0, fontSize: ".85rem", color: "#a1a1aa" }}>
                      Changing your password automatically revokes all active device sessions.
                    </p>
                    <form onSubmit={handleChangePassword}>
                      <PasswordInput label="Current password" name="cur" value={curPw} onChange={setCurPw} />
                      <PasswordInput
                        label="New password (12–128 chars)"
                        name="new"
                        value={newPw}
                        onChange={setNewPw}
                        minLength={12}
                        autoComplete="new-password"
                      />
                      <motion.button whileTap={{ scale: 0.97 }} type="submit" className="mp-btn" disabled={saving}>
                        {saving ? "Updating…" : "Update Password"}
                      </motion.button>
                    </form>
                  </section>

                  <section className="mp-card">
                    <div className="mp-card-head">
                      <h2 className="mp-card-title">
                        <Smartphone size={17} color="#ef233c" />
                        Active Sessions
                      </h2>
                      <motion.button
                        whileTap={{ scale: 0.95 }}
                        type="button"
                        className="mp-btn-danger"
                        onClick={() => void handleLogout(true)}
                      >
                        Revoke All
                      </motion.button>
                    </div>
                    <div className="mp-list">
                      {sessions.map((s) => (
                        <div className="mp-row-card" key={s.id}>
                          <div style={{ minWidth: 0 }}>
                            <div style={{ display: "flex", alignItems: "center", gap: ".45rem", flexWrap: "wrap" }}>
                              <strong>{s.device_name || "Browser"}</strong>
                              {s.current ? <span className="mp-pill mp-pill-neutral">Current</span> : null}
                              <span className={`mp-pill ${s.revoked_at ? "mp-pill-red" : "mp-pill-green"}`}>
                                {s.revoked_at ? "Revoked" : "Active"}
                              </span>
                            </div>
                            <p>
                              IP: {s.ip_address || "—"} · Last active: {s.last_activity_at.slice(0, 16)}
                            </p>
                          </div>
                          {!s.revoked_at && !s.current ? (
                            <motion.button
                              whileTap={{ scale: 0.95 }}
                              type="button"
                              className="mp-btn-ghost"
                              onClick={() => void handleRevokeSession(s.id)}
                            >
                              Revoke
                            </motion.button>
                          ) : null}
                        </div>
                      ))}
                    </div>
                  </section>
                </div>
              </>
            )}

            {/* ==================== SUPPORT ==================== */}
            {tab === "support" && (
              <section className="mp-card">
                <div className="mp-card-head">
                  <h2 className="mp-card-title">
                    <ShieldCheck size={17} color="#ef233c" />
                    Front Desk &amp; Help
                  </h2>
                </div>
                <p style={{ marginTop: 0, color: "#a1a1aa", fontSize: ".9rem" }}>
                  Need help with membership renewal, plan upgrades, QR pass issues, or billing? Reach the front desk
                  directly.
                </p>
                <div className="mp-info-grid">
                  <div className="mp-info-tile">
                    <span>Phone</span>
                    <a href={CLUB.phoneHref} className="inline-icon-row">
                      <Phone size={15} color="#ef233c" />
                      <span>{CLUB.phoneDisplay}</span>
                    </a>
                  </div>
                  <div className="mp-info-tile">
                    <span>Email</span>
                    <a href={`mailto:${CLUB.email}`} className="inline-icon-row">
                      <Mail size={15} color="#ef233c" />
                      <span>{CLUB.email}</span>
                    </a>
                  </div>
                  <div className="mp-info-tile">
                    <span>Hours</span>
                    <strong>{CLUB.hours.weekdays}</strong>
                    <small style={{ color: "#a1a1aa" }}>{CLUB.hours.sunday}</small>
                  </div>
                  <div className="mp-info-tile">
                    <span>Location</span>
                    <a href={CLUB.mapsUrl} target="_blank" rel="noreferrer" className="inline-icon-row">
                      <MapPin size={15} color="#ef233c" />
                      <span>Open in Google Maps</span>
                    </a>
                  </div>
                </div>
                <div style={{ display: "flex", flexWrap: "wrap", gap: ".6rem", marginTop: "1rem" }}>
                  {whatsappValid ? (
                    <a
                      className="mp-btn"
                      href={`https://wa.me/${CLUB.whatsappDigits}`}
                      target="_blank"
                      rel="noreferrer"
                    >
                      <MessageCircle size={15} />
                      <span>Chat on WhatsApp</span>
                    </a>
                  ) : null}
                  <a className="mp-btn-ghost" href={CLUB.mainSiteUrl} target="_blank" rel="noreferrer">
                    <span>Visit teammusclefitness.com</span>
                    <ExternalLink size={14} />
                  </a>
                </div>
              </section>
            )}
          </motion.div>
        </AnimatePresence>
      </main>

      {/* ==================== FULLSCREEN QR MODAL ==================== */}
      <AnimatePresence>
        {qrModalOpen ? (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="mp-modal-backdrop"
            onClick={() => setQrModalOpen(false)}
          >
            <motion.div
              initial={{ opacity: 0, scale: 0.9, y: 16 }}
              animate={{ opacity: 1, scale: 1, y: 0 }}
              exit={{ opacity: 0, scale: 0.92, y: 12 }}
              transition={{ type: "spring", stiffness: 360, damping: 28 }}
              className="mp-modal-card"
              onClick={(e) => e.stopPropagation()}
            >
              <div className="mp-card-head">
                <h2 className="mp-card-title">
                  <QrCode size={18} color="#ef233c" />
                  Entry QR Pass
                </h2>
                <button
                  type="button"
                  className="mp-icon-btn"
                  style={{ width: 32, height: 32 }}
                  onClick={() => setQrModalOpen(false)}
                  aria-label="Close QR modal"
                >
                  <X size={16} />
                </button>
              </div>
              <div className="mp-qr-frame" style={{ padding: "1.1rem", marginInline: "auto" }}>
                <span className="mp-qr-laser" aria-hidden="true" />
                <MemberQrCode
                  value={data.qr_payload || data.code}
                  code={data.code}
                  memberName={data.full_name}
                  size={236}
                  showDownload
                  label={`Pass v${data.qr_version} · ${data.membership.status}`}
                />
              </div>
              <p style={{ margin: ".5rem 0 0", fontSize: ".82rem", color: "#a1a1aa" }}>
                Hold steady in front of the gym entrance scanner.
              </p>
            </motion.div>
          </motion.div>
        ) : null}
      </AnimatePresence>
    </div>
  );
}

export default function UserPortalPage() {
  return (
    <Suspense fallback={<PortalSkeleton title="Loading member portal…" />}>
      <UserPortalInner />
    </Suspense>
  );
}
