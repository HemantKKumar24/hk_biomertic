"use client";

export interface PaymentSummary {
  plan_amount: number;
  paid_amount: number;
  pending_amount: number;
  unconfirmed_amount?: number;
  payment_status: "PAID" | "PARTIAL" | "PENDING" | "NONE";
  original_payment_date?: string | null;
  grace_deadline?: string | null;
  grace_days_left?: number | null;
  grace_expired?: boolean;
}

export function accountBadgeClass(status: string): string {
  if (status === "ACTIVE") return "ok-badge";
  if (status === "PENDING") return "warn-badge";
  return "expired";
}

export function membershipBadgeClass(status: string): string {
  if (status === "ACTIVE") return "ok-badge";
  if (status === "PAUSED") return "warn-badge";
  return "expired";
}

export function paymentRowBadgeClass(status: string, amount?: number, planPrice?: number): string {
  if (status === "pending") return "expired";
  if (status === "refunded") return "warn-badge";
  if (status === "confirmed" && planPrice && planPrice > 0 && amount !== undefined && amount < planPrice) {
    return "warn-badge";
  }
  return "ok-badge";
}

export function PaymentStatusBadge({ summary }: { summary?: PaymentSummary | null }) {
  if (!summary || summary.payment_status === "NONE") {
    return <span className="badge">No Plan</span>;
  }
  if (summary.payment_status === "PAID") {
    return (
      <span className="badge ok-badge" title={`Paid ₹${summary.paid_amount.toLocaleString("en-IN")} of ₹${summary.plan_amount.toLocaleString("en-IN")}`}>
        Full Paid · ₹{summary.paid_amount.toLocaleString("en-IN")}
      </span>
    );
  }
  if (summary.payment_status === "PARTIAL") {
    return (
      <span className="badge warn-badge" title={`Paid ₹${summary.paid_amount.toLocaleString("en-IN")} of ₹${summary.plan_amount.toLocaleString("en-IN")}`}>
        Partial · ₹{summary.pending_amount.toLocaleString("en-IN")} Pending
      </span>
    );
  }
  return (
    <span className="badge expired" title={`Plan ₹${summary.plan_amount.toLocaleString("en-IN")}`}>
      Pending · ₹{summary.pending_amount.toLocaleString("en-IN")} Due
    </span>
  );
}
