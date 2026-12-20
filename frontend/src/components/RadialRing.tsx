"use client";

import { Cell, Pie, PieChart, ResponsiveContainer } from "recharts";

export function RadialRing({
  percent,
  label,
  size = 112,
}: {
  percent: number;
  label?: string;
  size?: number;
}) {
  const clamped = Math.max(0, Math.min(100, Math.round(percent)));
  const data = [
    { name: "done", value: clamped },
    { name: "rest", value: Math.max(0, 100 - clamped) },
  ];

  return (
    <div className="mp-radial-wrap" style={{ width: size, height: size }}>
      <ResponsiveContainer width="100%" height="100%">
        <PieChart>
          <defs>
            <linearGradient id="tmfRingGlow" x1="0" y1="0" x2="1" y2="1">
              <stop offset="0%" stopColor="#ff4d63" />
              <stop offset="100%" stopColor="#c81928" />
            </linearGradient>
          </defs>
          <Pie
            data={data}
            cx="50%"
            cy="50%"
            startAngle={90}
            endAngle={-270}
            innerRadius="74%"
            outerRadius="94%"
            stroke="none"
            dataKey="value"
            cornerRadius={8}
            animationDuration={900}
          >
            <Cell fill="url(#tmfRingGlow)" />
            <Cell fill="rgba(255,255,255,0.08)" />
          </Pie>
        </PieChart>
      </ResponsiveContainer>
      <div className="mp-radial-center">
        <strong>{clamped}%</strong>
        {label ? <span>{label}</span> : null}
      </div>
    </div>
  );
}
