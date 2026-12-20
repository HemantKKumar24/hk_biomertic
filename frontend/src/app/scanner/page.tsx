"use client";

import jsQR from "jsqr";
import { useSearchParams } from "next/navigation";
import { ChangeEvent, FormEvent, Suspense, useCallback, useEffect, useRef, useState } from "react";
import { ensureCsrfToken } from "@/lib/api";

type BarcodeDetectorLike = {
  detect: (source: CanvasImageSource) => Promise<Array<{ rawValue?: string }>>;
};

function getQrBarcodeDetector(): BarcodeDetectorLike | null {
  if (typeof window === "undefined") return null;
  const Ctor = (
    window as unknown as {
      BarcodeDetector?: new (opts: { formats: string[] }) => BarcodeDetectorLike;
    }
  ).BarcodeDetector;
  if (!Ctor) return null;
  try {
    return new Ctor({ formats: ["qr_code"] });
  } catch {
    return null;
  }
}

async function decodeQrFromCanvas(
  canvas: HTMLCanvasElement,
  ctx: CanvasRenderingContext2D,
  detector: BarcodeDetectorLike | null
): Promise<string | null> {
  if (detector) {
    try {
      const codes = await detector.detect(canvas);
      const match = codes.find((c) => typeof c.rawValue === "string" && c.rawValue.trim().length > 0);
      if (match?.rawValue) return match.rawValue.trim();
    } catch {
      // Fall back to jsQR below
    }
  }

  const fullFrame = ctx.getImageData(0, 0, canvas.width, canvas.height);
  const fullDecoded = jsQR(fullFrame.data, fullFrame.width, fullFrame.height, {
    inversionAttempts: "attemptBoth",
  });
  if (fullDecoded?.data) return fullDecoded.data.trim();

  // Center 65% crop helps when a phone photo captures a QR from arm's length
  const cropW = Math.max(1, Math.round(canvas.width * 0.65));
  const cropH = Math.max(1, Math.round(canvas.height * 0.65));
  const cropX = Math.max(0, Math.round((canvas.width - cropW) / 2));
  const cropY = Math.max(0, Math.round((canvas.height - cropH) / 2));
  if (cropW >= 80 && cropH >= 80) {
    const cropFrame = ctx.getImageData(cropX, cropY, cropW, cropH);
    const cropDecoded = jsQR(cropFrame.data, cropFrame.width, cropFrame.height, {
      inversionAttempts: "attemptBoth",
    });
    if (cropDecoded?.data) return cropDecoded.data.trim();
  }
  return null;
}

interface ScannerStatus {
  paired: boolean;
  device_identifier: string;
  device_name: string;
  device_type: string;
  gym_name: string;
  status: string;
}

interface EntryResult {
  result: string;
  message: string;
  checked_in_at?: string;
  member?: {
    full_name: string;
    member_code: string;
    plan: string;
    valid_until: string;
  };
}

function ScannerKioskInner() {
  const searchParams = useSearchParams();
  const [loading, setLoading] = useState(true);
  const [scanner, setScanner] = useState<ScannerStatus | null>(null);
  const [pairingToken, setPairingToken] = useState("");
  const [pairError, setPairError] = useState("");
  const [pairingBusy, setPairingBusy] = useState(false);

  const [memberIdInput, setMemberIdInput] = useState("");
  const [cameraActive, setCameraActive] = useState(false);
  const [liveCameraSupported, setLiveCameraSupported] = useState(true);
  const [httpsAltUrl, setHttpsAltUrl] = useState("");
  const [cameraError, setCameraError] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [scanResult, setScanResult] = useState<EntryResult | null>(null);

  const videoRef = useRef<HTMLVideoElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const photoInputRef = useRef<HTMLInputElement | null>(null);
  const uploadInputRef = useRef<HTMLInputElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const rafRef = useRef<number | null>(null);
  const decodingFrameRef = useRef(false);
  const detectorRef = useRef<BarcodeDetectorLike | null>(null);
  const inFlightRef = useRef(false);
  const autoPairStartedRef = useRef(false);
  const lastScannedRef = useRef<{ value: string; at: number }>({ value: "", at: 0 });
  const resetTimerRef = useRef<number | null>(null);

  const stopCamera = useCallback(() => {
    if (rafRef.current !== null) {
      cancelAnimationFrame(rafRef.current);
      rafRef.current = null;
    }
    if (streamRef.current) {
      for (const track of streamRef.current.getTracks()) {
        track.stop();
      }
      streamRef.current = null;
    }
    if (videoRef.current) {
      videoRef.current.srcObject = null;
    }
    setCameraActive(false);
  }, []);

  const loadStatus = useCallback(async () => {
    try {
      const res = await fetch("/api/entry/status", { credentials: "include", cache: "no-store" });
      if (res.ok) {
        const data = (await res.json()) as ScannerStatus;
        setScanner(data);
        setPairError("");
      } else {
        setScanner(null);
      }
    } catch {
      setScanner(null);
    } finally {
      setLoading(false);
    }
  }, []);

  const executePair = useCallback(async (rawToken: string) => {
    const token = rawToken.trim();
    if (!token) return;
    setPairingBusy(true);
    setPairError("");
    try {
      const csrf = await ensureCsrfToken();
      const res = await fetch("/api/entry/pair", {
        method: "POST",
        credentials: "include",
        headers: {
          "Content-Type": "application/json",
          Accept: "application/json",
          ...(csrf ? { "X-CSRF-Token": csrf } : {}),
        },
        body: JSON.stringify({ pairing_token: token }),
      });
      const data = (await res.json().catch(() => ({}))) as ScannerStatus & { message?: string };
      if (!res.ok) {
        setPairError(data.message || "Invalid or expired pairing token.");
        return;
      }
      setPairingToken("");
      setScanner(data);
      if (typeof window !== "undefined" && window.location.search.includes("token=")) {
        window.history.replaceState({}, "", "/scanner");
      }
    } catch {
      setPairError("Unable to reach backend for scanner pairing.");
    } finally {
      setPairingBusy(false);
    }
  }, []);

  useEffect(() => {
    detectorRef.current = getQrBarcodeDetector();
    const canLive =
      typeof navigator !== "undefined" && Boolean(navigator.mediaDevices?.getUserMedia);
    setLiveCameraSupported(canLive);
    if (!canLive && typeof window !== "undefined" && window.location.protocol === "http:") {
      setHttpsAltUrl(`https://${window.location.host}${window.location.pathname}${window.location.search}`);
    }
    const tokenParam = searchParams.get("token");
    if (tokenParam) {
      setPairingToken(tokenParam);
      if (!autoPairStartedRef.current) {
        autoPairStartedRef.current = true;
        void executePair(tokenParam);
      }
    }
    loadStatus();
    return () => {
      stopCamera();
      if (resetTimerRef.current !== null) window.clearTimeout(resetTimerRef.current);
    };
  }, [searchParams, loadStatus, stopCamera, executePair]);

  const scheduleResultReset = useCallback(() => {
    if (resetTimerRef.current !== null) window.clearTimeout(resetTimerRef.current);
    resetTimerRef.current = window.setTimeout(() => {
      setScanResult(null);
    }, 4500);
  }, []);

  const submitEntry = useCallback(
    async (method: "QR" | "MEMBER_ID", credential: string) => {
      if (!credential.trim() || inFlightRef.current) return;
      inFlightRef.current = true;
      setSubmitting(true);
      try {
        const csrf = await ensureCsrfToken();
        const res = await fetch("/api/entry/check-in", {
          method: "POST",
          credentials: "include",
          headers: {
            "Content-Type": "application/json",
            Accept: "application/json",
            ...(csrf ? { "X-CSRF-Token": csrf } : {}),
          },
          body: JSON.stringify({
            method,
            credential: credential.trim(),
            scanner_device_id: scanner?.device_identifier || "",
          }),
        });
        const data = (await res.json().catch(() => ({}))) as EntryResult & { detail?: { result?: string; message?: string } };
        const resultCode = data.result || data.detail?.result || (res.ok ? "ACCESS_GRANTED" : "INTERNAL_ERROR");
        const message = data.message || data.detail?.message || "Check-in failed.";

        if (["SCANNER_UNAUTHENTICATED", "SCANNER_REVOKED", "SCANNER_INACTIVE"].includes(resultCode)) {
          stopCamera();
          setScanner(null);
          setPairError(message);
        } else {
          setScanResult({
            result: resultCode,
            message,
            member: data.member,
            checked_in_at: data.checked_in_at,
          });
          if (method === "MEMBER_ID") setMemberIdInput("");
          scheduleResultReset();
        }
      } catch {
        setScanResult({
          result: "SERVICE_UNAVAILABLE",
          message: "Backend unreachable — offline check-in is disabled for security.",
        });
        scheduleResultReset();
      } finally {
        inFlightRef.current = false;
        setSubmitting(false);
      }
    },
    [scanner?.device_identifier, stopCamera, scheduleResultReset]
  );

  const scanVideoFrame = useCallback(() => {
    const video = videoRef.current;
    const canvas = canvasRef.current;
    if (!video || !canvas || !streamRef.current) return;

    if (!decodingFrameRef.current && video.readyState >= video.HAVE_CURRENT_DATA && video.videoWidth > 0) {
      const targetW = Math.min(960, video.videoWidth);
      const scale = targetW / video.videoWidth;
      canvas.width = targetW;
      canvas.height = Math.max(1, Math.round(video.videoHeight * scale));
      const ctx = canvas.getContext("2d", { willReadFrequently: true });
      if (ctx) {
        decodingFrameRef.current = true;
        ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
        void decodeQrFromCanvas(canvas, ctx, detectorRef.current)
          .then((decodedValue) => {
            if (decodedValue) {
              const now = Date.now();
              const sameRecent =
                lastScannedRef.current.value === decodedValue && now - lastScannedRef.current.at < 3500;
              if (!sameRecent && !inFlightRef.current) {
                lastScannedRef.current = { value: decodedValue, at: now };
                void submitEntry("QR", decodedValue);
              }
            }
          })
          .finally(() => {
            decodingFrameRef.current = false;
          });
      }
    }
    rafRef.current = requestAnimationFrame(scanVideoFrame);
  }, [submitEntry]);

  useEffect(() => {
    if (!cameraActive || !streamRef.current || !videoRef.current) return;
    const video = videoRef.current;
    video.setAttribute("playsinline", "true");
    video.muted = true;
    video.srcObject = streamRef.current;
    const startLoop = () => {
      void video.play().catch(() => {});
      if (rafRef.current !== null) cancelAnimationFrame(rafRef.current);
      rafRef.current = requestAnimationFrame(scanVideoFrame);
    };
    if (video.readyState >= video.HAVE_METADATA) {
      startLoop();
    } else {
      video.addEventListener("loadedmetadata", startLoop, { once: true });
    }
    return () => {
      video.removeEventListener("loadedmetadata", startLoop);
    };
  }, [cameraActive, scanVideoFrame]);

  async function startCamera() {
    setCameraError("");
    if (typeof navigator === "undefined" || !navigator.mediaDevices?.getUserMedia) {
      return;
    }
    try {
      let stream: MediaStream;
      try {
        stream = await navigator.mediaDevices.getUserMedia({
          video: { facingMode: { ideal: "environment" }, width: { ideal: 1280 }, height: { ideal: 720 } },
          audio: false,
        });
      } catch {
        stream = await navigator.mediaDevices.getUserMedia({ video: true, audio: false });
      }
      streamRef.current = stream;
      setCameraActive(true);
    } catch (err) {
      stopCamera();
      const msg = err instanceof Error ? err.message : "Camera access denied or no camera available.";
      setCameraError(`Unable to start camera (${msg}). Try allowing camera permission or use Take QR Photo / Member ID.`);
    }
  }

  function handleQrUpload(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    const url = URL.createObjectURL(file);
    const img = new Image();
    img.onload = async () => {
      URL.revokeObjectURL(url);
      const maxDim = 1800;
      const scale = Math.min(1, maxDim / Math.max(img.naturalWidth || 1, img.naturalHeight || 1));
      const canvas = document.createElement("canvas");
      canvas.width = Math.max(1, Math.round(img.naturalWidth * scale));
      canvas.height = Math.max(1, Math.round(img.naturalHeight * scale));
      const ctx = canvas.getContext("2d", { willReadFrequently: true });
      if (!ctx) return;
      ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
      const decoded = await decodeQrFromCanvas(canvas, ctx, detectorRef.current);
      if (decoded) submitEntry("QR", decoded);
      else {
        setScanResult({
          result: "QR_MALFORMED",
          message: "Could not detect a QR code in that photo. Hold the QR steady inside the frame or use Scan Now (Live Camera).",
        });
        scheduleResultReset();
      }
    };
    img.src = url;
  }

  async function handlePair(e: FormEvent) {
    e.preventDefault();
    await executePair(pairingToken);
  }

  async function handleUnpair() {
    stopCamera();
    const csrf = await ensureCsrfToken();
    await fetch("/api/entry/unpair", {
      method: "POST",
      credentials: "include",
      headers: csrf ? { "X-CSRF-Token": csrf } : {},
    }).catch(() => {});
    setScanner(null);
    setScanResult(null);
  }

  if (loading) {
    return (
      <div className="wrap section" style={{ maxWidth: 640 }}>
        <section className="card"><h2>Initializing Entry Scanner&hellip;</h2></section>
      </div>
    );
  }

  if (!scanner) {
    return (
      <div className="wrap section" style={{ maxWidth: 560 }}>
        <section className="card glass-card">
          <p className="eyebrow">DEVICE PAIRING</p>
          <h1>Entrance Scanner Pairing</h1>
          <p>
            Enter the single-use pairing token generated by your Gym Admin or Super Admin. No Admin password is required or stored on this device.
          </p>
          {pairError ? (
            <p className="notice arrive" data-tone="error" role="alert">{pairError}</p>
          ) : null}
          <form onSubmit={handlePair}>
            <label>
              One-Time Pairing Token
              <input
                required
                placeholder="Paste pairing token…"
                value={pairingToken}
                onChange={(e) => setPairingToken(e.target.value)}
              />
            </label>
            <button type="submit" disabled={pairingBusy}>
              {pairingBusy ? "Pairing Device…" : "Pair Entrance Scanner"}
            </button>
          </form>
        </section>
      </div>
    );
  }

  const isGranted = scanResult?.result === "ACCESS_GRANTED";

  return (
    <div className="wrap section" style={{ maxWidth: 720 }}>
      <section className="card glass-card">
        <div className="record-heading">
          <div>
            <p className="eyebrow" style={{ marginBottom: ".2rem" }}>
              {scanner.gym_name} &middot; {scanner.device_identifier} ({scanner.device_type})
            </p>
            <h1 style={{ margin: 0, fontSize: "clamp(1.6rem, 4vw, 2.3rem)" }}>ENTRY SCANNER</h1>
          </div>
          <button type="button" className="quiet pill-btn" onClick={handleUnpair}>
            Unpair Device
          </button>
        </div>

        {scanResult ? (
          <div
            className="card arrive"
            role="status"
            style={{
              marginTop: "1rem",
              background: isGranted ? "rgba(16, 185, 129, 0.14)" : "rgba(239, 68, 68, 0.14)",
              borderColor: isGranted ? "#10b981" : "#ef4444",
              textAlign: "center",
              padding: "1.4rem",
            }}
          >
            <span className={`badge ${isGranted ? "ok-badge" : "expired"}`} style={{ fontSize: ".9rem" }}>
              {scanResult.result}
            </span>
            <h2 style={{ marginTop: ".6rem", marginBottom: ".35rem" }}>
              {isGranted ? "ACCESS GRANTED" : "ACCESS DENIED"}
            </h2>
            {scanResult.member ? (
              <div style={{ marginTop: ".4rem" }}>
                <strong style={{ fontSize: "1.25rem", display: "block" }}>{scanResult.member.full_name}</strong>
                <p style={{ margin: ".25rem 0" }}>
                  <code>{scanResult.member.member_code}</code> &middot; {scanResult.member.plan}
                  {scanResult.member.valid_until ? ` · Valid until ${scanResult.member.valid_until}` : ""}
                </p>
              </div>
            ) : null}
            <p style={{ margin: ".35rem 0 0" }}>{scanResult.message}</p>
            {scanResult.checked_in_at ? (
              <small style={{ color: "var(--muted)", display: "block", marginTop: ".35rem" }}>
                Checked in: {new Date(scanResult.checked_in_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
              </small>
            ) : null}
          </div>
        ) : null}

        <div style={{ marginTop: "1.15rem" }}>
          <input
            ref={photoInputRef}
            type="file"
            accept="image/*"
            capture="environment"
            onChange={handleQrUpload}
            className="sr-only"
          />
          <input
            ref={uploadInputRef}
            type="file"
            accept="image/*"
            onChange={handleQrUpload}
            className="sr-only"
          />
          <div className="hero-actions">
            {!cameraActive ? (
              <button type="button" onClick={startCamera} disabled={!liveCameraSupported}>
                Scan Now (Live Camera)
              </button>
            ) : (
              <button type="button" className="quiet" onClick={stopCamera}>
                Turn Off Camera
              </button>
            )}
            <button type="button" className="quiet pill-btn" onClick={() => photoInputRef.current?.click()}>
              Take QR Photo
            </button>
            <button type="button" className="quiet pill-btn" onClick={() => uploadInputRef.current?.click()}>
              Upload QR Image
            </button>
          </div>
          {!liveCameraSupported ? (
            <div className="notice" data-tone="info" style={{ marginTop: ".65rem" }}>
              <div>
                Phone browsers disable live video over plain <code>http://</code> Wi-Fi. Start frontend with{" "}
                <code>npm run dev:https</code> inside <code>frontend/</code> and open the HTTPS link below:
              </div>
              {httpsAltUrl ? (
                <div style={{ marginTop: ".45rem" }}>
                  <a className="pill-btn" href={httpsAltUrl}>
                    Switch to HTTPS Scanner
                  </a>
                </div>
              ) : null}
            </div>
          ) : null}

          {cameraError ? (
            <p className="notice" data-tone="error" style={{ marginTop: ".75rem" }}>{cameraError}</p>
          ) : null}

          {cameraActive ? (
            <div
              style={{
                marginTop: ".85rem",
                maxWidth: "380px",
                borderRadius: ".85rem",
                overflow: "hidden",
                background: "#000",
                border: "2px solid var(--accent)",
                position: "relative",
              }}
            >
              <video
                ref={videoRef}
                autoPlay
                playsInline
                muted
                style={{ width: "100%", aspectRatio: "4 / 3", objectFit: "cover", display: "block" }}
              />
              <div
                style={{
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  padding: ".45rem .65rem",
                  background: "rgba(16, 13, 14, 0.9)",
                  fontSize: ".8rem",
                }}
              >
                <span className="badge ok-badge">Live QR Scanner Active</span>
                <button type="button" className="quiet pill-btn" onClick={stopCamera}>
                  Turn Off Camera
                </button>
              </div>
            </div>
          ) : null}
          <canvas ref={canvasRef} style={{ display: "none" }} />
        </div>

        <hr style={{ border: 0, borderTop: "1px solid var(--border)", margin: "1.25rem 0" }} />

        <form
          onSubmit={(e) => {
            e.preventDefault();
            const raw = memberIdInput.trim();
            submitEntry(raw.startsWith("{") ? "QR" : "MEMBER_ID", raw);
          }}
        >
          <label>
            Member ID or USB Hardware QR Scanner Input
            <input
              placeholder="TMF-000123 or scan with USB QR reader…"
              value={memberIdInput}
              onChange={(e) => setMemberIdInput(e.target.value)}
              required
            />
          </label>
          <button type="submit" disabled={submitting}>
            {submitting ? "Checking In…" : "CHECK IN"}
          </button>
        </form>
      </section>
    </div>
  );
}

export default function ScannerPage() {
  return (
    <Suspense
      fallback={
        <div className="wrap section" style={{ maxWidth: 640 }}>
          <section className="card"><h2>Loading Scanner&hellip;</h2></section>
        </div>
      }
    >
      <ScannerKioskInner />
    </Suspense>
  );
}
