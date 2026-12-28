"use client";

import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";

interface BeforeInstallPromptEvent extends Event {
  prompt: () => Promise<void>;
  userChoice: Promise<{ outcome: "accepted" | "dismissed" }>;
}

export function PwaRegistrar() {
  const pathname = usePathname();
  const [deferredPrompt, setDeferredPrompt] = useState<BeforeInstallPromptEvent | null>(null);
  const [dismissed, setDismissed] = useState(false);
  const [installed, setInstalled] = useState(false);

  useEffect(() => {
    if (typeof window === "undefined") return;

    const standalone =
      window.matchMedia?.("(display-mode: standalone)").matches ||
      (window.navigator as unknown as { standalone?: boolean }).standalone === true;
    if (standalone) {
      setInstalled(true);
    }

    if ("serviceWorker" in navigator) {
      const canRegister =
        window.location.protocol === "https:" ||
        window.location.hostname === "localhost" ||
        window.location.hostname === "127.0.0.1";
      if (canRegister) {
        navigator.serviceWorker.register("/sw.js", { scope: "/" }).catch(() => {
          // Service worker registration is optional
        });
      }
    }

    const onBeforeInstall = (e: Event) => {
      e.preventDefault();
      setDeferredPrompt(e as BeforeInstallPromptEvent);
    };
    const onAppInstalled = () => {
      setInstalled(true);
      setDeferredPrompt(null);
    };

    window.addEventListener("beforeinstallprompt", onBeforeInstall);
    window.addEventListener("appinstalled", onAppInstalled);
    return () => {
      window.removeEventListener("beforeinstallprompt", onBeforeInstall);
      window.removeEventListener("appinstalled", onAppInstalled);
    };
  }, []);

  if (installed || dismissed || !deferredPrompt || pathname?.startsWith("/scanner")) {
    return null;
  }

  async function handleInstall() {
    if (!deferredPrompt) return;
    try {
      await deferredPrompt.prompt();
      const choice = await deferredPrompt.userChoice;
      if (choice.outcome === "accepted") {
        setInstalled(true);
      }
    } finally {
      setDeferredPrompt(null);
    }
  }

  return (
    <aside
      aria-label="Install app"
      style={{
        position: "fixed",
        right: "1rem",
        bottom: "1rem",
        zIndex: 60,
        display: "flex",
        alignItems: "center",
        gap: ".75rem",
        padding: ".7rem .95rem",
        borderRadius: ".85rem",
        background: "rgba(18, 18, 22, 0.96)",
        border: "1px solid rgba(239, 35, 60, 0.45)",
        boxShadow: "0 14px 36px rgba(0, 0, 0, 0.55)",
        backdropFilter: "blur(12px)",
        maxWidth: "calc(100vw - 2rem)",
      }}
    >
      <img src="/icons/icon-192.png" alt="" width={36} height={36} style={{ borderRadius: ".5rem", flex: "none" }} />
      <div style={{ fontSize: ".82rem", lineHeight: 1.25 }}>
        <strong style={{ display: "block", color: "#f9fafb" }}>Install TMF Portal</strong>
        <span style={{ color: "#a1a1aa" }}>Quick access to your QR pass</span>
      </div>
      <button
        type="button"
        onClick={() => void handleInstall()}
        style={{
          padding: ".42rem .75rem",
          borderRadius: ".5rem",
          border: 0,
          background: "#ef233c",
          color: "#fff",
          fontWeight: 600,
          fontSize: ".8rem",
          cursor: "pointer",
          whiteSpace: "nowrap",
        }}
      >
        Install
      </button>
      <button
        type="button"
        onClick={() => setDismissed(true)}
        aria-label="Dismiss install prompt"
        style={{
          padding: ".25rem .45rem",
          borderRadius: ".45rem",
          border: "1px solid rgba(255,255,255,0.14)",
          background: "transparent",
          color: "#a1a1aa",
          fontSize: ".8rem",
          cursor: "pointer",
        }}
      >
        &times;
      </button>
    </aside>
  );
}
