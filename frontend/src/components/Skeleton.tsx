export function SkeletonLine({ width = "100%", height = "1rem" }: { width?: string; height?: string }) {
  return <span className="skeleton-line" style={{ width, height }} aria-hidden="true" />;
}

export function SkeletonCard({ lines = 3 }: { lines?: number }) {
  return (
    <div className="card skeleton-card" aria-hidden="true">
      <SkeletonLine width="42%" height="0.8rem" />
      <SkeletonLine width="75%" height="1.5rem" />
      {Array.from({ length: lines }).map((_, idx) => (
        <SkeletonLine key={idx} width={idx === lines - 1 ? "60%" : "95%"} height="0.9rem" />
      ))}
    </div>
  );
}

export function PortalSkeleton({ title = "Loading workspace…" }: { title?: string }) {
  return (
    <div className="wrap section portal" aria-busy="true" aria-label={title}>
      <div className="skeleton-stack">
        <SkeletonLine width="8rem" height="0.85rem" />
        <SkeletonLine width="18rem" height="2.4rem" />
      </div>
      <div className="stats-4" style={{ marginTop: "1.25rem" }}>
        <SkeletonCard lines={1} />
        <SkeletonCard lines={1} />
        <SkeletonCard lines={1} />
        <SkeletonCard lines={1} />
      </div>
      <div className="grid" style={{ marginTop: "1.25rem" }}>
        <SkeletonCard lines={4} />
        <SkeletonCard lines={4} />
      </div>
    </div>
  );
}
