import { TMF_TESTIMONIALS } from "@/lib/club";

const ROW_ONE = [
  "State-of-the-Art Equipment",
  "Personal Training & Nutrition",
  "Morning Cardio & Strength",
  "Yoga, HIIT & Mobility",
  "Bowenpally, Hyderabad",
  "Code 39 Digital Check-In",
];

export function DualMarquee() {
  return (
    <section className="section" aria-label="Member stories and club highlights">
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
          {[...TMF_TESTIMONIALS, ...TMF_TESTIMONIALS].map((t, idx) => (
            <span className="marquee-pill" key={`r2-${idx}`}>
              <em>&#9733;</em>
              {t.name} ({t.tenure}) &mdash; &ldquo;{t.quote.slice(0, 72)}&hellip;&rdquo;
            </span>
          ))}
        </div>
      </div>
    </section>
  );
}
