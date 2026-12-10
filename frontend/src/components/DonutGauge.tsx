"use client";

export function DonutGauge({
  percent,
  label,
  sublabel,
  size = 136,
}: {
  percent: number;
  label: string;
  sublabel?: string;
  size?: number;
}) {
  const clamped = Math.max(0, Math.min(100, Math.round(percent)));
  const stroke = 11;
  const radius = (size - stroke) / 2;
  const circumference = 2 * Math.PI * radius;
  const offset = circumference - (clamped / 100) * circumference;

  return (
    <div className="donut-wrap">
      <div className="donut-box" style={{ width: size, height: size }}>
        <svg viewBox={`0 0 ${size} ${size}`} className="donut-svg" aria-label={`${label}: ${clamped}%`}>
          <circle
            className="donut-track"
            cx={size / 2}
            cy={size / 2}
            r={radius}
            strokeWidth={stroke}
            fill="none"
          />
          <circle
            className="donut-fill"
            cx={size / 2}
            cy={size / 2}
            r={radius}
            strokeWidth={stroke}
            fill="none"
            strokeDasharray={circumference}
            strokeDashoffset={offset}
            strokeLinecap="round"
            transform={`rotate(-90 ${size / 2} ${size / 2})`}
          />
        </svg>
        <div className="donut-center">
          <strong>{clamped}%</strong>
          {sublabel ? <span>{sublabel}</span> : null}
        </div>
      </div>
      <span className="donut-label">{label}</span>
    </div>
  );
}
