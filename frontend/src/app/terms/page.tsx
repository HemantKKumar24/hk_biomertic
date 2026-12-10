import { CLUB } from "@/lib/club";

export default function TermsPage() {
  return (
    <section className="wrap section info-page policy">
      <h1>Terms &amp; Conditions</h1>
      <h2>Membership and access</h2>
      <p>
        An online request does not activate a membership. {CLUB.name} staff confirm membership plans, fees, access
        dates, and club rules directly with you.
      </p>
      <h2>Using your account</h2>
      <p>
        Keep your access key private. Contact the front desk to correct attendance entries or generate a new access key.
      </p>
      <h2>Check-in</h2>
      <p>
        Show your digital member card or provide your member code at the front desk. Staff confirm eligibility and record
        your visit.
      </p>
      <h2>Contact</h2>
      <p>
        Contact {CLUB.name} at <a href={`mailto:${CLUB.email}`}>{CLUB.email}</a> or{" "}
        <a href={CLUB.phoneHref}>{CLUB.phoneDisplay}</a>.
      </p>
    </section>
  );
}
