"use client";

import { useState } from "react";

export function StrengthCalculator() {
  const [weight, setWeight] = useState(80);
  const [reps, setReps] = useState(5);
  const [bodyweight, setBodyweight] = useState(72);

  // Epley 1RM formula
  const oneRepMax = reps === 1 ? weight : Math.round(weight * (1 + reps / 30));
  const proteinLow = Math.round(bodyweight * 1.6);
  const proteinHigh = Math.round(bodyweight * 2.2);

  const zones = [
    { name: "Hypertrophy & Volume (70%)", pct: 70, repsHint: "8–12 reps" },
    { name: "Strength Base (82.5%)", pct: 82.5, repsHint: "4–6 reps" },
    { name: "Heavy Peaking (92.5%)", pct: 92.5, repsHint: "1–3 reps" },
  ];

  return (
    <section className="wrap section" id="calculator">
      <p className="eyebrow">INTERACTIVE TRAINING TOOL</p>
      <h2>Strength &amp; 1RM Zone Calculator</h2>
      <p>Dial in your working sets before you step under the barbell. Adjust weight, reps, and bodyweight live.</p>

      <div className="calc-grid">
        <div className="card">
          <form onSubmit={(e) => e.preventDefault()} style={{ marginTop: 0 }}>
            <label>
              Working Set Weight: <strong>{weight} kg</strong>
              <input
                className="calc-slider"
                type="range"
                min={20}
                max={260}
                step={2.5}
                value={weight}
                onChange={(e) => setWeight(Number(e.target.value))}
              />
            </label>

            <label>
              Reps Completed: <strong>{reps} reps</strong>
              <input
                className="calc-slider"
                type="range"
                min={1}
                max={12}
                step={1}
                value={reps}
                onChange={(e) => setReps(Number(e.target.value))}
              />
            </label>

            <label>
              Bodyweight (for daily protein): <strong>{bodyweight} kg</strong>
              <input
                className="calc-slider"
                type="range"
                min={40}
                max={140}
                step={1}
                value={bodyweight}
                onChange={(e) => setBodyweight(Number(e.target.value))}
              />
            </label>
          </form>
        </div>

        <div className="card">
          <div className="record-heading">
            <div>
              <p className="eyebrow" style={{ marginBottom: ".25rem" }}>
                ESTIMATED 1-REP MAX
              </p>
              <strong style={{ fontSize: "2.4rem", lineHeight: 1 }}>{oneRepMax} kg</strong>
            </div>
            <div style={{ textAlign: "right" }}>
              <span style={{ fontSize: ".85rem", color: "var(--muted)", display: "block" }}>Daily Protein Target</span>
              <strong style={{ fontSize: "1.2rem", color: "var(--accent)" }}>
                {proteinLow}&ndash;{proteinHigh} g / day
              </strong>
            </div>
          </div>

          <div className="zone-list">
            {zones.map((zone) => {
              const targetKg = Math.round((oneRepMax * zone.pct) / 100);
              return (
                <div className="zone-row" key={zone.name}>
                  <div className="zone-meta">
                    <span>{zone.name}</span>
                    <strong>
                      {targetKg} kg <small style={{ color: "var(--muted)", fontWeight: 400 }}>({zone.repsHint})</small>
                    </strong>
                  </div>
                  <div className="zone-track">
                    <div className="zone-fill" style={{ width: `${zone.pct}%` }} />
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </div>
    </section>
  );
}
