import Link from "next/link";
import { ArrowUpRight, UserCheck } from "@/components/Icons";

export default function GuidePage() {
  return (
    <section className="wrap section info-page">
      <p className="eyebrow">CLUB WALKTHROUGH</p>
      <h1>From sign-in to check-in</h1>
      <div className="walkthrough grid">
        <img src="/images/gym-11.jpeg" alt="Training floor at TEAM MUSCLE FITNESS" />
        <div className="card">
          <details open name="walkthrough">
            <summary>Get access from the front desk</summary>
            <p>Staff activate your membership and privately share your member code and access key.</p>
          </details>
          <details name="walkthrough">
            <summary>Complete your member profile</summary>
            <p>Sign in to the Member Portal to set your weekly session target, fitness goal, and emergency contact.</p>
          </details>
          <details name="walkthrough">
            <summary>Check in when you arrive</summary>
            <p>Show your signed QR pass to the front desk. Staff verify access and pull up your profile in seconds.</p>
          </details>
          <details name="walkthrough">
            <summary>Track workouts &amp; book classes</summary>
            <p>Your portal tracks weekly streaks, logged lifts, upcoming coached classes, and payment history.</p>
          </details>
        </div>
      </div>
      <Link className="button inline-icon-link" href="/member">
        <UserCheck size={16} aria-hidden="true" />
        <span>Open member portal</span>
        <ArrowUpRight size={15} aria-hidden="true" />
      </Link>
    </section>
  );
}
