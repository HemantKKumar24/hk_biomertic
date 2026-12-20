"use client";

import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

export interface LinePoint {
  label: string;
  value: number;
  hint?: string;
}

function CustomAreaTooltip({
  active,
  payload,
  prefix = "",
}: {
  active?: boolean;
  payload?: Array<{ payload: LinePoint }>;
  prefix?: string;
}) {
  if (!active || !payload?.length) return null;
  const point = payload[0].payload;
  return (
    <div className="mp-chart-tooltip">
      <span className="mp-chart-tooltip-label">{point.hint || point.label}</span>
      <strong className="mp-chart-tooltip-val">
        {prefix}
        {point.value.toLocaleString("en-IN")}
        {prefix ? "" : point.value === 1 ? " visit" : " visits"}
      </strong>
    </div>
  );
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
  const latest = points[points.length - 1];

  return (
    <section className="card activity">
      <div className="record-heading" style={{ marginBottom: ".45rem" }}>
        <div>
          <h2>{heading}</h2>
          {subtitle ? <p style={{ margin: ".15rem 0 0", fontSize: ".8rem" }}>{subtitle}</p> : null}
        </div>
        {latest ? (
          <div style={{ textAlign: "right" }}>
            <strong style={{ color: "#ff4d63", fontSize: "1.18rem", fontVariantNumeric: "tabular-nums" }}>
              {prefix}
              {latest.value.toLocaleString("en-IN")}
            </strong>
            <span style={{ display: "block", fontSize: ".72rem", color: "#a1a1aa" }}>
              {latest.hint || latest.label}
            </span>
          </div>
        ) : null}
      </div>

      <div style={{ width: "100%", height: 175 }}>
        <ResponsiveContainer width="100%" height="100%">
          <AreaChart data={points} margin={{ top: 10, right: 12, left: -24, bottom: 0 }}>
            <defs>
              <linearGradient id="tmfAreaGlow" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="#ef233c" stopOpacity={0.5} />
                <stop offset="100%" stopColor="#ef233c" stopOpacity={0.02} />
              </linearGradient>
            </defs>
            <CartesianGrid stroke="rgba(255,255,255,0.055)" strokeDasharray="3 4" vertical={false} />
            <XAxis
              dataKey="label"
              tick={{ fill: "#a1a1aa", fontSize: 11 }}
              axisLine={{ stroke: "rgba(255,255,255,0.1)" }}
              tickLine={false}
            />
            <YAxis
              allowDecimals={false}
              tick={{ fill: "#71717a", fontSize: 10 }}
              axisLine={false}
              tickLine={false}
            />
            <Tooltip
              content={<CustomAreaTooltip prefix={prefix} />}
              cursor={{ stroke: "rgba(239,35,60,0.4)", strokeWidth: 1, strokeDasharray: "4 4" }}
            />
            <Area
              type="monotone"
              dataKey="value"
              stroke="#ef233c"
              strokeWidth={2.75}
              fill="url(#tmfAreaGlow)"
              dot={{ r: 3.5, fill: "#ef233c", stroke: "#ef233c", strokeWidth: 1.5 }}
              activeDot={{ r: 6, fill: "#ffffff", stroke: "#ef233c", strokeWidth: 2.5 }}
              animationDuration={850}
            />
          </AreaChart>
        </ResponsiveContainer>
      </div>
    </section>
  );
}
