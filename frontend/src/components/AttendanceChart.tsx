"use client";

import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

export interface ChartDay {
  day: string;
  weekday: string;
  date_label: string;
  count: number;
}

function CustomBarTooltip({
  active,
  payload,
}: {
  active?: boolean;
  payload?: Array<{ payload: ChartDay }>;
}) {
  if (!active || !payload?.length) return null;
  const item = payload[0].payload;
  return (
    <div className="mp-chart-tooltip">
      <span className="mp-chart-tooltip-label">{item.date_label}</span>
      <strong className="mp-chart-tooltip-val">
        {item.count} {item.count === 1 ? "visit" : "visits"}
      </strong>
    </div>
  );
}

export function AttendanceChart({ heading, series }: { heading: string; series: ChartDay[] }) {
  const total = series.reduce((sum, item) => sum + item.count, 0);
  const peak = Math.max(0, ...series.map((item) => item.count));

  return (
    <section className="card activity" id="attendance-chart">
      <div className="record-heading" style={{ marginBottom: ".45rem" }}>
        <h2>{heading}</h2>
        <p style={{ margin: 0, fontSize: ".8rem" }}>
          <strong style={{ color: "#ff4d63" }}>{total}</strong> visits &middot; 7d
        </p>
      </div>
      <div style={{ width: "100%", height: 175 }}>
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={series} margin={{ top: 10, right: 6, left: -24, bottom: 0 }} barCategoryGap="24%">
            <defs>
              <linearGradient id="tmfBarCrimson" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="#ff5468" />
                <stop offset="100%" stopColor="#b91c2b" />
              </linearGradient>
              <linearGradient id="tmfBarMuted" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="#3f3f46" />
                <stop offset="100%" stopColor="#27272a" />
              </linearGradient>
            </defs>
            <CartesianGrid stroke="rgba(255,255,255,0.055)" strokeDasharray="3 4" vertical={false} />
            <XAxis
              dataKey="weekday"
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
              content={<CustomBarTooltip />}
              cursor={{ fill: "rgba(239,35,60,0.08)", radius: 6 }}
            />
            <Bar dataKey="count" radius={[6, 6, 2, 2]} animationDuration={850} background={{ fill: "rgba(255,255,255,0.03)", radius: 6 }}>
              {series.map((entry) => (
                <Cell
                  key={entry.day}
                  fill={entry.count > 0 && entry.count === peak ? "url(#tmfBarCrimson)" : entry.count > 0 ? "#ef233c" : "url(#tmfBarMuted)"}
                />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
    </section>
  );
}
