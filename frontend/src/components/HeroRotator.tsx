"use client";

import { useEffect, useState } from "react";

const PHRASES = ["Get stronger.", "Stay consistent.", "Track every rep.", "Own your week."];

export function HeroRotator() {
  const [index, setIndex] = useState(0);
  const [phase, setPhase] = useState<"idle" | "out" | "prepare">("idle");

  useEffect(() => {
    const timer = window.setInterval(() => {
      setPhase("out");
      window.setTimeout(() => {
        setIndex((prev) => (prev + 1) % PHRASES.length);
        setPhase("prepare");
        requestAnimationFrame(() => {
          requestAnimationFrame(() => setPhase("idle"));
        });
      }, 360);
    }, 3000);

    return () => window.clearInterval(timer);
  }, []);

  const cls =
    phase === "out"
      ? "rotator-word is-out"
      : phase === "prepare"
        ? "rotator-word is-prepare"
        : "rotator-word";

  return (
    <span className="rotator-wrap">
      <em className={cls}>{PHRASES[index]}</em>
    </span>
  );
}
