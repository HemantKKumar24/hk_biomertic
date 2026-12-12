"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { MemberQrCode } from "@/components/MemberQrCode";
import { CLUB } from "@/lib/club";

interface ChatMsg {
  side: "in" | "out";
  text: string;
  time: string;
}

const CHAT_SCENARIOS: Record<string, { label: string; messages: ChatMsg[] }> = {
  renewal: {
    label: "Membership Renewal",
    messages: [
      {
        side: "in",
        text: "Hi Rahul! Your Gold Membership at TEAM MUSCLE FITNESS renews in 5 days. Want us to extend it?",
        time: "09:15 AM",
      },
      { side: "out", text: "Yes please! Extend my Gold renewal for next cycle, I will pay via UPI tonight.", time: "09:17 AM" },
      { side: "in", text: "Done! Your digital pass stays active for morning & evening batches.", time: "09:18 AM" },
    ],
  },
  demo: {
    label: "3-Day Free Trial",
    messages: [
      {
        side: "in",
        text: "Welcome to TEAM MUSCLE FITNESS Bowenpally! Your trial session is set for 6:00 PM.",
        time: "02:00 PM",
      },
      { side: "out", text: "Can I join Coach Rahemathkhan's 7:00 AM Strength Training instead?", time: "02:03 PM" },
      { side: "in", text: "Rescheduled for 7:00 AM tomorrow! Bring clean gym shoes and water.", time: "02:04 PM" },
    ],
  },
  streak: {
    label: "Weekly Streak Alert",
    messages: [
      { side: "in", text: "5/5 workouts completed this week! Your Silver plan progress report is ready.", time: "07:45 PM" },
      { side: "out", text: "Awesome! Booked Yoga & Flexibility at 6:00 PM with Coach Surendar.", time: "07:46 PM" },
    ],
  },
};

const TABS = [
  {
    id: "card",
    title: "Digital QR Access Pass & Full Lookup",
    summary: "Type any member code below to preview a real scannable QR pass encoding access & member details.",
  },
  {
    id: "whatsapp",
    title: "WhatsApp Support & Renewal Alerts",
    summary: "See how our Bowenpally team handles trials, renewals, and batch bookings quickly.",
  },
  {
    id: "streak",
    title: "Weekly Goals, Streaks & Workout Logs",
    summary: "Members set weekly targets, log exercises & PRs, and track attendance charts.",
  },
  {
    id: "classes",
    title: "Live Class Timetable & Spot Booking",
    summary: "Reserve Morning Cardio, Strength Training, Yoga & HIIT spots in one click.",
  },
] as const;

export function InteractiveShowcase() {
  const [activeTab, setActiveTab] = useState(0);
  const [sampleCode, setSampleCode] = useState("TMF-101");
  const [scenarioKey, setScenarioKey] = useState<keyof typeof CHAT_SCENARIOS>("renewal");
  const [visibleCount, setVisibleCount] = useState(1);
  const [typing, setTyping] = useState(false);

  useEffect(() => {
    const timer = window.setInterval(() => {
      setActiveTab((prev) => (prev + 1) % TABS.length);
    }, 9000);
    return () => window.clearInterval(timer);
  }, [activeTab]);

  useEffect(() => {
    if (TABS[activeTab].id !== "whatsapp") return;
    const total = CHAT_SCENARIOS[scenarioKey].messages.length;
    setVisibleCount(0);
    setTyping(true);

    const timers: number[] = [];
    for (let i = 1; i <= total; i++) {
      timers.push(
        window.setTimeout(() => {
          setTyping(i < total);
          setVisibleCount(i);
        }, i * 850)
      );
    }
    return () => timers.forEach(window.clearTimeout);
  }, [activeTab, scenarioKey]);

  const cleanPreviewCode = sampleCode.toUpperCase().replace(/[^A-Z0-9-]/g, "").slice(0, 16) || "TMF-101";

  return (
    <section className="wrap section" id="experience">
      <p className="eyebrow">INTERACTIVE CLUB EXPERIENCE</p>
      <h2>Built for Real Training, Every Single Day</h2>
      <p>Click any pillar below or let the live preview walk you through how members train with us.</p>

      <div className="showcase-grid">
        <div className="showcase-tabs" role="tablist" aria-label="Club experience highlights">
          {TABS.map((tab, idx) => {
            const active = idx === activeTab;
            return (
              <button
                key={tab.id}
                type="button"
                role="tab"
                aria-selected={active}
                className={`showcase-tab${active ? " active-tab" : ""}`}
                onClick={() => setActiveTab(idx)}
              >
                {tab.title}
                <small>{tab.summary}</small>
                <span className="tab-progress" key={active ? `active-${activeTab}` : tab.id} />
              </button>
            );
          })}
        </div>

        <div className="showcase-stage" role="tabpanel">
          {TABS[activeTab].id === "card" && (
            <>
              <div className="record-heading">
                <h3 style={{ fontSize: "1.3rem" }}>Live QR Access Pass Generator</h3>
                <span className="badge ok-badge">Active &middot; HMAC Signed</span>
              </div>
              <p style={{ margin: 0 }}>
                Type any code (2&ndash;16 letters, numbers, hyphens) to preview the scannable QR pass carrying club,
                code, plan, and portal access data:
              </p>
              <label>
                Preview member code
                <input
                  value={sampleCode}
                  onChange={(e) => setSampleCode(e.target.value)}
                  maxLength={16}
                  placeholder="TMF-101"
                />
              </label>
              <div className="member-card" style={{ marginInline: "auto", width: "100%" }}>
                <MemberQrCode
                  value={JSON.stringify({
                    v: 1,
                    club: CLUB.name,
                    code: cleanPreviewCode,
                    plan: "Gold",
                    status: "Active",
                    url: `${CLUB.portalUrl}/member?code=${cleanPreviewCode}`,
                  })}
                  code={cleanPreviewCode}
                  size={168}
                  label="Preview QR Pass"
                />
              </div>
              <div className="hero-actions">
                <Link className="button" href="/member">
                  Open my member pass
                </Link>
                <Link className="quiet" href="/classes">
                  View class timetable
                </Link>
              </div>
            </>
          )}

          {TABS[activeTab].id === "whatsapp" && (
            <>
              <div className="record-heading">
                <h3 style={{ fontSize: "1.3rem" }}>Member Support Chat Preview</h3>
                <div style={{ display: "flex", gap: ".4rem", flexWrap: "wrap" }}>
                  {Object.entries(CHAT_SCENARIOS).map(([k, val]) => (
                    <button
                      key={k}
                      type="button"
                      className={`quiet pill-btn${scenarioKey === k ? " active-nav" : ""}`}
                      onClick={() => setScenarioKey(k as keyof typeof CHAT_SCENARIOS)}
                    >
                      {val.label}
                    </button>
                  ))}
                </div>
              </div>

              <div className="wa-phone">
                <div className="wa-header">
                  <div>
                    <strong>{CLUB.name}</strong>
                    <span style={{ display: "block" }}>Bowenpally Front Desk</span>
                  </div>
                  <span>Online</span>
                </div>
                <div className="wa-body">
                  {CHAT_SCENARIOS[scenarioKey].messages.slice(0, visibleCount).map((m, idx) => (
                    <div key={`${scenarioKey}-${idx}`} className={`wa-bubble ${m.side}`}>
                      {m.text}
                      <span className="wa-time">{m.time}</span>
                    </div>
                  ))}
                  {typing ? (
                    <div className="wa-typing" aria-label="Typing">
                      <span />
                      <span />
                      <span />
                    </div>
                  ) : null}
                </div>
              </div>
            </>
          )}

          {TABS[activeTab].id === "streak" && (
            <>
              <div className="record-heading">
                <h3 style={{ fontSize: "1.3rem" }}>Member Consistency &amp; Workout Journal</h3>
                <span className="badge active">6-Week Streak</span>
              </div>
              <div className="pulse-metric">
                <div className="zone-meta">
                  <span>Weekly Session Target</span>
                  <strong>4 / 5 sessions</strong>
                </div>
                <div className="pulse-bar-track">
                  <div className="pulse-bar-fill" style={{ width: "80%" }} />
                </div>
              </div>
              <div className="card" style={{ background: "#120e10" }}>
                <div className="record-heading">
                  <strong>Strength Training &middot; PR Day</strong>
                  <span className="badge ok-badge">60 min</span>
                </div>
                <p style={{ marginTop: ".5rem" }}>
                  Squat 5x5 @ 110 kg &middot; Incline Dumbbell Press 4x8 &middot; Lat Pulldown 4x10
                </p>
              </div>
              <Link className="button" href="/member">
                Log workouts in Member Portal
              </Link>
            </>
          )}

          {TABS[activeTab].id === "classes" && (
            <>
              <div className="record-heading">
                <h3 style={{ fontSize: "1.3rem" }}>Coached Group Sessions</h3>
                <span className="badge active">Live Capacity</span>
              </div>
              <div className="zone-list">
                <div className="card" style={{ padding: ".85rem 1rem", background: "#120e10" }}>
                  <div className="record-heading">
                    <strong>Morning Cardio</strong>
                    <span className="badge ok-badge">06:00 &ndash; 07:00</span>
                  </div>
                  <p style={{ margin: ".35rem 0 0", fontSize: ".88rem" }}>Coach Rahemathkhan &middot; 30 spots</p>
                </div>
                <div className="card" style={{ padding: ".85rem 1rem", background: "#120e10" }}>
                  <div className="record-heading">
                    <strong>Strength Training</strong>
                    <span className="badge warn-badge">07:00 &ndash; 08:00</span>
                  </div>
                  <p style={{ margin: ".35rem 0 0", fontSize: ".88rem" }}>Coach Rahemathkhan &middot; 20 spots</p>
                </div>
                <div className="card" style={{ padding: ".85rem 1rem", background: "#120e10" }}>
                  <div className="record-heading">
                    <strong>Yoga &amp; Flexibility</strong>
                    <span className="badge active">18:00 &ndash; 19:00</span>
                  </div>
                  <p style={{ margin: ".35rem 0 0", fontSize: ".88rem" }}>Coach Surendar &middot; 25 spots</p>
                </div>
              </div>
              <Link className="button" href="/classes">
                Explore full class timetable
              </Link>
            </>
          )}
        </div>
      </div>
    </section>
  );
}
