const ROW_ONE = [
  "State-of-the-Art Strength Floor",
  "Personal Training & Nutrition",
  "Morning Cardio & Conditioning",
  "Yoga, HIIT & Mobility",
  "Bowenpally, Hyderabad",
  "HMAC-Signed Digital Entry Pass",
];

const ROW_TWO = [
  "Real-Time Class Capacity",
  "Persisted User QR Credentials",
  "Workout & PR Tracking",
  "Instant Front-Desk Verification",
  "Role-Isolated Admin Controls",
  "Transparent Billing & Receipts",
];

export function DualMarquee() {
  return (
    <section className="section" aria-label="Club capabilities and training disciplines">
      <div className="marquee-wrap">
        <div className="marquee-track">
          {[...ROW_ONE, ...ROW_ONE].map((item, idx) => (
            <span className="marquee-pill" key={`r1-${idx}`}>
              <em>&#9670;</em>
              {item}
            </span>
          ))}
        </div>
        <div className="marquee-track rtl">
          {[...ROW_TWO, ...ROW_TWO].map((item, idx) => (
            <span className="marquee-pill" key={`r2-${idx}`}>
              <em>&#10022;</em>
              {item}
            </span>
          ))}
        </div>
      </div>
    </section>
  );
}
