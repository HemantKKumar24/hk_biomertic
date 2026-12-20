import sys
import unittest
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

BACKEND_DIR = str(Path(__file__).resolve().parents[1])
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from helpers import (
    PENDING_PAYMENT_GRACE_DAYS,
    compute_payment_summaries_for_users,
    enforce_pending_payment_suspension,
)


class _FakeResult:
    def __init__(self, rows):
        self._rows = rows

    def scalars(self):
        return self

    def all(self):
        return self._rows


def _make_payment(amount, paid_at: date, *, kind="membership", status="confirmed", refunded=0, user_id=1):
    return SimpleNamespace(
        user_id=user_id,
        amount=Decimal(str(amount)),
        refunded_amount=Decimal(str(refunded)),
        status=status,
        kind=kind,
        paid_at=datetime.combine(paid_at, datetime.min.time(), tzinfo=timezone.utc),
    )


def _make_membership(price=1999, start_date=None, expires_at=None, payment_due_at=None):
    today = date.today()
    return SimpleNamespace(
        purchased_price=Decimal(str(price)),
        start_date=start_date or today,
        expires_at=expires_at or (today + timedelta(days=30)),
        payment_due_at=payment_due_at or (today + timedelta(days=30)),
        status="ACTIVE",
        paused=False,
    )


class PendingPaymentGraceTests(unittest.TestCase):
    def test_partial_payment_within_7_days_is_not_expired_and_does_not_suspend(self):
        today = date(2026, 12, 19)
        orig_day = today - timedelta(days=4)
        m = _make_membership(price=2000, start_date=orig_day, expires_at=orig_day + timedelta(days=30))
        payments = [_make_payment(800, orig_day)]

        db = MagicMock()
        db.execute.return_value = _FakeResult(payments)

        summary = compute_payment_summaries_for_users(db, {1: m}, today=today)[1]
        self.assertEqual(summary["payment_status"], "PARTIAL")
        self.assertEqual(summary["paid_amount"], 800.0)
        self.assertEqual(summary["pending_amount"], 1200.0)
        self.assertEqual(summary["original_payment_date"], orig_day.isoformat())
        self.assertEqual(summary["grace_deadline"], (orig_day + timedelta(days=PENDING_PAYMENT_GRACE_DAYS)).isoformat())
        self.assertEqual(summary["grace_days_left"], 3)
        self.assertFalse(summary["grace_expired"])

        user = SimpleNamespace(id=1, role="USER", status="ACTIVE", gym_id=1, email="a@b.com", full_name="Test")
        suspended = enforce_pending_payment_suspension(db, user=user, membership=m, summary=summary, today=today, send_email=False)
        self.assertFalse(suspended)
        self.assertEqual(user.status, "ACTIVE")

    def test_partial_payment_on_day_7_exact_is_still_allowed(self):
        today = date(2026, 12, 19)
        orig_day = today - timedelta(days=7)
        m = _make_membership(price=2000, start_date=orig_day, expires_at=orig_day + timedelta(days=30))
        db = MagicMock()
        db.execute.return_value = _FakeResult([_make_payment(500, orig_day)])

        summary = compute_payment_summaries_for_users(db, {1: m}, today=today)[1]
        self.assertEqual(summary["grace_days_left"], 0)
        self.assertFalse(summary["grace_expired"])

    def test_second_partial_payment_does_not_reset_original_grace_deadline_and_day_8_auto_suspends(self):
        today = date(2026, 12, 19)
        orig_day = today - timedelta(days=8)
        m = _make_membership(price=2000, start_date=orig_day, expires_at=orig_day + timedelta(days=30))
        payments = [
            _make_payment(500, orig_day, kind="membership"),
            _make_payment(500, today - timedelta(days=1), kind="other"),
        ]
        db = MagicMock()
        db.execute.return_value = _FakeResult(payments)

        summary = compute_payment_summaries_for_users(db, {1: m}, today=today)[1]
        self.assertEqual(summary["payment_status"], "PARTIAL")
        self.assertEqual(summary["pending_amount"], 1000.0)
        self.assertEqual(summary["original_payment_date"], orig_day.isoformat())
        self.assertEqual(summary["grace_days_left"], -1)
        self.assertTrue(summary["grace_expired"])

        user = SimpleNamespace(id=1, role="USER", status="ACTIVE", gym_id=1, email="a@b.com", full_name="Test")
        with patch("helpers.revoke_all_user_sessions") as mock_revoke, patch("helpers.log_audit") as mock_audit:
            suspended = enforce_pending_payment_suspension(
                db, user=user, membership=m, summary=summary, today=today, send_email=False
            )
            self.assertTrue(suspended)
            self.assertEqual(user.status, "SUSPENDED")
            self.assertEqual(m.status, "OVERDUE")
            self.assertEqual(m.payment_due_at, orig_day + timedelta(days=7))
            mock_revoke.assert_called_once_with(db, 1, "pending_payment_grace_expired")
            mock_audit.assert_called_once()
            db.commit.assert_called_once()

    def test_full_payment_clears_pending_and_grace(self):
        today = date(2026, 12, 19)
        orig_day = today - timedelta(days=6)
        m = _make_membership(price=2000, start_date=orig_day, expires_at=orig_day + timedelta(days=30))
        payments = [
            _make_payment(500, orig_day, kind="membership"),
            _make_payment(1500, today, kind="other"),
        ]
        db = MagicMock()
        db.execute.return_value = _FakeResult(payments)

        summary = compute_payment_summaries_for_users(db, {1: m}, today=today)[1]
        self.assertEqual(summary["payment_status"], "PAID")
        self.assertEqual(summary["pending_amount"], 0.0)
        self.assertIsNone(summary["grace_deadline"])
        self.assertFalse(summary["grace_expired"])

    def test_renewal_resets_cycle_and_7_day_grace_from_renewal_payment_date(self):
        today = date(2026, 12, 19)
        old_day = today - timedelta(days=40)
        m = _make_membership(price=2000, start_date=today, expires_at=today + timedelta(days=30))
        payments = [
            _make_payment(1000, old_day, kind="membership"),
            _make_payment(600, today, kind="renewal"),
        ]
        db = MagicMock()
        db.execute.return_value = _FakeResult(payments)

        summary = compute_payment_summaries_for_users(db, {1: m}, today=today)[1]
        self.assertEqual(summary["payment_status"], "PARTIAL")
        self.assertEqual(summary["paid_amount"], 600.0)
        self.assertEqual(summary["pending_amount"], 1400.0)
        self.assertEqual(summary["original_payment_date"], today.isoformat())
        self.assertEqual(summary["grace_deadline"], (today + timedelta(days=7)).isoformat())
        self.assertEqual(summary["grace_days_left"], 7)
        self.assertFalse(summary["grace_expired"])

    def test_unpaid_pending_zero_paid_does_not_auto_suspend_via_partial_rule(self):
        today = date(2026, 12, 19)
        m = _make_membership(price=2000, payment_due_at=today - timedelta(days=2))
        db = MagicMock()
        db.execute.return_value = _FakeResult([])

        summary = compute_payment_summaries_for_users(db, {1: m}, today=today)[1]
        self.assertEqual(summary["payment_status"], "PENDING")
        self.assertTrue(summary["grace_expired"])

        user = SimpleNamespace(id=1, role="USER", status="ACTIVE", gym_id=1, email="a@b.com", full_name="Test")
        suspended = enforce_pending_payment_suspension(db, user=user, membership=m, summary=summary, today=today, send_email=False)
        self.assertFalse(suspended)
        self.assertEqual(user.status, "ACTIVE")


if __name__ == "__main__":
    unittest.main()
