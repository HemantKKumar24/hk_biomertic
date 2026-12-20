import os
import secrets
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
import pyotp
from sqlalchemy import delete, select

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from bootstrap import seed_gym_defaults  # noqa: E402
from config import get_settings  # noqa: E402
from database import check_db_connection, get_session_factory  # noqa: E402
import main as app_main  # noqa: E402
from models import (  # noqa: E402
    AuditLog,
    Gym,
    GymClass,
    Membership,
    MembershipPlan,
    OneTimeToken,
    Payment,
    SecurityEvent,
    User,
    UserSession,
)
from security import encrypt_mfa_secret, generate_totp_secret, hash_password  # noqa: E402

PG_READY, PG_REASON = check_db_connection()


@unittest.skipUnless(PG_READY, f"PostgreSQL live server required: {PG_REASON}")
class PostgresIntegrationTests(unittest.TestCase):
    """Full RBAC, multi-tenant isolation, dynamic gym Reply-To email, and MFA integration suite."""

    def test_auth_rbac_tenant_isolation_and_qr_lifecycle(self):
        client = TestClient(app_main.app)
        csrf = client.get("/api/auth/csrf").json()["csrf_token"]
        self.assertTrue(csrf)

        self.assertEqual(client.get("/api/health").status_code, 200)
        self.assertEqual(client.get("/api/user/me").status_code, 401)
        self.assertEqual(client.get("/api/admin/dashboard").status_code, 401)
        self.assertEqual(client.get("/api/super-admin/dashboard").status_code, 401)

    def test_multitenant_rbac_isolation_and_dynamic_gym_reply_to(self):
        factory = get_session_factory()
        suffix = secrets.token_hex(4)
        created_gym_ids: list[int] = []
        created_user_ids: list[int] = []
        sa_totp = generate_totp_secret()
        pw = "TestStrongPass123!"
        pw_hash = hash_password(pw)

        sa_email = f"sa-test-{suffix}@example.com"
        admin_a_email = f"admin-a-{suffix}@example.com"
        user_a_email = f"user-a-{suffix}@example.com"
        admin_b_email = f"admin-b-{suffix}@example.com"
        user_b_email = f"user-b-{suffix}@example.com"
        gym_b_slug = f"gym-b-{suffix}"

        sent_emails: list[dict] = []

        class FakeResp:
            status_code = 200

        def fake_httpx_post(url, *, headers=None, json=None, timeout=15):
            if "api.resend.com/emails" in url and isinstance(json, dict):
                sent_emails.append(json)
            return FakeResp()

        with factory() as db:
            tmf = db.execute(select(Gym).where(Gym.slug == "team-muscle-fitness")).scalar_one_or_none()
            if tmf is None:
                tmf = Gym(
                    slug=f"tmf-test-{suffix}",
                    name="Team Muscle Fitness",
                    city="Hyderabad",
                    contact_email="interviewacc2400@gmail.com",
                    email="interviewacc2400@gmail.com",
                    website="https://www.teammusclefitness.com/",
                    status="ACTIVE",
                )
                db.add(tmf)
                db.flush()
                created_gym_ids.append(tmf.id)
            self.assertEqual(tmf.contact_email, "interviewacc2400@gmail.com")
            self.assertEqual(tmf.website, "https://www.teammusclefitness.com/")
            seed_gym_defaults(db, tmf)

            gym_b = Gym(
                slug=gym_b_slug,
                name=f"Gym B {suffix}",
                city="Secunderabad",
                contact_email=f"gymb-desk-{suffix}@example.com",
                email=f"gymb-desk-{suffix}@example.com",
                website="https://gymb.example.com/",
                status="ACTIVE",
            )
            db.add(gym_b)
            db.flush()
            created_gym_ids.append(gym_b.id)
            seed_gym_defaults(db, gym_b)

            sa_user = User(
                email=sa_email,
                full_name="Test Super Admin",
                role="SUPER_ADMIN",
                status="ACTIVE",
                gym_id=None,
                password_hash=pw_hash,
                mfa_enabled=True,
                mfa_secret_encrypted=encrypt_mfa_secret(sa_totp),
            )
            admin_a = User(
                email=admin_a_email,
                full_name="Gym A Admin",
                role="ADMIN",
                status="ACTIVE",
                gym_id=tmf.id,
                password_hash=pw_hash,
            )
            user_a = User(
                email=user_a_email,
                full_name="Gym A Member",
                member_code=f"TMFA-{suffix.upper()}",
                role="USER",
                status="ACTIVE",
                gym_id=tmf.id,
                password_hash=pw_hash,
            )
            admin_b = User(
                email=admin_b_email,
                full_name="Gym B Admin",
                role="ADMIN",
                status="ACTIVE",
                gym_id=gym_b.id,
                password_hash=pw_hash,
            )
            user_b = User(
                email=user_b_email,
                full_name="Gym B Member",
                member_code=f"GYMB-{suffix.upper()}",
                role="USER",
                status="ACTIVE",
                gym_id=gym_b.id,
                password_hash=pw_hash,
            )
            db.add_all([sa_user, admin_a, user_a, admin_b, user_b])
            db.flush()
            created_user_ids.extend([sa_user.id, admin_a.id, user_a.id, admin_b.id, user_b.id])
            db.commit()

            tmf_id = tmf.id
            gym_b_id = gym_b.id
            user_b_id = user_b.id

        try:
            with (
                patch.dict(
                    os.environ,
                    {
                        "EMAIL_PROVIDER": "resend",
                        "EMAIL_FROM": "notifications@teammusclefitness.com",
                        "EMAIL_FROM_NAME": "TMF Gym Management",
                        "RESEND_API_KEY": "re_test_key_placeholder",
                    },
                ),
                patch("email_service.httpx.post", side_effect=fake_httpx_post),
            ):
                get_settings.cache_clear()

                # --- Gym A Admin session ---
                c_admin_a = TestClient(app_main.app)
                csrf_a = c_admin_a.get("/api/auth/csrf").json()["csrf_token"]
                r_login_a = c_admin_a.post(
                    "/api/auth/login",
                    json={"email": admin_a_email, "password": pw},
                    headers={"X-CSRF-Token": csrf_a},
                )
                self.assertEqual(r_login_a.status_code, 200)
                csrf_a = r_login_a.json()["csrf_token"]

                # CASE 1: Gym A admin attempts to access/modify Gym B user -> 403
                r_cross_profile = c_admin_a.put(
                    f"/api/admin/members/{user_b_id}/profile",
                    json={
                        "full_name": "Tampered",
                        "expires_at": (date.today() + timedelta(days=30)).isoformat(),
                        "payment_due_at": (date.today() + timedelta(days=30)).isoformat(),
                    },
                    headers={"X-CSRF-Token": csrf_a},
                )
                self.assertEqual(r_cross_profile.status_code, 403)
                r_cross_status = c_admin_a.post(
                    f"/api/admin/members/{user_b_id}/status",
                    json={"status": "SUSPENDED"},
                    headers={"X-CSRF-Token": csrf_a},
                )
                self.assertEqual(r_cross_status.status_code, 403)

                # CASE 2: Gym A admin attempts to create a user with Gym B gym_id -> rejected (422) & not created
                rogue_email = f"rogue-{suffix}@example.com"
                r_rogue_create = c_admin_a.post(
                    "/api/admin/members",
                    json={
                        "full_name": "Rogue Member",
                        "email": rogue_email,
                        "plan_slug": "basic",
                        "gym_id": gym_b_id,
                    },
                    headers={"X-CSRF-Token": csrf_a},
                )
                self.assertEqual(r_rogue_create.status_code, 422)
                with factory() as db:
                    self.assertIsNone(db.execute(select(User).where(User.email == rogue_email)).scalar_one_or_none())

                # CASE 7: Normal ADMIN cannot access Super Admin endpoints -> 403
                self.assertEqual(c_admin_a.get("/api/super-admin/dashboard").status_code, 403)
                self.assertEqual(
                    c_admin_a.post(
                        "/api/super-admin/gyms",
                        json={"name": "Unauthorized Gym", "city": "X"},
                        headers={"X-CSRF-Token": csrf_a},
                    ).status_code,
                    403,
                )

                # CASE 4: Admin-created member starts PENDING (no setup/reset allowed until approved)
                sent_emails.clear()
                tmf_member_email = f"tmf-new-{suffix}@example.com"
                r_tmf_member = c_admin_a.post(
                    "/api/admin/members",
                    json={
                        "full_name": "TMF New Member",
                        "email": tmf_member_email,
                        "plan_slug": "basic",
                        "payment_amount": 0,
                        "send_setup_email": True,
                    },
                    headers={"X-CSRF-Token": csrf_a},
                )
                self.assertEqual(r_tmf_member.status_code, 201)
                tmf_new_uid = r_tmf_member.json()["id"]
                created_user_ids.append(tmf_new_uid)
                self.assertEqual(r_tmf_member.json()["status"], "PENDING")
                self.assertEqual(len(sent_emails), 0)

                # Pending member cannot receive password reset or forgot-password email
                self.assertEqual(
                    c_admin_a.post(
                        f"/api/admin/members/{tmf_new_uid}/reset-password",
                        headers={"X-CSRF-Token": csrf_a},
                    ).status_code,
                    400,
                )
                self.assertEqual(
                    c_admin_a.post("/api/auth/forgot-password", json={"email": tmf_member_email}).status_code,
                    200,
                )
                self.assertEqual(len(sent_emails), 0)

                # Approving member transitions PENDING -> ACTIVE & dispatches email with TMF Reply-To
                r_tmf_approve = c_admin_a.post(
                    f"/api/admin/members/{tmf_new_uid}/approve",
                    headers={"X-CSRF-Token": csrf_a},
                )
                self.assertEqual(r_tmf_approve.status_code, 200)
                self.assertEqual(r_tmf_approve.json()["status"], "ACTIVE")
                self.assertIn("/set-password?token=", r_tmf_approve.json()["setup_path"])
                self.assertEqual(len(sent_emails), 1)
                self.assertEqual(sent_emails[0]["from"], "TMF Gym Management <notifications@teammusclefitness.com>")
                self.assertEqual(sent_emails[0]["reply_to"], "interviewacc2400@gmail.com")
                self.assertEqual(sent_emails[0]["to"], [tmf_member_email])

                # Partial payment (1000 on 1999 plan -> PARTIAL / 999 pending) -> balance payment (999 -> PAID / 0 pending)
                r_part = c_admin_a.post(
                    "/api/admin/payments",
                    json={"user_id": tmf_new_uid, "amount": 1000, "method": "UPI", "status": "confirmed", "kind": "other"},
                    headers={"X-CSRF-Token": csrf_a},
                )
                self.assertEqual(r_part.status_code, 201)
                ps_half = c_admin_a.get(f"/api/admin/members/{tmf_new_uid}").json()["payment_summary"]
                self.assertEqual(ps_half["payment_status"], "PARTIAL")
                self.assertEqual(ps_half["paid_amount"], 1000.0)
                self.assertEqual(ps_half["pending_amount"], 999.0)

                r_bal = c_admin_a.post(
                    "/api/admin/payments",
                    json={"user_id": tmf_new_uid, "amount": 999, "method": "Cash", "status": "confirmed", "kind": "other"},
                    headers={"X-CSRF-Token": csrf_a},
                )
                self.assertEqual(r_bal.status_code, 201)
                ps_full = c_admin_a.get(f"/api/admin/members/{tmf_new_uid}").json()["payment_summary"]
                self.assertEqual(ps_full["payment_status"], "PAID")
                self.assertEqual(ps_full["paid_amount"], 1999.0)
                self.assertEqual(ps_full["pending_amount"], 0.0)

                # CASE 8: Normal USER cannot access ADMIN or SUPER_ADMIN endpoints -> 403
                c_user_a = TestClient(app_main.app)
                csrf_u = c_user_a.get("/api/auth/csrf").json()["csrf_token"]
                r_login_u = c_user_a.post(
                    "/api/auth/login",
                    json={"email": user_a_email, "password": pw},
                    headers={"X-CSRF-Token": csrf_u},
                )
                self.assertEqual(r_login_u.status_code, 200)
                self.assertEqual(r_login_u.json()["login_count"], 1)
                self.assertEqual(c_user_a.get("/api/user/me").json()["login_count"], 1)
                self.assertEqual(c_user_a.get("/api/admin/dashboard").status_code, 403)
                self.assertEqual(c_user_a.get("/api/super-admin/dashboard").status_code, 403)

                # --- Super Admin session (with TOTP MFA) ---
                c_sa = TestClient(app_main.app)
                csrf_sa = c_sa.get("/api/auth/csrf").json()["csrf_token"]
                r_sa_login = c_sa.post(
                    "/api/auth/login",
                    json={"email": sa_email, "password": pw},
                    headers={"X-CSRF-Token": csrf_sa},
                )
                self.assertEqual(r_sa_login.status_code, 200)
                self.assertTrue(r_sa_login.json()["mfa_required"])

                totp_code = pyotp.TOTP(sa_totp).now()
                r_mfa = c_sa.post("/api/auth/mfa/verify", json={"code": totp_code})
                self.assertEqual(r_mfa.status_code, 200)
                csrf_sa = r_mfa.json()["csrf_token"]

                r_sa_me = c_sa.get("/api/auth/me")
                self.assertEqual(r_sa_me.status_code, 200)
                self.assertEqual(r_sa_me.json()["login_count"], 1)
                self.assertIsNotNone(r_sa_me.json()["reauth_expires_at"])
                self.assertEqual(r_sa_me.json()["mfa_reauth_minutes"], 60)
                sa_users_list = c_sa.get("/api/super-admin/users").json()["items"]
                self.assertTrue(any(item["email"] == sa_email and item["login_count"] == 1 for item in sa_users_list))

                # CASE 3: Super Admin accesses Gym B -> allowed
                r_sa_gyms = c_sa.get("/api/super-admin/gyms")
                self.assertEqual(r_sa_gyms.status_code, 200)
                self.assertTrue(any(g["id"] == gym_b_id for g in r_sa_gyms.json()["items"]))

                # CASE 5: Super Admin-created user/admin starts PENDING, then approval sends Gym B Reply-To email
                sent_emails.clear()
                gym_b_invitee = f"gymb-new-{suffix}@example.com"
                r_invite_b = c_sa.post(
                    "/api/super-admin/users",
                    json={
                        "full_name": "Gym B New User",
                        "email": gym_b_invitee,
                        "role": "USER",
                        "gym_id": gym_b_id,
                        "send_invite_email": True,
                    },
                    headers={"X-CSRF-Token": csrf_sa},
                )
                self.assertEqual(r_invite_b.status_code, 201)
                gym_b_new_uid = r_invite_b.json()["id"]
                created_user_ids.append(gym_b_new_uid)
                self.assertEqual(r_invite_b.json()["status"], "PENDING")
                self.assertEqual(len(sent_emails), 0)

                # Pending user cannot receive Super Admin reset-password link until approved
                self.assertEqual(
                    c_sa.post(
                        f"/api/super-admin/users/{gym_b_new_uid}/reset-password",
                        headers={"X-CSRF-Token": csrf_sa},
                    ).status_code,
                    400,
                )
                self.assertEqual(len(sent_emails), 0)

                r_approve_b = c_sa.post(
                    f"/api/super-admin/users/{gym_b_new_uid}/approve",
                    headers={"X-CSRF-Token": csrf_sa},
                )
                self.assertEqual(r_approve_b.status_code, 200)
                self.assertEqual(r_approve_b.json()["status"], "ACTIVE")
                self.assertEqual(len(sent_emails), 1)
                self.assertEqual(sent_emails[0]["reply_to"], f"gymb-desk-{suffix}@example.com")

                # CASE 6: Changing Gym B contact_email updates future email Reply-To automatically
                updated_gym_b_email = f"gymb-updated-{suffix}@example.com"
                r_upd_b = c_sa.patch(
                    f"/api/super-admin/gyms/{gym_b_id}",
                    json={"contact_email": updated_gym_b_email},
                    headers={"X-CSRF-Token": csrf_sa},
                )
                self.assertEqual(r_upd_b.status_code, 200)

                sent_emails.clear()
                r_reset_b = c_sa.post(
                    f"/api/super-admin/users/{gym_b_new_uid}/reset-password",
                    headers={"X-CSRF-Token": csrf_sa},
                )
                self.assertEqual(r_reset_b.status_code, 200)
                self.assertEqual(len(sent_emails), 1)
                self.assertEqual(sent_emails[0]["reply_to"], updated_gym_b_email)
        finally:
            get_settings.cache_clear()
            with factory() as db:
                if created_user_ids:
                    db.execute(delete(OneTimeToken).where(OneTimeToken.user_id.in_(created_user_ids)))
                    db.execute(delete(UserSession).where(UserSession.user_id.in_(created_user_ids)))
                    db.execute(delete(Payment).where(Payment.user_id.in_(created_user_ids)))
                    db.execute(delete(Membership).where(Membership.user_id.in_(created_user_ids)))
                    db.execute(
                        delete(AuditLog).where(
                            (AuditLog.actor_user_id.in_(created_user_ids))
                            | (AuditLog.target_user_id.in_(created_user_ids))
                        )
                    )
                    db.execute(delete(SecurityEvent).where(SecurityEvent.user_id.in_(created_user_ids)))
                    db.execute(delete(User).where(User.id.in_(created_user_ids)))
                if created_gym_ids:
                    db.execute(delete(AuditLog).where(AuditLog.gym_id.in_(created_gym_ids)))
                    db.execute(delete(SecurityEvent).where(SecurityEvent.gym_id.in_(created_gym_ids)))
                    db.execute(delete(GymClass).where(GymClass.gym_id.in_(created_gym_ids)))
                    db.execute(delete(MembershipPlan).where(MembershipPlan.gym_id.in_(created_gym_ids)))
                    db.execute(delete(Gym).where(Gym.id.in_(created_gym_ids)))
                db.commit()


if __name__ == "__main__":
    unittest.main()
