export function HexTunnelBackdrop() {
  const rings = [1, 2, 3, 4, 5, 6];
  return (
    <div className="hex-tunnel" aria-hidden="true">
      {rings.map((ring) => (
        <span
          key={ring}
          className="hex-ring"
          style={{
            transform: `translate(-50%, -50%) scale(${0.35 + ring * 0.22})`,
            opacity: 0.42 - ring * 0.05,
            animationDelay: `${ring * 0.25}s`,
          }}
        />
      ))}
      <div className="floating-dumbbell">
        <svg viewBox="0 0 180 80" width="170" height="76" fill="none">
          <defs>
            <linearGradient id="plateGrad" x1="0" y1="0" x2="1" y2="1">
              <stop offset="0%" stopColor="#ff6b7a" />
              <stop offset="100%" stopColor="#8d1424" />
            </linearGradient>
          </defs>
          <rect x="46" y="34" width="88" height="12" rx="4" fill="#d5c3c6" />
          <rect x="28" y="14" width="18" height="52" rx="5" fill="url(#plateGrad)" stroke="#ff8e99" strokeWidth="1.5" />
          <rect x="14" y="21" width="12" height="38" rx="4" fill="url(#plateGrad)" stroke="#ff8e99" strokeWidth="1.5" />
          <rect x="134" y="14" width="18" height="52" rx="5" fill="url(#plateGrad)" stroke="#ff8e99" strokeWidth="1.5" />
          <rect x="154" y="21" width="12" height="38" rx="4" fill="url(#plateGrad)" stroke="#ff8e99" strokeWidth="1.5" />
        </svg>
        <span className="pedestal-ring" />
      </div>
    </div>
  );
}
