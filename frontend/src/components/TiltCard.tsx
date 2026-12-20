"use client";

import { MouseEvent, ReactNode, useState } from "react";

export function TiltCard({ children, className = "" }: { children: ReactNode; className?: string }) {
  const [transform, setTransform] = useState("");

  function handleMove(e: MouseEvent<HTMLDivElement>) {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const rect = e.currentTarget.getBoundingClientRect();
    const x = e.clientX - rect.left;
    const y = e.clientY - rect.top;
    const cx = rect.width / 2;
    const cy = rect.height / 2;
    const rotX = ((y - cy) / cy) * 3.5;
    const rotY = ((x - cx) / cx) * -3.5;
    setTransform(`perspective(700px) rotateX(${rotX.toFixed(2)}deg) rotateY(${rotY.toFixed(2)}deg) translateY(-3px)`);
  }

  return (
    <div
      className={`tilt-card ${className}`.trim()}
      style={{ transform }}
      onMouseMove={handleMove}
      onMouseLeave={() => setTransform("")}
    >
      {children}
    </div>
  );
}
