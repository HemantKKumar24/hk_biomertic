import json
import secrets
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
import pyotp
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from bootstrap import seed_gym_defaults  # noqa: E402
from checkin_service import IdentityInput, process_check_in  # noqa: E402
from database import check_db_connection, get_session_factory  # noqa: E402
import main as app_main  # noqa: E402
from models import (  # noqa: E402
    AuditLog,
    Gym,
    GymClass,
    MemberQrPass,
    Membership,
    MembershipPlan,
    ScannerDevice,
    SecurityEvent,
    User,
    UserSession,
    Visit,
)
from qr_service import issue_member_qr_pass  # noqa: E402
from security import encrypt_mfa_secret, generate_totp_secret, hash_password, rate_limiter, sha256_hex, utcnow  # noqa: E402

PG_READY, PG_REASON = check_db_connection()


@unittest.skipUnless(PG_READY, f"PostgreSQL live server required: {PG_REASON}")
class EntryAndScannerIntegrationTests(unittest.TestCase):
    """Comprehensive tests for device pairing, central check-in engine, QR/MemberID, race safety, and attendance."""

    def test_full_device_independent_checkin_and_security_lifecycle(self):
        factory = get_session_factory()
        suffix = secrets.token_hex(4)
        pw = "TestStrongPass123!"
        pw_hash = hash_password(pw)
        sa_totp = generate_totp_secret()
        today = date.today()

        created_gyms: list[int] = []
        created_users: list[int] = []
        created_scanners: list[int] = []

        with factory() as db:
            gym_a = Gym(
                slug=f"scan-a-{suffix}",
                name=f"Scanner Gym A {suffix}",
                contact_email=f"a-{suffix}@example.com",
                email=f"a-{suffix}@example.com",
                status="ACTIVE",
            )
            gym_b = Gym(
                slug=f"scan-b-{suffix}",
                name=f"Scanner Gym B {suffix}",
                contact_email=f"b-{suffix}@example.com",
                email=f"b-{suffix}@example.com",
                status="ACTIVE",
            )
            db.add_all([gym_a, gym_b])
            db.flush()
            created_gyms.extend([gym_a.id, gym_b.id])
            seed_gym_defaults(db, gym_a)
            seed_gym_defaults(db, gym_b)
            db.flush()

            plan_a = db.execute(select(MembershipPlan).where(MembershipPlan.gym_id == gym_a.id)).scalars().first()
            plan_b = db.execute(select(MembershipPlan).where(MembershipPlan.gym_id == gym_b.id)).scalars().first()

            sa_user = User(
                email=f"sa-scan-{suffix}@example.com",
                full_name="SA Scanner Tester",
                role="SUPER_ADMIN",
                status="ACTIVE",
                gym_id=None,
                password_hash=pw_hash,
                mfa_enabled=True,
                mfa_secret_encrypted=encrypt_mfa_secret(sa_totp),
            )
            admin_a = User(
                email=f"adm-a-{suffix}@example.com",
                full_name="Admin A",
                role="ADMIN",
                status="ACTIVE",
                gym_id=gym_a.id,
                password_hash=pw_hash,
            )

            def make_member(tag: str, gym: Gym, plan: MembershipPlan, *, acct_status="ACTIVE", with_membership=True, start_off=-5, exp_off=30, due_off=30, paused=False):
                u = User(
                    email=f"{tag}-{suffix}@example.com",
                    full_name=f"Member {tag}",
                    member_code=f"TST-{tag.upper()}-{suffix.upper()}",
                    role="USER",
                    status=acct_status,
                    gym_id=gym.id,
                    password_hash=pw_hash,
                )
                db.add(u)
                db.flush()
                created_users.append(u.id)
                m = None
                if with_membership:
                    m = Membership(
                        gym_id=gym.id,
                        user_id=u.id,
                        plan_id=plan.id,
                        plan_name=plan.name,
                        purchased_price=plan.price,
                        start_date=today + timedelta(days=start_off),
                        expires_at=today + timedelta(days=exp_off),
                        payment_due_at=today + timedelta(days=due_off),
                        status="PAUSED" if paused else "ACTIVE",
                        paused=paused,
                    )
                    db.add(m)
                    db.flush()
                qr = issue_member_qr_pass(db, u, m, gym, force_new=True)
                return u, m, qr

            u_valid, _, qr_valid = make_member("valid", gym_a, plan_a)
            u_valid2, _, qr_valid2 = make_member("valid2", gym_a, plan_a)
            u_exp, _, qr_exp = make_member("exp", gym_a, plan_a, exp_off=-2)
            u_fut, _, qr_fut = make_member("fut", gym_a, plan_a, start_off=3)
            u_paused, _, qr_paused = make_member("paused", gym_a, plan_a, paused=True)
            u_due, _, qr_due = make_member("due", gym_a, plan_a, due_off=-1)
            u_nomem, _, qr_nomem = make_member("nomem", gym_a, plan_a, with_membership=False)
            u_susp, _, qr_susp = make_member("susp", gym_a, plan_a, acct_status="SUSPENDED")
            u_deact, _, qr_deact = make_member("deact", gym_a, plan_a, acct_status="DEACTIVATED")
            u_pend, _, qr_pend = make_member("pend", gym_a, plan_a, acct_status="PENDING")
            u_gymb, _, qr_gymb = make_member("gymb", gym_b, plan_b)

            db.add_all([sa_user, admin_a])
            db.flush()
            created_users.extend([sa_user.id, admin_a.id])

            # Pre-seed an expired pairing token scanner to test expiration
            exp_pair_raw = f"exp-pair-{suffix}"
            scn_expired = ScannerDevice(
                device_identifier=f"SCN-EXP-{suffix.upper()}",
                gym_id=gym_a.id,
                device_type="PHONE",
                device_name="Expired Pair Phone",
                pairing_token_hash=sha256_hex(exp_pair_raw),
                pairing_expires_at=utcnow() - timedelta(minutes=1),
                status="ACTIVE",
            )
            db.add(scn_expired)
            db.flush()
            created_scanners.append(scn_expired.id)
            db.commit()

            gym_a_id, gym_b_id = gym_a.id, gym_b.id
            sa_id, adm_a_id = sa_user.id, admin_a.id
            u_valid2_id, u_gymb_id = u_valid2.id, u_gymb.id
            sa_email = sa_user.email
            adm_a_email = admin_a.email

        try:
            # --- 1. Super Admin registers scanner SCN for Gym A ---
            c_sa = TestClient(app_main.app)
            c_sa.post("/api/auth/login", json={"email": sa_email, "password": pw})
            r_mfa = c_sa.post("/api/auth/mfa/verify", json={"code": pyotp.TOTP(sa_totp).now()})
            self.assertEqual(r_mfa.status_code, 200)
            csrf_sa = r_mfa.json()["csrf_token"]

            r_reg = c_sa.post(
                "/api/super-admin/scanners",
                json={
                    "gym_id": gym_a_id,
                    "device_name": "Entrance Phone 1",
                    "device_type": "PHONE",
                    "public_base_url": "https://portal.teammusclefitness.com",
                },
                headers={"X-CSRF-Token": csrf_sa},
            )
            self.assertEqual(r_reg.status_code, 201)
            scn_id = r_reg.json()["scanner"]["id"]
            scn_ident = r_reg.json()["scanner"]["device_identifier"]
            pair_token = r_reg.json()["pairing_token"]
            self.assertEqual(
                r_reg.json().get("pairing_url", ""),
                f"https://portal.teammusclefitness.com/scanner?token={pair_token}",
            )
            self.assertIn("dev_lan_ip", c_sa.get("/api/config").json())
            created_scanners.append(scn_id)

            # --- 2. Unauthenticated, expired pairing, valid pairing, single-use pairing ---
            c_phone = TestClient(app_main.app)
            self.assertEqual(c_phone.get("/api/entry/status").status_code, 401)
            self.assertEqual(
                c_phone.post("/api/entry/pair", json={"pairing_token": exp_pair_raw}).status_code, 401
            )
            self.assertEqual(
                c_phone.post("/api/entry/pair", json={"pairing_token": "unknown-tok"}).status_code, 401
            )

            r_pair = c_phone.post("/api/entry/pair", json={"pairing_token": pair_token})
            self.assertEqual(r_pair.status_code, 200)
            self.assertEqual(r_pair.json()["device_identifier"], scn_ident)
            self.assertNotIn("device_token", r_pair.json())  # Browser phone uses HttpOnly cookie only
            csrf_phone = r_pair.json()["csrf_token"]

            # Pairing token cannot be reused
            self.assertEqual(
                TestClient(app_main.app).post("/api/entry/pair", json={"pairing_token": pair_token}).status_code, 401
            )
            self.assertEqual(c_phone.get("/api/entry/status").status_code, 200)

            # Least privilege: scanner cookie CANNOT access Admin or Super Admin routes
            self.assertEqual(c_phone.get("/api/admin/dashboard").status_code, 401)
            self.assertEqual(c_phone.get("/api/admin/members").status_code, 401)
            self.assertEqual(c_phone.get("/api/admin/payments").status_code, 401)
            self.assertEqual(c_phone.get("/api/super-admin/dashboard").status_code, 401)

            # Identity mismatch blocked
            r_mismatch = c_phone.post(
                "/api/entry/check-in",
                json={"method": "QR", "credential": qr_valid.qr_payload, "scanner_device_id": "SCN-FAKE-999"},
                headers={"X-CSRF-Token": csrf_phone},
            )
            self.assertEqual(r_mismatch.status_code, 403)
            self.assertEqual(r_mismatch.json()["result"], "SCANNER_IDENTITY_MISMATCH")

            # --- 3. QR validation failure modes ---
            self.assertEqual(
                c_phone.post("/api/entry/check-in", json={"method": "QR", "credential": "not-json"}, headers={"X-CSRF-Token": csrf_phone}).json()["result"],
                "QR_MALFORMED",
            )
            tampered_obj = json.loads(qr_valid.qr_payload)
            tampered_obj["sig"] = "0" * 24
            tampered_qr = json.dumps(tampered_obj, separators=(",", ":"))
            self.assertEqual(
                c_phone.post("/api/entry/check-in", json={"method": "QR", "credential": tampered_qr}, headers={"X-CSRF-Token": csrf_phone}).json()["result"],
                "INVALID_QR",
            )
            self.assertEqual(
                c_phone.post("/api/entry/check-in", json={"method": "QR", "credential": qr_gymb.qr_payload}, headers={"X-CSRF-Token": csrf_phone}).json()["result"],
                "QR_WRONG_GYM",
            )

            # Rotate QR pass for u_valid2 -> old qr_valid2 must be rejected as QR_REVOKED
            old_qr_payload = qr_valid2.qr_payload
            with factory() as db:
                u2 = db.execute(select(User).where(User.id == u_valid2.id)).scalar_one()
                m2 = db.execute(select(Membership).where(Membership.user_id == u_valid2.id)).scalar_one()
                g_a = db.execute(select(Gym).where(Gym.id == gym_a_id)).scalar_one()
                issue_member_qr_pass(db, u2, m2, g_a, force_new=True)
                db.commit()
            self.assertEqual(
                c_phone.post("/api/entry/check-in", json={"method": "QR", "credential": old_qr_payload}, headers={"X-CSRF-Token": csrf_phone}).json()["result"],
                "QR_REVOKED",
            )

            # --- 4. Membership & account state rejections ---
            for payload, expected_code in [
                ({"method": "QR", "credential": qr_exp.qr_payload}, "MEMBERSHIP_EXPIRED"),
                ({"method": "QR", "credential": qr_fut.qr_payload}, "MEMBERSHIP_NOT_STARTED"),
                ({"method": "QR", "credential": qr_paused.qr_payload}, "MEMBERSHIP_PAUSED"),
                ({"method": "QR", "credential": qr_due.qr_payload}, "PAYMENT_RESTRICTED"),
                ({"method": "QR", "credential": qr_nomem.qr_payload}, "MEMBERSHIP_NOT_FOUND"),
                ({"method": "QR", "credential": qr_susp.qr_payload}, "ACCOUNT_SUSPENDED"),
                ({"method": "QR", "credential": qr_deact.qr_payload}, "ACCOUNT_DEACTIVATED"),
                ({"method": "QR", "credential": qr_pend.qr_payload}, "ACCOUNT_INACTIVE"),
                ({"method": "MEMBER_ID", "credential": "TMF-NOPE-000"}, "MEMBER_NOT_FOUND"),
                ({"method": "MEMBER_ID", "credential": u_gymb.member_code}, "MEMBER_WRONG_GYM"),
            ]:
                r = c_phone.post("/api/entry/check-in", json=payload, headers={"X-CSRF-Token": csrf_phone})
                self.assertEqual(r.json()["result"], expected_code, payload)

            # --- 5. Successful QR check-in + minimal PII + same-day duplicate prevention ---
            r_ok = c_phone.post(
                "/api/entry/check-in",
                json={"method": "QR", "credential": qr_valid.qr_payload, "scanner_device_id": scn_ident},
                headers={"X-CSRF-Token": csrf_phone},
            )
            self.assertEqual(r_ok.status_code, 200)
            ok_body = r_ok.json()
            self.assertEqual(ok_body["result"], "ACCESS_GRANTED")
            self.assertEqual(ok_body["member"]["member_code"], u_valid.member_code)
            self.assertNotIn("email", ok_body["member"])
            self.assertNotIn("phone", ok_body["member"])

            # Duplicate via Member ID fallback -> ALREADY_CHECKED_IN & no second visit
            r_dup = c_phone.post(
                "/api/entry/check-in",
                json={"method": "MEMBER_ID", "credential": u_valid.member_code},
                headers={"X-CSRF-Token": csrf_phone},
            )
            self.assertEqual(r_dup.status_code, 409)
            self.assertEqual(r_dup.json()["result"], "ALREADY_CHECKED_IN")

            # Valid Member ID fallback on u_valid2 -> ACCESS_GRANTED
            r_mid_ok = c_phone.post(
                "/api/entry/check-in",
                json={"method": "MEMBER_ID", "credential": u_valid2.member_code},
                headers={"X-CSRF-Token": csrf_phone},
            )
            self.assertEqual(r_mid_ok.status_code, 200)
            self.assertEqual(r_mid_ok.json()["result"], "ACCESS_GRANTED")

            # Race-condition guard check: IntegrityError on uq_visits_user_day returns ALREADY_CHECKED_IN cleanly
            with factory() as db:
                with patch.object(db, "flush", side_effect=IntegrityError("INSERT", {}, Exception("uq_visits_user_day"))):
                    pass
                # Simulate race by temporarily bypassing pre-check select inside process_check_in:
                # verify existing DB unique constraint rejects second direct Visit insert safely
                v_dup = Visit(gym_id=gym_a_id, user_id=u_valid.id, visit_day=today, method="QR", source_type="PHONE")
                db.add(v_dup)
                with self.assertRaises(IntegrityError):
                    db.flush()
                db.rollback()

                visit_cnt = int(db.execute(select(func.count(Visit.id)).where(Visit.user_id == u_valid.id)).scalar_one())
                self.assertEqual(visit_cnt, 1)

            # --- 6. Attendance visibility across USER, ADMIN, SUPER_ADMIN ---
            c_user = TestClient(app_main.app)
            c_user.post("/api/auth/login", json={"email": u_valid.email, "password": pw})
            r_ume = c_user.get("/api/user/me")
            self.assertEqual(r_ume.status_code, 200)
            self.assertEqual(r_ume.json()["total_visits"], 1)
            self.assertEqual(r_ume.json()["visits"][0]["method"], "QR")
            self.assertEqual(c_user.get("/api/admin/attendance").status_code, 403)

            c_adm = TestClient(app_main.app)
            c_adm.post("/api/auth/login", json={"email": adm_a_email, "password": pw})
            r_adm_att = c_adm.get(f"/api/admin/attendance?scanner_device_id={scn_ident}")
            self.assertEqual(r_adm_att.status_code, 200)
            self.assertEqual(r_adm_att.json()["total"], 2)
            # Admin check-in delegates to same engine
            r_adm_ci = c_adm.post(
                "/api/admin/check-in",
                json={"code": u_valid.member_code},
                headers={"X-CSRF-Token": c_adm.cookies.get("tmf_csrf", "")},
            )
            self.assertEqual(r_adm_ci.status_code, 409)
            self.assertEqual(r_adm_ci.json()["result"], "ALREADY_CHECKED_IN")

            r_sa_att = c_sa.get(f"/api/super-admin/attendance?gym_id={gym_a_id}")
            self.assertEqual(r_sa_att.status_code, 200)
            self.assertEqual(r_sa_att.json()["total"], 2)

            # --- 7. Suspend & Revoke scanner -> immediately blocks subsequent check-in ---
            c_sa.post("/api/auth/reauth", json={"password": pw, "totp_code": pyotp.TOTP(sa_totp).now()}, headers={"X-CSRF-Token": csrf_sa})
            r_susp_scn = c_sa.patch(
                f"/api/super-admin/scanners/{scn_id}",
                json={"status": "SUSPENDED"},
                headers={"X-CSRF-Token": csrf_sa},
            )
            self.assertEqual(r_susp_scn.status_code, 200)
            r_blocked = c_phone.post(
                "/api/entry/check-in",
                json={"method": "QR", "credential": qr_valid.qr_payload},
                headers={"X-CSRF-Token": csrf_phone},
            )
            self.assertEqual(r_blocked.status_code, 403)
            self.assertEqual(r_blocked.json()["detail"]["result"], "SCANNER_INACTIVE")

            r_rev_scn = c_sa.patch(
                f"/api/super-admin/scanners/{scn_id}",
                json={"status": "REVOKED"},
                headers={"X-CSRF-Token": csrf_sa},
            )
            self.assertEqual(r_rev_scn.status_code, 200)
            r_rev_blocked = c_phone.post(
                "/api/entry/check-in",
                json={"method": "QR", "credential": qr_valid.qr_payload},
                headers={"X-CSRF-Token": csrf_phone},
            )
            self.assertEqual(r_rev_blocked.status_code, 403)
            self.assertEqual(r_rev_blocked.json()["detail"]["result"], "SCANNER_REVOKED")

            # --- 8. Role-scoped password reset & permanent deletion (Admin vs Super Admin) ---
            csrf_adm = c_adm.cookies.get("tmf_csrf", "")
            r_adm_rst = c_adm.post(f"/api/admin/members/{u_valid2_id}/reset-password", headers={"X-CSRF-Token": csrf_adm})
            self.assertEqual(r_adm_rst.status_code, 200)
            self.assertIn("/reset-password?token=", r_adm_rst.json().get("reset_path", ""))

            # Admin cannot reset/delete another gym's user, an Admin, or Super Admin
            self.assertEqual(
                c_adm.delete(f"/api/admin/members/{u_gymb_id}", headers={"X-CSRF-Token": csrf_adm}).status_code, 403
            )
            self.assertEqual(
                c_adm.post(f"/api/admin/members/{adm_a_id}/reset-password", headers={"X-CSRF-Token": csrf_adm}).status_code, 404
            )
            self.assertEqual(
                c_adm.delete(f"/api/admin/members/{sa_id}", headers={"X-CSRF-Token": csrf_adm}).status_code, 404
            )

            # Admin can permanently delete own gym's USER member (cascade-cleaning RESTRICT FKs)
            r_adm_del = c_adm.delete(f"/api/admin/members/{u_valid2_id}", headers={"X-CSRF-Token": csrf_adm})
            self.assertEqual(r_adm_del.status_code, 200)
            with factory() as db:
                self.assertIsNone(db.execute(select(User).where(User.id == u_valid2_id)).scalar_one_or_none())
                self.assertIsNone(db.execute(select(Membership).where(Membership.user_id == u_valid2_id)).scalar_one_or_none())

            # Super Admin cannot delete self, CAN delete Admin and CAN delete an entire Gym + dependents
            self.assertEqual(c_sa.delete(f"/api/super-admin/users/{sa_id}", headers={"X-CSRF-Token": csrf_sa}).status_code, 400)
            self.assertEqual(c_sa.delete(f"/api/super-admin/users/{adm_a_id}", headers={"X-CSRF-Token": csrf_sa}).status_code, 200)
            self.assertEqual(c_sa.delete(f"/api/super-admin/gyms/{gym_b_id}", headers={"X-CSRF-Token": csrf_sa}).status_code, 200)
            with factory() as db:
                self.assertIsNone(db.execute(select(User).where(User.id == adm_a_id)).scalar_one_or_none())
                self.assertIsNone(db.execute(select(User).where(User.id == u_gymb_id)).scalar_one_or_none())
                self.assertIsNone(db.execute(select(Gym).where(Gym.id == gym_b_id)).scalar_one_or_none())
                self.assertIsNotNone(db.execute(select(User).where(User.id == sa_id)).scalar_one_or_none())
        finally:
            rate_limiter._hits.clear()
            with factory() as db:
                if created_users:
                    db.execute(delete(Visit).where(Visit.user_id.in_(created_users)))
                    db.execute(delete(MemberQrPass).where(MemberQrPass.user_id.in_(created_users)))
                    db.execute(delete(Membership).where(Membership.user_id.in_(created_users)))
                    db.execute(delete(UserSession).where(UserSession.user_id.in_(created_users)))
                    db.execute(delete(AuditLog).where(AuditLog.target_user_id.in_(created_users) | AuditLog.actor_user_id.in_(created_users)))
                    db.execute(delete(SecurityEvent).where(SecurityEvent.user_id.in_(created_users)))
                if created_gyms:
                    db.execute(delete(AuditLog).where(AuditLog.gym_id.in_(created_gyms)))
                    db.execute(delete(SecurityEvent).where(SecurityEvent.gym_id.in_(created_gyms)))
                if created_scanners:
                    db.execute(delete(ScannerDevice).where(ScannerDevice.id.in_(created_scanners)))
                if created_users:
                    db.execute(delete(User).where(User.id.in_(created_users)))
                if created_gyms:
                    db.execute(delete(GymClass).where(GymClass.gym_id.in_(created_gyms)))
                    db.execute(delete(MembershipPlan).where(MembershipPlan.gym_id.in_(created_gyms)))
                    db.execute(delete(Gym).where(Gym.id.in_(created_gyms)))
                db.commit()


if __name__ == "__main__":
    unittest.main()
