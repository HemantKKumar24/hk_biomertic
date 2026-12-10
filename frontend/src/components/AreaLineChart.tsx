"use client";

import { useState } from "react";

export interface LinePoint {
  label: string;
  value: number;
  hint?: string;
}

export function AreaLineChart({
  heading,
  subtitle,
  points,
  prefix = "",
}: {
  heading: string;
  subtitle?: string;
  points: LinePoint[];
  prefix?: string;
}) {
  const [hovered, setHovered] = useState<number | null>(null);
  const w = 420;
  const h = 148;
  const padX = 20;
  const padY = 18;
  const maxVal = Math.max(1, ...points.map((p) => p.value));

  const coords = points.map((p, idx) => {
    const x = points.length <= 1 ? w / 2 : padX + (idx / (points.length - 1)) * (w - padX * 2);
    const y = h - padY - (p.value / maxVal) * (h - padY * 2);
    return { x, y, ...p };
  });

  const linePath = coords.map((c, idx) => `${idx === 0 ? "M" : "L"} ${c.x.toFixed(1)} ${c.y.toFixed(1)}`).join(" ");
  const areaPath =
    coords.length > 0
      ? `${linePath} L ${coords[coords.length - 1].x.toFixed(1)} ${h - padY} L ${coords[0].x.toFixed(1)} ${h - padY} Z`
      : "";

  const activePoint = hovered !== null ? coords[hovered] : coords[coords.length - 1];

  return (
    <section className="card activity">
      <div className="record-heading">
        <div>
          <h2>{heading}</h2>
          {subtitle ? <p>{subtitle}</p> : null}
        </div>
        {activePoint ? (
          <div style={{ textAlign: "right" }}>
            <strong style={{ color: "var(--accent)", fontSize: "1.15rem" }}>
              {prefix}
              {activePoint.value.toLocaleString("en-IN")}
            </strong>
            <span style={{ display: "block", fontSize: ".78rem", color: "var(--muted)" }}>
              {activePoint.hint || activePoint.label}
            </span>
          </div>
        ) : null}
      </div>

      <svg viewBox={`0 0 ${w} ${h}`} className="area-svg" role="img" aria-label={heading}>
        <defs>
          <linearGradient id="crimsonArea" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#ff5364" stopOpacity="0.48" />
            <stop offset="100%" stopColor="#ff5364" stopOpacity="0.02" />
          </linearGradient>
        </defs>
        <line x1={padX} y1={h - padY} x2={w - padX} y2={h - padY} stroke="#4a3035" strokeWidth="1" />
        <line x1={padX} y1={padY} x2={w - padX} y2={padY} stroke="#2a1b1e" strokeDasharray="3 4" strokeWidth="1" />
        {areaPath ? <path d={areaPath} fill="url(#crimsonArea)" /> : null}
        {linePath ? <path d={linePath} fill="none" stroke="#ff5364" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" /> : null}
        {coords.map((c, idx) => {
          const isHot = hovered === idx || (hovered === null && idx === coords.length - 1);
          return (
            <g
              key={c.label + idx}
              onMouseEnter={() => setHovered(idx)}
              onMouseLeave={() => setHovered(null)}
              style={{ cursor: "pointer" }}
            >
              <circle cx={c.x} cy={c.y} r={isHot ? 6 : 4} fill={isHot ? "#fff5f5" : "#ff5364"} stroke="#ff5364" strokeWidth="2.5" />
              <text x={c.x} y={h - 2} textAnchor="middle" fill="#d5c3c6" fontSize="10">
                {c.label}
              </text>
            </g>
          );
        })}
      </svg>
    </section>
  );
}
