"use client";

import jsQR from "jsqr";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { ChangeEvent, FormEvent, Suspense, useCallback, useEffect, useRef, useState } from "react";
import { AttendanceChart, ChartDay } from "@/components/AttendanceChart";
import { DonutGauge } from "@/components/DonutGauge";
import { Icon } from "@/components/Icons";
import { MemberQrCode } from "@/components/MemberQrCode";
import { TiltCard } from "@/components/TiltCard";
import { ApiError, apiFetch } from "@/lib/api";

interface PlanItem {
  slug: string;
  name: string;
  description: string;
  price: number;
  billing_period: string;
  duration_days: number;
  benefits: string[];
  popular: boolean;
  available: boolean;
  sort_order: number;
  updated_at?: string;
}

interface DeskMember {
  code: string;
  name: string;
  expires: string;
  plan: string;
  plan_slug?: string;
  start_date?: string;
  purchased_price?: number;
  payment_due: string;
  status: string;
  email: string;
  phone: string;
  days_left: number;
  qr_payload?: string;
}

interface QrScanDossier {
  access: {
    granted: boolean;
    reason: string;
    signature_valid: boolean | null;
    checked_in_today: boolean;
    auto_checked_in: boolean;
    check_in_message: string;
  };
  qr_payload: string;
  profile: {
    code: string;
    name: string;
    email: string;
    phone: string;
    status: string;
    paused: boolean;
    start_date: string;
    expires: string;
    payment_due: string;
    days_left: number;
    plan: string;
    plan_slug: string;
    purchased_price: number;
    portal_access_valid_through: string;
    has_portal_key: boolean;
    fitness_goal: string;
    weekly_target: number;
    profile_complete: boolean;
  };
  stats: {
    total_visits: number;
    week_streak: number;
    current_week_visits: number;
    last_visit: string | null;
  };
  recent_visits: Array<{ day: string; time: string }>;
  payments: Array<{
    id: number;
    amount: number;
    method: string;
    status: string;
    reference: string;
    kind: string;
    plan_name: string;
    plan_price_snapshot: number;
    refunded_amount: number;
    note: string;
    paid_at: string;
    recorded_by: string;
  }>;
  bookings: Array<{ id: number; title: string; coach: string; start_time: string; session_date: string }>;
  workouts: Array<{ id: number; day: string; title: string; exercises: string; duration_min: number; feeling: string }>;
  messages: Array<{ id: number; kind: string; title: string; body: string; read: boolean; created_at: string }>;
}

interface DeskPayment {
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
  refunded_amount: number;
}

interface DeskAnnouncement {
  id: number;
  title: string;
  body: string;
  audience: string;
  created_by: string;
  created_at: string;
  active: boolean;
}

interface DeskData {
  staff: { username: string };
  today: string;
  today_label: string;
  supported_message_channels: string[];
  stats: {
    today_checkins: number;
    active_memberships: number;
    inactive_memberships: number;
    active_rate: number;
    expiring_soon: number;
    overdue_count: number;
    pending_payments_count: number;
    pending_payments_amount: number;
  };
  pending_requests: number;
  chart: ChartDay[];
  peak_hours: Array<{ slot: string; label: string; count: number }>;
  members: DeskMember[];
  visits: Array<{ name: string; code: string; date: string; time: string }>;
  recent_payments: DeskPayment[];
  plans: PlanItem[];
  classes: Array<{
    id: number;
    title: string;
    coach: string;
    day_of_week: string;
    start_time: string;
    duration_min: number;
    capacity: number;
    level: string;
    active: boolean;
    today_bookings: number;
  }>;
  announcements: DeskAnnouncement[];
}

interface BarcodeMatch {
  rawValue: string;
}
interface BarcodeDetectorLike {
  detect(source: HTMLVideoElement): Promise<BarcodeMatch[]>;
}
interface BarcodeDetectorConstructor {
  new (options: { formats: string[] }): BarcodeDetectorLike;
  getSupportedFormats(): Promise<string[]>;
}

type DeskTab = "desk" | "payments" | "plans" | "classes" | "account";

function makeIdempotencyKey(prefix: string): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return `${prefix}-${crypto.randomUUID()}`;
  }
  return `${prefix}-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}

function buildWhatsAppHref(member: DeskMember): string | null {
  const digits = member.phone.replace(/\D/g, "");
  if (digits.length < 10) return null;
  const msg =
    member.status === "Active"
      ? `Hi ${member.name}, friendly reminder from TEAM MUSCLE FITNESS: your ${member.plan} membership (${member.code}) is valid through ${member.expires}. Let us know if you'd like to renew!`
      : `Hi ${member.name}, your TEAM MUSCLE FITNESS membership (${member.code}) is currently ${member.status.toLowerCase()}. Reach out to the front desk anytime to renew and restore access.`;
  return `https://wa.me/${digits}?text=${encodeURIComponent(msg)}`;
}

function DeskInner() {
  const router = useRouter();
  const params = useSearchParams();
  const initialNotice = params.get("message") || "";

  const [data, setData] = useState<DeskData | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [activeTab, setActiveTab] = useState<DeskTab>("desk");

  // Check-in & QR scanner state
  const [checkCode, setCheckCode] = useState("");
  const [checkError, setCheckError] = useState("");
  const [checkFeedback, setCheckFeedback] = useState<{ message: string; tone: "success" | "error" | "info" } | null>(
    null
  );
  const [autoCheckInOnScan, setAutoCheckInOnScan] = useState(false);
  const [scannedDossier, setScannedDossier] = useState<QrScanDossier | null>(null);

  // Walk-in registration state
  const [walkCode, setWalkCode] = useState("");
  const [walkName, setWalkName] = useState("");
  const [walkEmail, setWalkEmail] = useState("");
  const [walkPhone, setWalkPhone] = useState("");
  const [walkPlanSlug, setWalkPlanSlug] = useState("basic");
  const [walkStartDate, setWalkStartDate] = useState("");
  const [walkExpires, setWalkExpires] = useState("");
  const [walkAmount, setWalkAmount] = useState("1999");
  const [walkMethod, setWalkMethod] = useState("UPI");
  const [walkPayStatus, setWalkPayStatus] = useState<"confirmed" | "pending">("confirmed");
  const [walkReference, setWalkReference] = useState("");
  const [walkIssueKey, setWalkIssueKey] = useState(true);
  const [walkIdempotency, setWalkIdempotency] = useState(() => makeIdempotencyKey("walkin"));
  const [walkFeedback, setWalkFeedback] = useState<{
    message: string;
    tone: "success" | "error" | "info";
    issuedKey?: string;
    code?: string;
    validThrough?: string;
  } | null>(null);

  // Quick add/renew form state
  const [memberCode, setMemberCode] = useState("");
  const [memberName, setMemberName] = useState("");
  const [memberExpires, setMemberExpires] = useState("");
  const [memberFieldErrors, setMemberFieldErrors] = useState<{ code?: string; name?: string; expires?: string }>({});
  const [memberFeedback, setMemberFeedback] = useState<{ message: string; tone: "success" | "error" | "info" } | null>(
    null
  );

  // Payment recorder state
  const [payCode, setPayCode] = useState("");
  const [payPlanSlug, setPayPlanSlug] = useState("");
  const [payKind, setPayKind] = useState<"renewal" | "membership" | "other">("renewal");
  const [payAmount, setPayAmount] = useState("1999");
  const [payMethod, setPayMethod] = useState("UPI");
  const [payStatus, setPayStatus] = useState<"confirmed" | "pending">("confirmed");
  const [payReference, setPayReference] = useState("");
  const [payNote, setPayNote] = useState("");
  const [payNewExpires, setPayNewExpires] = useState("");
  const [payIdempotency, setPayIdempotency] = useState(() => makeIdempotencyKey("pay"));
  const [payFeedback, setPayFeedback] = useState<{ message: string; tone: "success" | "error" | "info" } | null>(null);
  const [reminderFeedback, setReminderFeedback] = useState<{ message: string; tone: "success" | "error" | "info" } | null>(
    null
  );

  // Plan editor state
  const [editPlanSlug, setEditPlanSlug] = useState("");
  const [planName, setPlanName] = useState("");
  const [planSlugInput, setPlanSlugInput] = useState("");
  const [planDescription, setPlanDescription] = useState("");
  const [planPrice, setPlanPrice] = useState("1999");
  const [planPeriod, setPlanPeriod] = useState("monthly");
  const [planDays, setPlanDays] = useState("30");
  const [planBenefits, setPlanBenefits] = useState("");
  const [planPopular, setPlanPopular] = useState(false);
  const [planAvailable, setPlanAvailable] = useState(true);
  const [planSortOrder, setPlanSortOrder] = useState("5");
  const [planFeedback, setPlanFeedback] = useState<{ message: string; tone: "success" | "error" } | null>(null);

  // New Class state
  const [clsTitle, setClsTitle] = useState("");
  const [clsCoach, setClsCoach] = useState("");
  const [clsDow, setClsDow] = useState("");
  const [clsTime, setClsTime] = useState("07:00");
  const [clsDuration, setClsDuration] = useState(60);
  const [clsCapacity, setClsCapacity] = useState(15);
  const [clsLevel, setClsLevel] = useState("All levels");
  const [clsFeedback, setClsFeedback] = useState<{ message: string; tone: "success" | "error" } | null>(null);

  // Announcements state
  const [annTitle, setAnnTitle] = useState("");
  const [annBody, setAnnBody] = useState("");
  const [annAudience, setAnnAudience] = useState<"all" | "active" | "expiring">("all");
  const [annFeedback, setAnnFeedback] = useState<{ message: string; tone: "success" | "error" } | null>(null);

  const [curStaffPass, setCurStaffPass] = useState("");
  const [newStaffPass, setNewStaffPass] = useState("");
  const [passFeedback, setPassFeedback] = useState<{ message: string; tone: "success" | "error" } | null>(null);

  // Table filters
  const [memberSearch, setMemberSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [visitSearch, setVisitSearch] = useState("");
  const [spotlightCode, setSpotlightCode] = useState<string>("");

  // Camera scanner refs & state
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const streamRef = useRef<MediaStream | undefined>(undefined);
  const generationRef = useRef(0);
  const openingRef = useRef(false);
  const expiresInputRef = useRef<HTMLInputElement | null>(null);
  const checkSubmitRef = useRef<HTMLButtonElement | null>(null);
  const [cameraOpen, setCameraOpen] = useState(false);
  const [scanStatus, setScanStatus] = useState("");

  const stopCamera = useCallback(() => {
    generationRef.current += 1;
    openingRef.current = false;
    streamRef.current?.getTracks().forEach((track) => track.stop());
    streamRef.current = undefined;
    if (videoRef.current) videoRef.current.srcObject = null;
    setCameraOpen(false);
  }, []);

  const loadDesk = useCallback(async () => {
    try {
      const desk = await apiFetch<DeskData>("/api/staff/desk", { cache: "no-store" });
      setData(desk);
      setWalkStartDate((prev) => prev || desk.today);
      if (desk.plans.length) {
        setWalkPlanSlug((prev) => {
          if (desk.plans.some((p) => p.slug === prev)) return prev;
          return desk.plans[0].slug;
        });
      }
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        router.replace("/admin");
      }
    } finally {
      setLoading(false);
    }
  }, [router]);

  useEffect(() => {
    loadDesk();
  }, [loadDesk]);

  useEffect(() => {
    const onVisibility = () => {
      if (document.hidden && (streamRef.current || openingRef.current)) {
        stopCamera();
        setScanStatus("Camera closed.");
      }
    };
    window.addEventListener("pagehide", stopCamera);
    document.addEventListener("visibilitychange", onVisibility);
    return () => {
      stopCamera();
      window.removeEventListener("pagehide", stopCamera);
      document.removeEventListener("visibilitychange", onVisibility);
    };
  }, [stopCamera]);

  async function inspectQrPayload(rawPayload: string, autoCheckIn = false) {
    const trimmed = rawPayload.trim();
    if (!trimmed) {
      setCheckError("Scan a QR pass or enter a member code.");
      return;
    }
    setSaving(true);
    setCheckError("");
    setCheckFeedback(null);
    try {
      const dossier = await apiFetch<QrScanDossier>("/api/staff/qr/scan", {
        method: "POST",
        body: JSON.stringify({ payload: trimmed, auto_check_in: autoCheckIn }),
      });
      setScannedDossier(dossier);
      setSpotlightCode(dossier.profile.code);
      setCheckCode(dossier.profile.code);
      setCheckFeedback({
        message: dossier.access.auto_checked_in
          ? `${dossier.profile.name} (${dossier.profile.code}) — ${dossier.access.check_in_message}`
          : `${dossier.profile.name} (${dossier.profile.code}): ${dossier.access.reason}`,
        tone: dossier.access.granted ? "success" : "error",
      });
      if (dossier.access.auto_checked_in) {
        await loadDesk();
      }
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        router.replace("/admin");
        return;
      }
      setScannedDossier(null);
      setCheckFeedback({
        message: err instanceof ApiError ? err.message : "Could not verify QR pass.",
        tone: "error",
      });
    } finally {
      setSaving(false);
    }
  }

  async function handleQrImageUpload(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    setScanStatus("Reading QR image…");
    try {
      const imgUrl = URL.createObjectURL(file);
      const img = new Image();
      await new Promise<void>((resolve, reject) => {
        img.onload = () => resolve();
        img.onerror = () => reject(new Error("Could not load image."));
        img.src = imgUrl;
      });
      URL.revokeObjectURL(imgUrl);

      const canvas = document.createElement("canvas");
      canvas.width = img.naturalWidth || img.width;
      canvas.height = img.naturalHeight || img.height;
      const ctx = canvas.getContext("2d");
      if (!ctx) throw new Error("Canvas unavailable.");
      ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
      const imageData = ctx.getImageData(0, 0, canvas.width, canvas.height);
      const decoded = jsQR(imageData.data, imageData.width, imageData.height, { inversionAttempts: "attemptBoth" });
      if (!decoded?.data) {
        setScanStatus("No QR code found in that image. Try a clearer crop.");
        return;
      }
      setScanStatus("QR image decoded! Loading full member record…");
      await inspectQrPayload(decoded.data, autoCheckInOnScan);
    } catch {
      setScanStatus("Could not decode image file. Upload a valid QR PNG/JPG.");
    }
  }

  async function handleToggleCamera() {
    if (streamRef.current || openingRef.current) {
      stopCamera();
      setScanStatus("Camera closed.");
      return;
    }
    if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia) {
      setScanStatus("Camera access requires HTTPS or localhost. You can upload a QR image or enter/paste a pass below.");
      return;
    }

    const attempt = ++generationRef.current;
    openingRef.current = true;
    setCameraOpen(true);
    setScanStatus("Opening camera for QR pass…");

    try {
      const BarcodeDetectorCtor = (window as unknown as { BarcodeDetector?: BarcodeDetectorConstructor })
        .BarcodeDetector;
      let nativeDetector: BarcodeDetectorLike | null = null;
      if (BarcodeDetectorCtor) {
        const formats = (await BarcodeDetectorCtor.getSupportedFormats()).filter((format) => format === "qr_code");
        if (formats.length) nativeDetector = new BarcodeDetectorCtor({ formats });
      }

      const camera = await navigator.mediaDevices.getUserMedia({
        audio: false,
        video: { facingMode: { ideal: "environment" } },
      });
      if (attempt !== generationRef.current) {
        camera.getTracks().forEach((track) => track.stop());
        return;
      }

      openingRef.current = false;
      streamRef.current = camera;
      const preview = videoRef.current;
      if (!preview) {
        stopCamera();
        return;
      }
      preview.srcObject = camera;
      await preview.play();
      if (attempt !== generationRef.current) return;

      setScanStatus("Point the camera at the member's QR pass.");
      const scanCanvas = document.createElement("canvas");
      const scanCtx = scanCanvas.getContext("2d", { willReadFrequently: true });

      while (attempt === generationRef.current) {
        let rawQr = "";
        if (nativeDetector) {
          try {
            const matches = await nativeDetector.detect(preview);
            if (attempt !== generationRef.current) return;
            rawQr = matches.find((m) => Boolean(m.rawValue?.trim()))?.rawValue.trim() || "";
          } catch {
            // Fall through to jsQR canvas frame decode
          }
        }
        if (!rawQr && scanCtx && preview.videoWidth > 0 && preview.videoHeight > 0) {
          scanCanvas.width = preview.videoWidth;
          scanCanvas.height = preview.videoHeight;
          scanCtx.drawImage(preview, 0, 0, scanCanvas.width, scanCanvas.height);
          const frame = scanCtx.getImageData(0, 0, scanCanvas.width, scanCanvas.height);
          const decoded = jsQR(frame.data, frame.width, frame.height, { inversionAttempts: "dontInvert" });
          if (decoded?.data) rawQr = decoded.data.trim();
        }
        if (rawQr) {
          stopCamera();
          setScanStatus("QR pass scanned! Retrieving full member record…");
          await inspectQrPayload(rawQr, autoCheckInOnScan);
          return;
        }
        await new Promise((resolve) => setTimeout(resolve, 160));
      }
    } catch (error) {
      if (attempt !== generationRef.current) return;
      stopCamera();
      const errName = error instanceof Error ? error.name : "";
      setScanStatus(
        errName === "NotAllowedError"
          ? "Camera permission was denied. Allow camera access, upload a QR image, or enter the code manually."
          : "The camera scanner could not start. Upload a QR image or enter the code manually."
      );
    }
  }

  async function handleCheckIn(e: FormEvent) {
    e.preventDefault();
    stopCamera();
    if (saving) return;
    setCheckError("");
    setCheckFeedback(null);
    if (!checkCode.trim()) {
      setCheckError("Complete this field to continue.");
      setCheckFeedback({ message: "Complete this field to continue.", tone: "error" });
      return;
    }

    setSaving(true);
    try {
      const res = await apiFetch<{ message: string }>("/api/staff/check-in", {
        method: "POST",
        body: JSON.stringify({ code: checkCode }),
      });
      setCheckCode("");
      setCheckFeedback({ message: res.message, tone: "success" });
      await loadDesk();
    } catch (err) {
      if (err instanceof ApiError) {
        if (err.status === 401) {
          router.replace("/admin");
          return;
        }
        if (err.field === "code") setCheckError(err.message);
        setCheckFeedback({ message: err.message, tone: "error" });
      } else {
        setCheckFeedback({
          message: "Connection lost. Refresh the workspace to check whether the change was saved.",
          tone: "error",
        });
      }
    } finally {
      setSaving(false);
    }
  }

  async function handleWalkIn(e: FormEvent) {
    e.preventDefault();
    if (saving) return;
    setSaving(true);
    setWalkFeedback(null);
    try {
      const res = await apiFetch<{
        message: string;
        code: string;
        name: string;
        plan: string;
        expires: string;
        purchased_price: number;
        key?: string;
        valid_through?: string;
      }>("/api/staff/members/walk-in", {
        method: "POST",
        body: JSON.stringify({
          code: walkCode,
          name: walkName,
          email: walkEmail,
          phone: walkPhone,
          plan_slug: walkPlanSlug,
          start_date: walkStartDate,
          expires: walkExpires,
          payment_due: walkExpires,
          issue_access_key: walkIssueKey,
          payment_amount: Number(walkAmount || 0),
          payment_method: walkMethod,
          payment_status: walkPayStatus,
          payment_reference: walkReference,
          idempotency_key: walkIdempotency,
        }),
      });
      setWalkCode("");
      setWalkName("");
      setWalkEmail("");
      setWalkPhone("");
      setWalkExpires("");
      setWalkReference("");
      setWalkIdempotency(makeIdempotencyKey("walkin"));
      setWalkFeedback({
        message: `${res.message} (${res.code} · ${res.plan} · Locked ₹${res.purchased_price.toLocaleString("en-IN")} · Valid through ${res.expires})`,
        tone: "success",
        issuedKey: res.key,
        code: res.code,
        validThrough: res.valid_through,
      });
      await loadDesk();
    } catch (err) {
      setWalkFeedback({
        message: err instanceof ApiError ? err.message : "Could not register walk-in member.",
        tone: "error",
      });
    } finally {
      setSaving(false);
    }
  }

  async function handleSaveMember(e: FormEvent) {
    e.preventDefault();
    if (saving) return;
    setMemberFieldErrors({});
    setMemberFeedback(null);

    if (!memberCode.trim()) {
      setMemberFieldErrors({ code: "Complete this field to continue." });
      setMemberFeedback({ message: "Complete this field to continue.", tone: "error" });
      return;
    }
    if (!memberName.trim()) {
      setMemberFieldErrors({ name: "Complete this field to continue." });
      setMemberFeedback({ message: "Complete this field to continue.", tone: "error" });
      return;
    }
    if (!memberExpires.trim()) {
      setMemberFieldErrors({ expires: "Complete this field to continue." });
      setMemberFeedback({ message: "Complete this field to continue.", tone: "error" });
      return;
    }

    setSaving(true);
    try {
      const res = await apiFetch<{ message: string }>("/api/staff/members", {
        method: "POST",
        body: JSON.stringify({ code: memberCode, name: memberName, expires: memberExpires }),
      });
      setMemberCode("");
      setMemberName("");
      setMemberExpires("");
      setMemberFeedback({ message: res.message, tone: "success" });
      await loadDesk();
    } catch (err) {
      if (err instanceof ApiError) {
        if (err.status === 401) {
          router.replace("/admin");
          return;
        }
        if (err.field === "code" || err.field === "name" || err.field === "expires") {
          setMemberFieldErrors({ [err.field]: err.message });
        }
        setMemberFeedback({ message: err.message, tone: "error" });
      } else {
        setMemberFeedback({
          message: "Connection lost. Refresh the workspace to check whether the change was saved.",
          tone: "error",
        });
      }
    } finally {
      setSaving(false);
    }
  }

  async function handleRecordPayment(e: FormEvent) {
    e.preventDefault();
    setSaving(true);
    setPayFeedback(null);
    try {
      const res = await apiFetch<{ message: string }>("/api/staff/payments", {
        method: "POST",
        body: JSON.stringify({
          code: payCode,
          amount: Number(payAmount),
          method: payMethod,
          status: payStatus,
          reference: payReference,
          idempotency_key: payIdempotency,
          kind: payKind,
          plan_slug: payPlanSlug,
          note: payNote,
          new_expires: payNewExpires,
          new_payment_due: payNewExpires,
        }),
      });
      setPayCode("");
      setPayNote("");
      setPayReference("");
      setPayNewExpires("");
      setPayIdempotency(makeIdempotencyKey("pay"));
      setPayFeedback({ message: res.message, tone: "success" });
      await loadDesk();
    } catch (err) {
      setPayFeedback({
        message: err instanceof ApiError ? err.message : "Could not record payment.",
        tone: "error",
      });
    } finally {
      setSaving(false);
    }
  }

  async function handleConfirmPayment(paymentId: number) {
    setSaving(true);
    setPayFeedback(null);
    try {
      const res = await apiFetch<{ message: string }>(`/api/staff/payments/${paymentId}/confirm`, {
        method: "POST",
      });
      setPayFeedback({ message: res.message, tone: "success" });
      await loadDesk();
    } catch (err) {
      setPayFeedback({
        message: err instanceof ApiError ? err.message : "Could not confirm payment.",
        tone: "error",
      });
    } finally {
      setSaving(false);
    }
  }

  async function handleSendInAppReminder(targetCode?: string) {
    setSaving(true);
    setReminderFeedback(null);
    try {
      const res = await apiFetch<{ sent_count: number; skipped_count: number; channel: string; message: string }>(
        "/api/staff/reminders/send",
        {
          method: "POST",
          body: JSON.stringify({ code: targetCode || "" }),
        }
      );
      setReminderFeedback({ message: `${res.message} (Channel: ${res.channel})`, tone: "success" });
      await loadDesk();
    } catch (err) {
      setReminderFeedback({
        message: err instanceof ApiError ? err.message : "Could not dispatch reminder.",
        tone: "error",
      });
    } finally {
      setSaving(false);
    }
  }

  function startEditPlan(p: PlanItem) {
    setEditPlanSlug(p.slug);
    setPlanSlugInput(p.slug);
    setPlanName(p.name);
    setPlanDescription(p.description);
    setPlanPrice(String(p.price));
    setPlanPeriod(p.billing_period);
    setPlanDays(String(p.duration_days));
    setPlanBenefits(p.benefits.join("\n"));
    setPlanPopular(p.popular);
    setPlanAvailable(p.available);
    setPlanSortOrder(String(p.sort_order));
    setPlanFeedback(null);
  }

  function resetPlanForm() {
    setEditPlanSlug("");
    setPlanSlugInput("");
    setPlanName("");
    setPlanDescription("");
    setPlanPrice("1999");
    setPlanPeriod("monthly");
    setPlanDays("30");
    setPlanBenefits("");
    setPlanPopular(false);
    setPlanAvailable(true);
    setPlanSortOrder("5");
  }

  async function handleSavePlan(e: FormEvent) {
    e.preventDefault();
    setSaving(true);
    setPlanFeedback(null);
    const benefitsList = planBenefits
      .split(/\r?\n|,/)
      .map((s) => s.trim())
      .filter(Boolean);
    const payload = {
      slug: planSlugInput.trim().toLowerCase(),
      name: planName.trim(),
      description: planDescription.trim(),
      price: Number(planPrice),
      billing_period: planPeriod,
      duration_days: Number(planDays),
      benefits: benefitsList,
      popular: planPopular,
      available: planAvailable,
      sort_order: Number(planSortOrder),
    };
    try {
      const res = await apiFetch<{ message: string }>(
        editPlanSlug ? `/api/staff/plans/${encodeURIComponent(editPlanSlug)}` : "/api/staff/plans",
        {
          method: editPlanSlug ? "PUT" : "POST",
          body: JSON.stringify(payload),
        }
      );
      setPlanFeedback({ message: res.message, tone: "success" });
      resetPlanForm();
      await loadDesk();
    } catch (err) {
      setPlanFeedback({
        message: err instanceof ApiError ? err.message : "Could not save plan.",
        tone: "error",
      });
    } finally {
      setSaving(false);
    }
  }

  async function handleCreateClass(e: FormEvent) {
    e.preventDefault();
    setSaving(true);
    setClsFeedback(null);
    try {
      const res = await apiFetch<{ message: string }>("/api/staff/classes", {
        method: "POST",
        body: JSON.stringify({
          title: clsTitle,
          coach: clsCoach,
          day_of_week: clsDow,
          start_time: clsTime,
          duration_min: clsDuration,
          capacity: clsCapacity,
          level: clsLevel,
        }),
      });
      setClsTitle("");
      setClsCoach("");
      setClsDow("");
      setClsFeedback({ message: res.message, tone: "success" });
      await loadDesk();
    } catch (err) {
      setClsFeedback({ message: err instanceof ApiError ? err.message : "Could not add class.", tone: "error" });
    } finally {
      setSaving(false);
    }
  }

  async function handleToggleClass(classId: number, nextActive: boolean) {
    await apiFetch(`/api/staff/classes/${classId}`, {
      method: "PATCH",
      body: JSON.stringify({ active: nextActive }),
    });
    await loadDesk();
  }

  async function handleCreateAnnouncement(e: FormEvent) {
    e.preventDefault();
    setSaving(true);
    setAnnFeedback(null);
    try {
      const res = await apiFetch<{ message: string }>("/api/staff/announcements", {
        method: "POST",
        body: JSON.stringify({ title: annTitle, body: annBody, audience: annAudience }),
      });
      setAnnTitle("");
      setAnnBody("");
      setAnnFeedback({ message: res.message, tone: "success" });
      await loadDesk();
    } catch (err) {
      setAnnFeedback({
        message: err instanceof ApiError ? err.message : "Could not publish announcement.",
        tone: "error",
      });
    } finally {
      setSaving(false);
    }
  }

  async function handleToggleAnnouncement(annId: number, nextActive: boolean) {
    await apiFetch(`/api/staff/announcements/${annId}`, {
      method: "PATCH",
      body: JSON.stringify({ active: nextActive }),
    });
    await loadDesk();
  }

  async function handleLogout() {
    await apiFetch("/api/staff/logout", { method: "POST" }).catch(() => {});
    router.push("/admin");
  }

  async function handleChangeStaffPassword(e: FormEvent) {
    e.preventDefault();
    setSaving(true);
    setPassFeedback(null);
    try {
      const res = await apiFetch<{ message: string }>("/api/staff/change-password", {
        method: "POST",
        body: JSON.stringify({ current_password: curStaffPass, new_password: newStaffPass }),
      });
      setCurStaffPass("");
      setNewStaffPass("");
      setPassFeedback({ message: res.message, tone: "success" });
    } catch (err) {
      setPassFeedback({ message: err instanceof ApiError ? err.message : "Could not update password.", tone: "error" });
    } finally {
      setSaving(false);
    }
  }

  if (loading || !data) {
    return (
      <div className="wrap section desk">
        <p>Loading staff workspace&hellip;</p>
      </div>
    );
  }

  const memberQuery = memberSearch.trim().toLowerCase();
  const filteredMembers = data.members.filter((m) => {
    const matchesText =
      !memberQuery ||
      m.name.toLowerCase().includes(memberQuery) ||
      m.code.toLowerCase().includes(memberQuery) ||
      m.plan.toLowerCase().includes(memberQuery) ||
      m.email.toLowerCase().includes(memberQuery) ||
      m.expires.toLowerCase().includes(memberQuery);
    const matchesStatus = !statusFilter || m.status === statusFilter;
    return matchesText && matchesStatus;
  });

  const visitQuery = visitSearch.trim().toLowerCase();
  const filteredVisits = data.visits.filter(
    (v) =>
      !visitQuery ||
      v.name.toLowerCase().includes(visitQuery) ||
      v.code.toLowerCase().includes(visitQuery) ||
      v.date.toLowerCase().includes(visitQuery)
  );

  const attentionMembers = data.members.filter(
    (m) => m.status !== "Active" || (m.days_left >= 0 && m.days_left <= 7)
  );
  const peakMax = Math.max(1, ...data.peak_hours.map((p) => p.count));
  const spotlightMember =
    data.members.find((m) => m.code === spotlightCode) || data.members[0] || null;
  const spotlightWa = spotlightMember ? buildWhatsAppHref(spotlightMember) : null;

  return (
    <div className="wrap section desk">
      <div className="desk-heading">
        <div>
          <p className="eyebrow">STAFF WORKSPACE</p>
          <h1>Front desk</h1>
        </div>
        <div className="staff-actions">
          <span>{data.staff.username} &middot; Staff</span>
          <time dateTime={data.today}>{data.today_label}</time>
          <button type="button" className="quiet" onClick={handleLogout}>
            Sign out
          </button>
        </div>
      </div>

      <nav className="dash-jumps" aria-label="Dashboard shortcuts">
        <Link href="/staff/requests">Lead CRM &amp; Requests ({data.pending_requests} open)</Link>
        <a href="#walkin-panel">Walk-in enrollment</a>
        <a href="#members-panel">Members ({data.members.length})</a>
        <a href="#visits-panel">Visit history</a>
      </nav>

      <div className="stats-4" id="stats">
        <div>
          <Icon name="check" />
          <span>Check-ins today</span>
          <strong>{data.stats.today_checkins}</strong>
        </div>
        <div>
          <Icon name="users" />
          <span>Active memberships</span>
          <strong>{data.stats.active_memberships}</strong>
        </div>
        <div>
          <Icon name="clock" />
          <span>Expiring &le;7d / Inactive</span>
          <strong>
            {data.stats.expiring_soon} / {data.stats.inactive_memberships}
          </strong>
        </div>
        <div>
          <Icon name="bolt" />
          <span>Pending front-desk payments ({data.stats.pending_payments_count})</span>
          <strong>&#8377;{data.stats.pending_payments_amount.toLocaleString("en-IN")}</strong>
        </div>
      </div>

      {initialNotice ? (
        <p className="notice" data-tone="success" role="status">
          {initialNotice}
        </p>
      ) : null}

      <div className="tab-strip" role="tablist" aria-label="Workspace sections">
        <button type="button" role="tab" aria-selected={activeTab === "desk"} onClick={() => setActiveTab("desk")}>
          Check-In &amp; Members
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === "payments"}
          onClick={() => setActiveTab("payments")}
        >
          Payments &amp; Reminders ({attentionMembers.length})
        </button>
        <button type="button" role="tab" aria-selected={activeTab === "plans"} onClick={() => setActiveTab("plans")}>
          Plans ({data.plans.length})
        </button>
        <button type="button" role="tab" aria-selected={activeTab === "classes"} onClick={() => setActiveTab("classes")}>
          Classes &amp; Notices ({data.classes.length})
        </button>
        <button type="button" role="tab" aria-selected={activeTab === "account"} onClick={() => setActiveTab("account")}>
          My Password
        </button>
      </div>

      {activeTab === "desk" && (
        <>
          <div className="command-grid">
            <AttendanceChart heading="Weekly gym attendance" series={data.chart} />

            <TiltCard className="card command-donut-card activity">
              <DonutGauge
                percent={data.stats.active_rate}
                label="Active Membership Rate"
                sublabel={`${data.stats.active_memberships}/${data.members.length} active`}
              />
            </TiltCard>

            <section className="card activity">
              <div className="record-heading">
                <h2>Peak gym hours</h2>
                <p>Check-in distribution</p>
              </div>
              <ul className="chart chart-5" aria-label="Peak attendance hours">
                {data.peak_hours.map((bucket) => {
                  const height = Math.max(2, Math.round((bucket.count / peakMax) * 64));
                  return (
                    <li key={bucket.slot}>
                      <span>{bucket.count}</span>
                      <svg viewBox="0 0 24 66" aria-hidden="true">
                        <rect x="2" y={66 - height} width="20" height={height} rx="3" />
                      </svg>
                      <time>{bucket.label}</time>
                    </li>
                  );
                })}
              </ul>
            </section>
          </div>

          {spotlightMember ? (
            <div className="grid" style={{ marginTop: "1rem" }}>
              <TiltCard className="card activity spotlight-member-card">
                <div className="record-heading">
                  <div style={{ display: "flex", alignItems: "center", gap: ".75rem" }}>
                    <span className="avatar-badge lg">
                      {spotlightMember.name
                        .split(" ")
                        .slice(0, 2)
                        .map((s) => s[0]?.toUpperCase() || "")
                        .join("")}
                    </span>
                    <div>
                      <h2 style={{ fontSize: "1.25rem" }}>{spotlightMember.name}</h2>
                      <small style={{ color: "var(--muted)" }}>
                        {spotlightMember.code} &middot; {spotlightMember.plan}
                        {typeof spotlightMember.purchased_price === "number" && spotlightMember.purchased_price > 0
                          ? ` · Locked ₹${spotlightMember.purchased_price.toLocaleString("en-IN")}`
                          : ""}
                      </small>
                    </div>
                  </div>
                  <span className={`badge ${spotlightMember.status === "Active" ? "ok-badge" : "expired"}`}>
                    {spotlightMember.status}
                  </span>
                </div>
                <div className="member-card" style={{ marginTop: ".85rem", maxWidth: "16rem", padding: ".65rem" }}>
                  <MemberQrCode
                    value={spotlightMember.qr_payload || spotlightMember.code}
                    code={spotlightMember.code}
                    memberName={spotlightMember.name}
                    size={140}
                    showDownload
                    label="Signed QR Access Pass"
                  />
                </div>
                <p style={{ margin: ".6rem 0 .75rem", fontSize: ".88rem" }}>
                  {spotlightMember.start_date ? `Started ${spotlightMember.start_date} · ` : ""}
                  Valid through <strong>{spotlightMember.expires}</strong> ({spotlightMember.days_left}d) &middot; Due{" "}
                  {spotlightMember.payment_due}
                </p>
                <div className="hero-actions">
                  <button
                    type="button"
                    className="quiet pill-btn"
                    onClick={() => inspectQrPayload(spotlightMember.qr_payload || spotlightMember.code, false)}
                  >
                    Retrieve full info
                  </button>
                  <button
                    type="button"
                    className="quiet pill-btn"
                    onClick={() => setCheckCode(spotlightMember.code)}
                  >
                    Fill check-in
                  </button>
                  <button
                    type="button"
                    className="quiet pill-btn"
                    onClick={() => {
                      setPayCode(spotlightMember.code);
                      setPayKind("renewal");
                      setPayPlanSlug(spotlightMember.plan_slug || "");
                      if (spotlightMember.purchased_price && spotlightMember.purchased_price > 0) {
                        setPayAmount(String(spotlightMember.purchased_price));
                      }
                      setActiveTab("payments");
                    }}
                  >
                    Record fee
                  </button>
                  <Link
                    className="quiet pill-btn"
                    href={`/staff/membership?code=${encodeURIComponent(spotlightMember.code)}`}
                  >
                    Edit profile
                  </Link>
                  {spotlightWa ? (
                    <a className="quiet pill-btn" href={spotlightWa} target="_blank" rel="noreferrer">
                      WhatsApp draft
                    </a>
                  ) : null}
                </div>
              </TiltCard>
            </div>
          ) : null}

          <div className="grid desk-grid">
            <section className="card check-card">
              <h2 className="icon-heading">
                <Icon name="check" /> QR Scan, Check-In &amp; Full Lookup
              </h2>
              <p>Scan a member QR pass via camera, upload a QR PNG/JPG, or paste/enter a member code or signed QR payload.</p>
              <form onSubmit={handleCheckIn} noValidate aria-busy={saving ? "true" : undefined}>
                <label>
                  Member code or QR payload
                  <input
                    name="code"
                    required
                    maxLength={600}
                    autoComplete="off"
                    placeholder="e.g. HK-101 or paste scanned QR JSON"
                    value={checkCode}
                    readOnly={saving}
                    aria-describedby="check-error"
                    aria-invalid={checkError ? "true" : undefined}
                    onChange={(e) => {
                      setCheckCode(e.target.value);
                      setCheckError("");
                      setCheckFeedback(null);
                    }}
                  />
                </label>
                <span className="field-error" id="check-error" data-error="code">
                  {checkError}
                </span>
                <label
                  style={{
                    display: "flex",
                    alignItems: "center",
                    gap: ".45rem",
                    flexDirection: "row",
                    marginBottom: ".55rem",
                    fontSize: ".86rem",
                  }}
                >
                  <input
                    type="checkbox"
                    checked={autoCheckInOnScan}
                    onChange={(e) => setAutoCheckInOnScan(e.target.checked)}
                    style={{ width: "auto" }}
                  />
                  Auto check-in immediately when scanning an active QR pass
                </label>
                <div className="check-actions">
                  <button type="submit" ref={checkSubmitRef} disabled={saving}>
                    {saving ? "Saving…" : "Check in"}
                  </button>
                  <button
                    type="button"
                    className="quiet"
                    disabled={saving}
                    onClick={() => inspectQrPayload(checkCode, false)}
                  >
                    Retrieve full details
                  </button>
                  <button type="button" className="quiet" onClick={handleToggleCamera}>
                    {cameraOpen ? "Close camera" : "Scan QR camera"}
                  </button>
                  <label className="quiet pill-btn" style={{ cursor: "pointer", margin: 0 }}>
                    Upload QR image
                    <input
                      type="file"
                      accept="image/*"
                      onChange={handleQrImageUpload}
                      style={{ display: "none" }}
                    />
                  </label>
                </div>
                <video ref={videoRef} className="scan-preview" playsInline muted hidden={!cameraOpen} />
                <p className="scan-status" role="status">
                  {scanStatus}
                </p>
                <p
                  className={`feedback${checkFeedback ? " arrive" : ""}`}
                  data-tone={checkFeedback?.tone}
                  tabIndex={-1}
                  role="status"
                  aria-live="polite"
                >
                  {checkFeedback?.message || ""}
                </p>
              </form>
            </section>

            <section className="card" id="membership-editor">
              <h2 className="icon-heading">
                <Icon name="calendar" /> Quick add or extend expiry
              </h2>
              <form onSubmit={handleSaveMember} noValidate aria-busy={saving ? "true" : undefined}>
                <label>
                  Member code
                  <input
                    name="code"
                    required
                    maxLength={20}
                    autoCapitalize="characters"
                    autoComplete="off"
                    placeholder="e.g. HK-101"
                    value={memberCode}
                    readOnly={saving}
                    aria-describedby="member-code-error"
                    aria-invalid={memberFieldErrors.code ? "true" : undefined}
                    onChange={(e) => {
                      setMemberCode(e.target.value);
                      setMemberFieldErrors((p) => ({ ...p, code: undefined }));
                      setMemberFeedback(null);
                    }}
                  />
                </label>
                <span className="field-error" id="member-code-error" data-error="code">
                  {memberFieldErrors.code || ""}
                </span>

                <label>
                  Member name
                  <input
                    name="name"
                    required
                    maxLength={80}
                    autoComplete="off"
                    value={memberName}
                    readOnly={saving}
                    aria-describedby="member-name-error"
                    aria-invalid={memberFieldErrors.name ? "true" : undefined}
                    onChange={(e) => {
                      setMemberName(e.target.value);
                      setMemberFieldErrors((p) => ({ ...p, name: undefined }));
                      setMemberFeedback(null);
                    }}
                  />
                </label>
                <span className="field-error" id="member-name-error" data-error="name">
                  {memberFieldErrors.name || ""}
                </span>

                <label>
                  Valid through
                  <input
                    ref={expiresInputRef}
                    type="date"
                    name="expires"
                    required
                    value={memberExpires}
                    readOnly={saving}
                    aria-describedby="member-date-error"
                    aria-invalid={memberFieldErrors.expires ? "true" : undefined}
                    onChange={(e) => {
                      setMemberExpires(e.target.value);
                      setMemberFieldErrors((p) => ({ ...p, expires: undefined }));
                      setMemberFeedback(null);
                    }}
                  />
                </label>
                <span className="field-error" id="member-date-error" data-error="expires">
                  {memberFieldErrors.expires || ""}
                </span>

                <button type="submit" disabled={saving}>
                  {saving ? "Saving…" : "Save membership"}
                </button>
                <p
                  className={`feedback${memberFeedback ? " arrive" : ""}`}
                  data-tone={memberFeedback?.tone}
                  tabIndex={-1}
                  role="status"
                  aria-live="polite"
                >
                  {memberFeedback?.message || ""}
                </p>
              </form>
            </section>
          </div>

          {scannedDossier ? (
            <section
              className="card"
              id="scanned-dossier"
              style={{
                marginTop: "1.2rem",
                borderColor: scannedDossier.access.granted ? "var(--ok)" : "var(--error)",
              }}
            >
              <div className="record-heading">
                <div>
                  <p className="eyebrow">
                    QR ACCESS &amp; FULL MEMBER DOSSIER &middot;{" "}
                    {scannedDossier.access.signature_valid === true
                      ? "HMAC SIGNATURE VERIFIED"
                      : scannedDossier.access.signature_valid === null
                        ? "DIRECT CODE LOOKUP"
                        : "SIGNATURE INVALID"}
                  </p>
                  <h2>
                    {scannedDossier.profile.name} (<code>{scannedDossier.profile.code}</code>)
                  </h2>
                </div>
                <div style={{ display: "flex", gap: ".5rem", alignItems: "center", flexWrap: "wrap" }}>
                  <span className={`badge ${scannedDossier.access.granted ? "ok-badge" : "expired"}`}>
                    {scannedDossier.access.granted ? "ACCESS GRANTED" : "ACCESS DENIED"}
                  </span>
                  {scannedDossier.access.granted && !scannedDossier.access.checked_in_today ? (
                    <button
                      type="button"
                      className="pill-btn"
                      disabled={saving}
                      onClick={() => inspectQrPayload(scannedDossier.qr_payload || scannedDossier.profile.code, true)}
                    >
                      Check in now
                    </button>
                  ) : null}
                  {scannedDossier.access.checked_in_today ? (
                    <span className="badge ok-badge">Checked in today</span>
                  ) : null}
                  <button type="button" className="quiet pill-btn" onClick={() => setScannedDossier(null)}>
                    Close
                  </button>
                </div>
              </div>

              <p
                className="notice arrive"
                data-tone={scannedDossier.access.granted ? "success" : "error"}
                role="status"
                style={{ marginTop: ".65rem" }}
              >
                {scannedDossier.access.reason}
                {scannedDossier.access.check_in_message ? ` · ${scannedDossier.access.check_in_message}` : ""}
              </p>

              <div className="grid" style={{ marginTop: "1rem" }}>
                <div>
                  <div className="member-card" style={{ marginBottom: ".75rem" }}>
                    <MemberQrCode
                      value={scannedDossier.qr_payload || scannedDossier.profile.code}
                      code={scannedDossier.profile.code}
                      memberName={scannedDossier.profile.name}
                      size={160}
                      showDownload
                      label="Signed Access QR Pass"
                    />
                  </div>
                  <div className="hero-actions">
                    <Link
                      className="quiet pill-btn"
                      href={`/staff/membership?code=${encodeURIComponent(scannedDossier.profile.code)}`}
                    >
                      Edit profile &amp; plan
                    </Link>
                    <Link
                      className="quiet pill-btn"
                      href={`/member-access?code=${encodeURIComponent(scannedDossier.profile.code)}`}
                    >
                      Portal access key
                    </Link>
                    <button
                      type="button"
                      className="quiet pill-btn"
                      onClick={() => {
                        setPayCode(scannedDossier.profile.code);
                        setPayKind("renewal");
                        setPayPlanSlug(scannedDossier.profile.plan_slug || "");
                        if (scannedDossier.profile.purchased_price > 0) {
                          setPayAmount(String(scannedDossier.profile.purchased_price));
                        }
                        setActiveTab("payments");
                      }}
                    >
                      Record payment / renew
                    </button>
                  </div>
                </div>

                <div>
                  <h3>Profile, Membership &amp; Attendance</h3>
                  <ul className="checklist">
                    <li>
                      <strong>Status:</strong> {scannedDossier.profile.status} ({scannedDossier.profile.days_left}d left)
                    </li>
                    <li>
                      <strong>Plan:</strong> {scannedDossier.profile.plan}
                      {scannedDossier.profile.purchased_price > 0
                        ? ` (Locked ₹${scannedDossier.profile.purchased_price.toLocaleString("en-IN")})`
                        : ""}
                    </li>
                    <li>
                      <strong>Dates:</strong> Start {scannedDossier.profile.start_date || "—"} &middot; Expires{" "}
                      {scannedDossier.profile.expires} &middot; Due {scannedDossier.profile.payment_due}
                    </li>
                    <li>
                      <strong>Contact:</strong> {scannedDossier.profile.email || "No email"} &middot;{" "}
                      {scannedDossier.profile.phone || "No phone"}
                    </li>
                    <li>
                      <strong>Portal Key:</strong>{" "}
                      {scannedDossier.profile.has_portal_key
                        ? `Active (valid through ${scannedDossier.profile.portal_access_valid_through || "—"})`
                        : "Not issued yet"}
                    </li>
                    <li>
                      <strong>Fitness Goal &amp; Streak:</strong>{" "}
                      {scannedDossier.profile.fitness_goal || "Not set"} &middot;{" "}
                      {scannedDossier.stats.current_week_visits}/{scannedDossier.profile.weekly_target} this week (
                      {scannedDossier.stats.week_streak}-week streak) &middot; {scannedDossier.stats.total_visits} total visits
                    </li>
                  </ul>
                </div>
              </div>

              <div className="grid" style={{ marginTop: "1rem" }}>
                <div>
                  <h3>Payments ({scannedDossier.payments.length})</h3>
                  {scannedDossier.payments.length ? (
                    <div className="scroll">
                      <table>
                        <thead>
                          <tr>
                            <th>Date</th>
                            <th>Amount</th>
                            <th>Method</th>
                            <th>Status</th>
                            <th>Ref / Note</th>
                          </tr>
                        </thead>
                        <tbody>
                          {scannedDossier.payments.map((p) => (
                            <tr key={p.id}>
                              <td>{p.paid_at}</td>
                              <td>
                                &#8377;{p.amount.toLocaleString("en-IN")}
                                {p.refunded_amount > 0 ? ` (-₹${p.refunded_amount})` : ""}
                              </td>
                              <td>{p.method}</td>
                              <td>{p.status}</td>
                              <td>{p.reference || p.note || "—"}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  ) : (
                    <p style={{ color: "var(--muted)" }}>No payment records yet.</p>
                  )}
                </div>

                <div>
                  <h3>Recent Visits, Bookings &amp; Workouts</h3>
                  <ul className="checklist">
                    <li>
                      <strong>Recent Visits:</strong>{" "}
                      {scannedDossier.recent_visits.length
                        ? scannedDossier.recent_visits
                            .slice(0, 6)
                            .map((v) => `${v.day} (${v.time})`)
                            .join(", ")
                        : "No check-ins recorded"}
                    </li>
                    <li>
                      <strong>Upcoming Classes:</strong>{" "}
                      {scannedDossier.bookings.length
                        ? scannedDossier.bookings.map((b) => `${b.title} (${b.session_date} ${b.start_time})`).join(", ")
                        : "None booked"}
                    </li>
                    <li>
                      <strong>Recent Workouts:</strong>{" "}
                      {scannedDossier.workouts.length
                        ? scannedDossier.workouts
                            .slice(0, 4)
                            .map((w) => `${w.day}: ${w.title} (${w.duration_min}m)`)
                            .join(", ")
                        : "None logged"}
                    </li>
                    <li>
                      <strong>Recent Messages:</strong>{" "}
                      {scannedDossier.messages.length
                        ? scannedDossier.messages
                            .slice(0, 3)
                            .map((m) => `${m.title} (${m.read ? "read" : "unread"})`)
                            .join(", ")
                        : "No direct messages"}
                    </li>
                  </ul>
                </div>
              </div>
            </section>
          ) : null}

          <section className="card" id="walkin-panel" style={{ marginTop: "1.2rem" }}>
            <div className="record-heading">
              <div>
                <h2 className="icon-heading">
                  <Icon name="users" /> Walk-in member enrollment
                </h2>
                <p>Register a new walk-in member, assign a plan, optionally collect front-desk payment, and issue a portal key.</p>
              </div>
            </div>
            {walkFeedback ? (
              <div className="notice arrive" data-tone={walkFeedback.tone} role="status">
                <p style={{ margin: 0 }}>{walkFeedback.message}</p>
                {walkFeedback.issuedKey ? (
                  <p style={{ margin: ".45rem 0 0" }}>
                    One-time portal key for <strong>{walkFeedback.code}</strong>:{" "}
                    <code>{walkFeedback.issuedKey}</code> (valid through {walkFeedback.validThrough})
                  </p>
                ) : null}
              </div>
            ) : null}
            <form onSubmit={handleWalkIn}>
              <div className="grid" style={{ marginTop: 0 }}>
                <label>
                  Member code
                  <input
                    required
                    maxLength={20}
                    autoCapitalize="characters"
                    placeholder="e.g. TMF-204"
                    value={walkCode}
                    onChange={(e) => setWalkCode(e.target.value)}
                  />
                </label>
                <label>
                  Full name
                  <input
                    required
                    maxLength={80}
                    placeholder="Member full name"
                    value={walkName}
                    onChange={(e) => setWalkName(e.target.value)}
                  />
                </label>
                <label>
                  Email
                  <input
                    type="email"
                    maxLength={120}
                    placeholder="member@example.com"
                    value={walkEmail}
                    onChange={(e) => setWalkEmail(e.target.value)}
                  />
                </label>
                <label>
                  Phone
                  <input
                    maxLength={32}
                    placeholder="+91 98..."
                    value={walkPhone}
                    onChange={(e) => setWalkPhone(e.target.value)}
                  />
                </label>
              </div>
              <div className="grid" style={{ marginTop: ".4rem" }}>
                <label>
                  Assign plan
                  <select
                    value={walkPlanSlug}
                    onChange={(e) => {
                      const slug = e.target.value;
                      setWalkPlanSlug(slug);
                      const found = data.plans.find((p) => p.slug === slug);
                      if (found) setWalkAmount(String(found.price));
                    }}
                  >
                    {data.plans.map((p) => (
                      <option key={p.slug} value={p.slug}>
                        {p.name} — &#8377;{p.price.toLocaleString("en-IN")} ({p.billing_period}
                        {!p.available ? ", unpublished" : ""})
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  Start date
                  <input type="date" value={walkStartDate} onChange={(e) => setWalkStartDate(e.target.value)} />
                </label>
                <label>
                  Valid through override (optional)
                  <input type="date" value={walkExpires} onChange={(e) => setWalkExpires(e.target.value)} />
                </label>
              </div>
              <div className="grid" style={{ marginTop: ".4rem" }}>
                <label>
                  Initial payment (&#8377;, 0 if unpaid)
                  <input
                    type="number"
                    min={0}
                    step="1"
                    value={walkAmount}
                    onChange={(e) => setWalkAmount(e.target.value)}
                  />
                </label>
                <label>
                  Method
                  <select value={walkMethod} onChange={(e) => setWalkMethod(e.target.value)}>
                    <option value="UPI">UPI</option>
                    <option value="Cash">Cash</option>
                    <option value="Card">Card</option>
                    <option value="Bank transfer">Bank transfer</option>
                  </select>
                </label>
                <label>
                  Payment status
                  <select
                    value={walkPayStatus}
                    onChange={(e) => setWalkPayStatus(e.target.value as "confirmed" | "pending")}
                  >
                    <option value="confirmed">Confirmed collection</option>
                    <option value="pending">Pending confirmation</option>
                  </select>
                </label>
                <label>
                  Receipt / UTR reference
                  <input
                    maxLength={80}
                    placeholder="Optional unique reference"
                    value={walkReference}
                    onChange={(e) => setWalkReference(e.target.value)}
                  />
                </label>
              </div>
              <label style={{ display: "flex", alignItems: "center", gap: ".5rem", flexDirection: "row", marginTop: ".5rem" }}>
                <input
                  type="checkbox"
                  checked={walkIssueKey}
                  onChange={(e) => setWalkIssueKey(e.target.checked)}
                  style={{ width: "auto" }}
                />
                Generate one-time member portal access key immediately
              </label>
              <button type="submit" disabled={saving}>
                {saving ? "Registering…" : "Register walk-in member"}
              </button>
            </form>
          </section>

          <section className="card records" id="members-panel">
            <div className="record-heading">
              <h2>Members</h2>
              <div className="filters">
                <label>
                  Search members
                  <input
                    type="search"
                    placeholder="Name, code, plan, or email"
                    value={memberSearch}
                    onChange={(e) => setMemberSearch(e.target.value)}
                  />
                </label>
                <label>
                  Status
                  <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
                    <option value="">All memberships</option>
                    <option value="Active">Active</option>
                    <option value="Expired">Expired</option>
                    <option value="Payment overdue">Payment overdue</option>
                    <option value="Deactivated">Deactivated</option>
                  </select>
                </label>
              </div>
            </div>
            <div className="scroll">
              <table>
                <thead>
                  <tr>
                    <th>Member</th>
                    <th>Code</th>
                    <th>Plan</th>
                    <th>Valid through</th>
                    <th>Status</th>
                    <th>
                      <span className="sr-only">Action</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {filteredMembers.map((member) => {
                    const waHref = buildWhatsAppHref(member);
                    return (
                      <tr key={member.code} data-record data-status={member.status}>
                        <td>
                          <strong>{member.name}</strong>
                          {member.email ? <div style={{ fontSize: ".78rem", color: "var(--muted)" }}>{member.email}</div> : null}
                        </td>
                        <td>
                          <code>{member.code}</code>
                        </td>
                        <td>
                          {member.plan}
                          {typeof member.purchased_price === "number" && member.purchased_price > 0 ? (
                            <div style={{ fontSize: ".78rem", color: "var(--muted)" }}>
                              Locked &#8377;{member.purchased_price.toLocaleString("en-IN")}
                            </div>
                          ) : null}
                        </td>
                        <td>{member.expires}</td>
                        <td>
                          <span className={`badge ${member.status === "Active" ? "active" : "expired"}`}>
                            {member.status}
                          </span>
                        </td>
                        <td>
                          <button
                            type="button"
                            className="quiet"
                            onClick={() => inspectQrPayload(member.qr_payload || member.code, false)}
                          >
                            Full info
                          </button>{" "}
                          <button
                            type="button"
                            className="quiet"
                            onClick={() => setSpotlightCode(member.code)}
                          >
                            QR Card
                          </button>{" "}
                          <button
                            type="button"
                            className="quiet"
                            onClick={() => {
                              if (saving) return;
                              setMemberCode(member.code);
                              setMemberName(member.name);
                              setMemberExpires(member.expires);
                              setMemberFieldErrors({});
                              setMemberFeedback({
                                message: "Select the new expiry date, then save the membership.",
                                tone: "info",
                              });
                              expiresInputRef.current?.focus();
                            }}
                          >
                            Renew
                          </button>{" "}
                          <Link
                            className="quiet account-link"
                            href={`/staff/membership?code=${encodeURIComponent(member.code)}`}
                          >
                            Manage
                          </Link>{" "}
                          <Link
                            className="quiet account-link"
                            href={`/member-access?code=${encodeURIComponent(member.code)}`}
                          >
                            Portal access
                          </Link>
                          {waHref ? (
                            <>
                              {" "}
                              <a className="quiet account-link" href={waHref} target="_blank" rel="noreferrer">
                                WhatsApp
                              </a>
                            </>
                          ) : null}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            {!filteredMembers.length ? (
              <p className="empty">
                {data.members.length ? "No records match your filters." : "Add your first member above."}
              </p>
            ) : null}
          </section>

          <section className="card records" id="visits-panel">
            <div className="record-heading">
              <div>
                <h2>Visit history</h2>
                <p>Latest 100 visits</p>
              </div>
              <div className="filters">
                <label>
                  Search visits
                  <input
                    type="search"
                    placeholder="Name, code or date"
                    value={visitSearch}
                    onChange={(e) => setVisitSearch(e.target.value)}
                  />
                </label>
              </div>
            </div>
            <div className="scroll">
              <table>
                <thead>
                  <tr>
                    <th>Member</th>
                    <th>Code</th>
                    <th>Date</th>
                    <th>Time</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredVisits.map((visit, idx) => (
                    <tr key={`${visit.code}-${visit.date}-${visit.time}-${idx}`} data-record>
                      <td>{visit.name}</td>
                      <td>{visit.code}</td>
                      <td>{visit.date}</td>
                      <td>{visit.time}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {!filteredVisits.length ? (
              <p className="empty">
                {data.visits.length ? "No records match your filters." : "No visits recorded yet."}
              </p>
            ) : null}
          </section>
        </>
      )}

      {activeTab === "payments" && (
        <>
          <div className="grid">
            <section className="card">
              <h2>Record front-desk payment &amp; renew</h2>
              <p>
                Log confirmed or pending payments with optional UTR/receipt references. Duplicate references, repeated
                submits, and overlapping renewals are blocked server-side.
              </p>
              {payFeedback ? (
                <p className="notice arrive" data-tone={payFeedback.tone} role="status">
                  {payFeedback.message}
                </p>
              ) : null}
              <form onSubmit={handleRecordPayment}>
                <div className="grid" style={{ marginTop: 0 }}>
                  <label>
                    Member code
                    <input
                      value={payCode}
                      onChange={(e) => setPayCode(e.target.value)}
                      placeholder="e.g. HK-101"
                      required
                    />
                  </label>
                  <label>
                    Payment kind
                    <select
                      value={payKind}
                      onChange={(e) => setPayKind(e.target.value as "renewal" | "membership" | "other")}
                    >
                      <option value="renewal">Renewal</option>
                      <option value="membership">Membership / Plan</option>
                      <option value="other">Other / Add-on</option>
                    </select>
                  </label>
                </div>
                <label>
                  Plan for this payment (optional — auto-fills price &amp; locks snapshot)
                  <select
                    value={payPlanSlug}
                    onChange={(e) => {
                      const slug = e.target.value;
                      setPayPlanSlug(slug);
                      const found = data.plans.find((p) => p.slug === slug);
                      if (found) setPayAmount(String(found.price));
                    }}
                  >
                    <option value="">Keep member&apos;s existing plan</option>
                    {data.plans.map((p) => (
                      <option key={p.slug} value={p.slug}>
                        {p.name} — &#8377;{p.price.toLocaleString("en-IN")} ({p.duration_days}d)
                      </option>
                    ))}
                  </select>
                </label>
                <div className="grid" style={{ marginTop: 0 }}>
                  <label>
                    Amount (&#8377;)
                    <input
                      type="number"
                      min={1}
                      step="1"
                      value={payAmount}
                      onChange={(e) => setPayAmount(e.target.value)}
                      required
                    />
                  </label>
                  <label>
                    Method
                    <select value={payMethod} onChange={(e) => setPayMethod(e.target.value)}>
                      <option value="UPI">UPI</option>
                      <option value="Cash">Cash</option>
                      <option value="Card">Card</option>
                      <option value="Bank transfer">Bank transfer</option>
                    </select>
                  </label>
                </div>
                <div className="grid" style={{ marginTop: 0 }}>
                  <label>
                    Status
                    <select
                      value={payStatus}
                      onChange={(e) => setPayStatus(e.target.value as "confirmed" | "pending")}
                    >
                      <option value="confirmed">Confirmed (extends membership if due)</option>
                      <option value="pending">Pending confirmation</option>
                    </select>
                  </label>
                  <label>
                    Receipt / UTR reference
                    <input
                      value={payReference}
                      onChange={(e) => setPayReference(e.target.value)}
                      maxLength={80}
                      placeholder="Optional unique ref"
                    />
                  </label>
                </div>
                <label>
                  New valid-through / due date (optional; leave blank to extend by plan duration)
                  <input type="date" value={payNewExpires} onChange={(e) => setPayNewExpires(e.target.value)} />
                </label>
                <label>
                  Note
                  <input
                    value={payNote}
                    onChange={(e) => setPayNote(e.target.value)}
                    maxLength={160}
                    placeholder="e.g. Monthly strength renewal"
                  />
                </label>
                <button type="submit" disabled={saving}>
                  {saving ? "Recording…" : "Record payment"}
                </button>
              </form>
            </section>

            <section className="card">
              <div className="record-heading">
                <div>
                  <h2>Renewals &amp; expiry reminders</h2>
                  <p>
                    Delivery channels enabled:{" "}
                    <strong>{(data.supported_message_channels || ["in_app"]).join(", ")}</strong> (no external SMS/Email
                    gateway configured).
                  </p>
                </div>
                {attentionMembers.length ? (
                  <button
                    type="button"
                    className="quiet pill-btn"
                    disabled={saving}
                    onClick={() => handleSendInAppReminder()}
                  >
                    Send in-app reminders to all due
                  </button>
                ) : null}
              </div>
              {reminderFeedback ? (
                <p className="notice arrive" data-tone={reminderFeedback.tone} role="status">
                  {reminderFeedback.message}
                </p>
              ) : null}
              {attentionMembers.length ? (
                <div className="zone-list">
                  {attentionMembers.map((m) => {
                    const waHref = buildWhatsAppHref(m);
                    return (
                      <article className="card" style={{ padding: ".85rem", background: "#120e10" }} key={m.code}>
                        <div className="record-heading">
                          <strong>
                            {m.name} (<code>{m.code}</code>)
                          </strong>
                          <span className={`badge ${m.status === "Active" ? "warn-badge" : "expired"}`}>
                            {m.status === "Active" ? `${m.days_left}d left` : m.status}
                          </span>
                        </div>
                        <p style={{ margin: ".35rem 0 .55rem", fontSize: ".85rem" }}>
                          Plan: {m.plan} &middot; Expires {m.expires}
                        </p>
                        <div className="hero-actions">
                          <button
                            type="button"
                            className="quiet pill-btn"
                            onClick={() => {
                              setPayCode(m.code);
                              setPayKind("renewal");
                              setPayPlanSlug(m.plan_slug || "");
                              if (m.purchased_price && m.purchased_price > 0) {
                                setPayAmount(String(m.purchased_price));
                              }
                              setPayNote(`${m.plan} renewal`);
                            }}
                          >
                            Record fee
                          </button>
                          <button
                            type="button"
                            className="quiet pill-btn"
                            disabled={saving}
                            onClick={() => handleSendInAppReminder(m.code)}
                          >
                            Send in-app reminder
                          </button>
                          {waHref ? (
                            <a className="quiet pill-btn" href={waHref} target="_blank" rel="noreferrer">
                              WhatsApp draft
                            </a>
                          ) : null}
                        </div>
                      </article>
                    );
                  })}
                </div>
              ) : (
                <p>All active members are up to date!</p>
              )}
            </section>
          </div>

          <section className="card records">
            <h2>Recent front-desk payments</h2>
            <p style={{ color: "var(--muted)", fontSize: ".88rem" }}>
              Owner revenue totals and refund processing live in the owner console. Front-desk staff can confirm pending
              payments below.
            </p>
            {data.recent_payments.length ? (
              <div className="scroll">
                <table>
                  <thead>
                    <tr>
                      <th>Member</th>
                      <th>Code</th>
                      <th>Plan / Kind</th>
                      <th>Amount</th>
                      <th>Method &amp; Ref</th>
                      <th>Status</th>
                      <th>Recorded</th>
                      <th>Action</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.recent_payments.map((p) => (
                      <tr key={p.id}>
                        <td>{p.name}</td>
                        <td>
                          <code>{p.code}</code>
                        </td>
                        <td>
                          {p.plan_name || "—"} <small>({p.kind})</small>
                        </td>
                        <td>
                          &#8377;{p.amount.toLocaleString("en-IN")}
                          {p.refunded_amount > 0 ? (
                            <div style={{ fontSize: ".75rem", color: "#ff7e86" }}>
                              Refunded &#8377;{p.refunded_amount.toLocaleString("en-IN")}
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
                        </td>
                        <td>
                          {p.paid_at} ({p.recorded_by})
                          {p.note ? <div style={{ fontSize: ".75rem", color: "var(--muted)" }}>{p.note}</div> : null}
                        </td>
                        <td>
                          {p.status === "pending" ? (
                            <button
                              type="button"
                              className="quiet pill-btn"
                              disabled={saving}
                              onClick={() => handleConfirmPayment(p.id)}
                            >
                              Confirm
                            </button>
                          ) : (
                            "—"
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <p>No payments logged yet.</p>
            )}
          </section>
        </>
      )}

      {activeTab === "plans" && (
        <div className="grid">
          <section className="card">
            <div className="record-heading">
              <h2>{editPlanSlug ? `Edit plan: ${editPlanSlug}` : "Create membership plan"}</h2>
              {editPlanSlug ? (
                <button type="button" className="quiet pill-btn" onClick={resetPlanForm}>
                  Cancel edit
                </button>
              ) : null}
            </div>
            <p>
              This catalog is the source of truth for <code>/plans</code> and <code>GET /api/plans</code>. Changing a
              plan&apos;s price preserves each existing member&apos;s locked <code>purchased_price</code>.
            </p>
            {planFeedback ? (
              <p className="notice arrive" data-tone={planFeedback.tone} role="status">
                {planFeedback.message}
              </p>
            ) : null}
            <form onSubmit={handleSavePlan}>
              <div className="grid" style={{ marginTop: 0 }}>
                <label>
                  Slug (unique ID)
                  <input
                    required
                    maxLength={40}
                    disabled={Boolean(editPlanSlug)}
                    placeholder="e.g. gold-quarterly"
                    value={planSlugInput}
                    onChange={(e) => setPlanSlugInput(e.target.value)}
                  />
                </label>
                <label>
                  Display name
                  <input
                    required
                    maxLength={60}
                    placeholder="e.g. Gold"
                    value={planName}
                    onChange={(e) => setPlanName(e.target.value)}
                  />
                </label>
              </div>
              <label>
                Description
                <input
                  maxLength={240}
                  value={planDescription}
                  onChange={(e) => setPlanDescription(e.target.value)}
                  placeholder="Short plan summary"
                />
              </label>
              <div className="grid" style={{ marginTop: 0 }}>
                <label>
                  Price (&#8377;)
                  <input
                    type="number"
                    min={0}
                    step="1"
                    required
                    value={planPrice}
                    onChange={(e) => setPlanPrice(e.target.value)}
                  />
                </label>
                <label>
                  Billing period
                  <select value={planPeriod} onChange={(e) => setPlanPeriod(e.target.value)}>
                    <option value="monthly">Monthly</option>
                    <option value="quarterly">Quarterly</option>
                    <option value="half-yearly">Half-yearly</option>
                    <option value="annual">Annual</option>
                  </select>
                </label>
                <label>
                  Duration (days)
                  <input
                    type="number"
                    min={1}
                    max={730}
                    required
                    value={planDays}
                    onChange={(e) => setPlanDays(e.target.value)}
                  />
                </label>
                <label>
                  Sort order
                  <input
                    type="number"
                    min={1}
                    max={100}
                    value={planSortOrder}
                    onChange={(e) => setPlanSortOrder(e.target.value)}
                  />
                </label>
              </div>
              <label>
                Benefits (one per line or comma-separated)
                <textarea
                  rows={4}
                  value={planBenefits}
                  onChange={(e) => setPlanBenefits(e.target.value)}
                  placeholder="Strength floor access&#10;Locker room access"
                />
              </label>
              <div style={{ display: "flex", gap: "1.2rem", flexWrap: "wrap", margin: ".5rem 0" }}>
                <label style={{ display: "flex", alignItems: "center", gap: ".4rem", flexDirection: "row" }}>
                  <input
                    type="checkbox"
                    checked={planAvailable}
                    onChange={(e) => setPlanAvailable(e.target.checked)}
                    style={{ width: "auto" }}
                  />
                  Published (available on public website &amp; API)
                </label>
                <label style={{ display: "flex", alignItems: "center", gap: ".4rem", flexDirection: "row" }}>
                  <input
                    type="checkbox"
                    checked={planPopular}
                    onChange={(e) => setPlanPopular(e.target.checked)}
                    style={{ width: "auto" }}
                  />
                  Highlight as Popular
                </label>
              </div>
              <button type="submit" disabled={saving}>
                {saving ? "Saving…" : editPlanSlug ? "Update plan" : "Create plan"}
              </button>
            </form>
          </section>

          <section className="card">
            <h2>Stored plans catalog</h2>
            <div className="zone-list">
              {data.plans.map((p) => (
                <article className="card" style={{ padding: ".9rem", background: "#120e10" }} key={p.slug}>
                  <div className="record-heading">
                    <div>
                      <strong>{p.name}</strong> (<code>{p.slug}</code>)
                    </div>
                    <span className={`badge ${p.available ? "ok-badge" : "expired"}`}>
                      {p.available ? "Published" : "Hidden"}
                    </span>
                  </div>
                  <p style={{ margin: ".35rem 0 .45rem", fontSize: ".9rem" }}>
                    &#8377;{p.price.toLocaleString("en-IN")} &middot; {p.billing_period} ({p.duration_days}d)
                    {p.popular ? " · Popular" : ""}
                  </p>
                  <p style={{ margin: "0 0 .5rem", fontSize: ".82rem", color: "var(--muted)" }}>{p.description}</p>
                  <ul className="checklist" style={{ marginBottom: ".65rem" }}>
                    {p.benefits.map((b) => (
                      <li key={b}>{b}</li>
                    ))}
                  </ul>
                  <button type="button" className="quiet pill-btn" onClick={() => startEditPlan(p)}>
                    Edit plan
                  </button>
                </article>
              ))}
            </div>
          </section>
        </div>
      )}

      {activeTab === "classes" && (
        <div className="grid">
          <section className="card">
            <h2>Add a club class</h2>
            {clsFeedback ? (
              <p className="notice arrive" data-tone={clsFeedback.tone} role="status">
                {clsFeedback.message}
              </p>
            ) : null}
            <form onSubmit={handleCreateClass}>
              <label>
                Class title
                <input
                  value={clsTitle}
                  onChange={(e) => setClsTitle(e.target.value)}
                  placeholder="e.g. Olympic Lifting Clinic"
                  required
                />
              </label>
              <label>
                Coach
                <input
                  value={clsCoach}
                  onChange={(e) => setClsCoach(e.target.value)}
                  placeholder="Coach Rahemathkhan"
                  required
                />
              </label>
              <div className="grid" style={{ marginTop: 0 }}>
                <label>
                  Days
                  <input
                    value={clsDow}
                    onChange={(e) => setClsDow(e.target.value)}
                    placeholder="Mon / Wed / Fri"
                    required
                  />
                </label>
                <label>
                  Start time
                  <input value={clsTime} onChange={(e) => setClsTime(e.target.value)} placeholder="07:00" required />
                </label>
              </div>
              <div className="grid" style={{ marginTop: 0 }}>
                <label>
                  Duration (min)
                  <input
                    type="number"
                    min={15}
                    max={240}
                    value={clsDuration}
                    onChange={(e) => setClsDuration(Number(e.target.value))}
                  />
                </label>
                <label>
                  Capacity
                  <input
                    type="number"
                    min={1}
                    max={100}
                    value={clsCapacity}
                    onChange={(e) => setClsCapacity(Number(e.target.value))}
                  />
                </label>
              </div>
              <label>
                Level
                <input value={clsLevel} onChange={(e) => setClsLevel(e.target.value)} />
              </label>
              <button type="submit" disabled={saving}>
                {saving ? "Adding…" : "Add class"}
              </button>
            </form>
          </section>

          <section className="card">
            <h2>Club timetable</h2>
            <div className="zone-list">
              {data.classes.map((cls) => (
                <article className="card" style={{ padding: ".9rem", background: "#120e10" }} key={cls.id}>
                  <div className="record-heading">
                    <strong>{cls.title}</strong>
                    <span className={`badge ${cls.active ? "ok-badge" : "expired"}`}>
                      {cls.active ? "Active" : "Paused"}
                    </span>
                  </div>
                  <p style={{ margin: ".35rem 0 .55rem", fontSize: ".85rem" }}>
                    {cls.day_of_week} &middot; {cls.start_time} ({cls.duration_min}m) &middot; {cls.coach} &middot;{" "}
                    {cls.today_bookings}/{cls.capacity} booked today
                  </p>
                  <button
                    type="button"
                    className="quiet pill-btn"
                    onClick={() => handleToggleClass(cls.id, !cls.active)}
                  >
                    {cls.active ? "Pause class" : "Activate class"}
                  </button>
                </article>
              ))}
            </div>
          </section>

          <section className="card">
            <h2>Publish club announcement</h2>
            <p>
              Delivered in-app to member portals under the <strong>Messages</strong> tab. Active channels:{" "}
              <code>{(data.supported_message_channels || ["in_app"]).join(", ")}</code>.
            </p>
            {annFeedback ? (
              <p className="notice arrive" data-tone={annFeedback.tone} role="status">
                {annFeedback.message}
              </p>
            ) : null}
            <form onSubmit={handleCreateAnnouncement}>
              <label>
                Title
                <input
                  required
                  maxLength={100}
                  value={annTitle}
                  onChange={(e) => setAnnTitle(e.target.value)}
                  placeholder="e.g. Sunday Deep Clean Timing"
                />
              </label>
              <label>
                Audience
                <select
                  value={annAudience}
                  onChange={(e) => setAnnAudience(e.target.value as "all" | "active" | "expiring")}
                >
                  <option value="all">All members</option>
                  <option value="active">Active members</option>
                  <option value="expiring">Expiring within 7 days</option>
                </select>
              </label>
              <label>
                Message
                <textarea
                  rows={3}
                  required
                  maxLength={600}
                  value={annBody}
                  onChange={(e) => setAnnBody(e.target.value)}
                  placeholder="Write announcement details…"
                />
              </label>
              <button type="submit" disabled={saving}>
                {saving ? "Publishing…" : "Publish announcement"}
              </button>
            </form>
          </section>

          <section className="card">
            <h2>Announcements log</h2>
            {data.announcements.length ? (
              <div className="zone-list">
                {data.announcements.map((a) => (
                  <article className="card" style={{ padding: ".85rem", background: "#120e10" }} key={a.id}>
                    <div className="record-heading">
                      <strong>{a.title}</strong>
                      <span className={`badge ${a.active ? "ok-badge" : "expired"}`}>
                        {a.active ? `Live · ${a.audience}` : "Archived"}
                      </span>
                    </div>
                    <p style={{ margin: ".35rem 0 .45rem", fontSize: ".85rem" }}>{a.body}</p>
                    <small style={{ color: "var(--muted)" }}>
                      By {a.created_by} at {a.created_at}
                    </small>
                    <div style={{ marginTop: ".5rem" }}>
                      <button
                        type="button"
                        className="quiet pill-btn"
                        onClick={() => handleToggleAnnouncement(a.id, !a.active)}
                      >
                        {a.active ? "Archive" : "Restore"}
                      </button>
                    </div>
                  </article>
                ))}
              </div>
            ) : (
              <p>No announcements published yet.</p>
            )}
          </section>
        </div>
      )}

      {activeTab === "account" && (
        <section className="card portal">
          <h2>Update my staff password</h2>
          <p>
            Signed in as <strong>{data.staff.username}</strong>.
          </p>
          {passFeedback ? (
            <p className="notice arrive" data-tone={passFeedback.tone} role="status">
              {passFeedback.message}
            </p>
          ) : null}
          <form onSubmit={handleChangeStaffPassword}>
            <label>
              Current password
              <input
                type="password"
                required
                value={curStaffPass}
                onChange={(e) => setCurStaffPass(e.target.value)}
                autoComplete="current-password"
              />
            </label>
            <label>
              New password (12&ndash;128 characters)
              <input
                type="password"
                minLength={12}
                maxLength={128}
                required
                value={newStaffPass}
                onChange={(e) => setNewStaffPass(e.target.value)}
                autoComplete="new-password"
              />
            </label>
            <button type="submit" disabled={saving}>
              {saving ? "Saving…" : "Update password"}
            </button>
          </form>
        </section>
      )}
    </div>
  );
}

export default function DeskPage() {
  return (
    <Suspense
      fallback={
        <div className="wrap section desk">
          <p>Loading&hellip;</p>
        </div>
      }
    >
      <DeskInner />
    </Suspense>
  );
}
