export interface ChartDay {
  day: string;
  weekday: string;
  date_label: string;
  count: number;
}

export function AttendanceChart({ heading, series }: { heading: string; series: ChartDay[] }) {
  const total = series.reduce((sum, item) => sum + item.count, 0);
  const peak = Math.max(1, ...series.map((item) => item.count));

  return (
    <section className="card activity" id="attendance-chart">
      <div className="record-heading">
        <h2>{heading}</h2>
        <p>{total} visits &middot; last 7 days</p>
      </div>
      <ul className="chart" aria-label="Daily attendance counts">
        {series.map((item) => {
          const height = Math.max(2, Math.round((item.count / peak) * 64));
          return (
            <li key={item.day}>
              <span>{item.count}</span>
              <svg viewBox="0 0 24 66" aria-hidden="true">
                <rect x="2" y={66 - height} width="20" height={height} rx="3" />
              </svg>
              <time dateTime={item.day}>
                {item.weekday}
                <span className="sr-only"> {item.date_label}</span>
              </time>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
