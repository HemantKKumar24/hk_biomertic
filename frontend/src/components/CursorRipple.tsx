"use client";

import { useEffect } from "react";

export function CursorRipple() {
  useEffect(() => {
    const fineMotion = window.matchMedia("(pointer: fine) and (prefers-reduced-motion: no-preference)");
    if (!fineMotion.matches) return;

    const handlePointerDown = (event: PointerEvent) => {
      if (!fineMotion.matches || event.pointerType !== "mouse") return;
      const target = event.target as HTMLElement | null;
      if (!target?.closest("button, a, summary")) return;

      const ripple = document.createElement("span");
      ripple.className = "cursor-ripple";
      ripple.setAttribute("aria-hidden", "true");
      ripple.style.left = `${event.clientX}px`;
      ripple.style.top = `${event.clientY}px`;
      document.body.append(ripple);
      window.setTimeout(() => ripple.remove(), 350);
    };

    document.addEventListener("pointerdown", handlePointerDown);
    return () => document.removeEventListener("pointerdown", handlePointerDown);
  }, []);

  return null;
}
