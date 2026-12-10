import { CLUB } from "@/lib/club";

export default function PrivacyPage() {
  return (
    <section className="wrap section info-page policy">
      <h1>Privacy Policy</h1>
      <h2>Information the app stores</h2>
      <p>
        Membership and trial requests store the contact details you submit. {CLUB.name} also stores member codes,
        membership expiry dates, workout logs, class bookings, visit timestamps, and session data used to keep you
        signed in.
      </p>
      <h2>How it is used</h2>
      <p>
        Club coaches and front-desk staff use these records to respond to requests, manage memberships, and confirm
        visits. Members can view and update their own profile records inside the Member Portal.
      </p>
      <h2>Questions about your data</h2>
      <p>
        For a correction or removal request, email <a href={`mailto:${CLUB.email}`}>{CLUB.email}</a> or call{" "}
        <a href={CLUB.phoneHref}>{CLUB.phoneDisplay}</a>.
      </p>
    </section>
  );
}
