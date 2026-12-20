import os
import sys
import unittest
from datetime import timedelta
from pathlib import Path

from unittest.mock import patch
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import HTTPException
from fastapi.testclient import TestClient
import jwt
import pyotp

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

# Generate ephemeral test keys in memory (never hardcoded secrets)
_priv_obj = rsa.generate_private_key(public_exponent=65537, key_size=2048)
_TEST_PRIV_PEM = _priv_obj.private_bytes(
    encoding=serialization.Encoding.PEM,
    format=serialization.PrivateFormat.PKCS8,
    encryption_algorithm=serialization.NoEncryption(),
).decode("utf-8")
_TEST_PUB_PEM = _priv_obj.public_key().public_bytes(
    encoding=serialization.Encoding.PEM,
    format=serialization.PublicFormat.SubjectPublicKeyInfo,
).decode("utf-8")
_TEST_FERNET = Fernet.generate_key().decode("utf-8")

os.environ["APP_ENV"] = "development"
os.environ["DATABASE_URL"] = "postgresql://postgres:test@127.0.0.1:59999/gym_management_nonexistent?connect_timeout=2"
os.environ["JWT_ALGORITHM"] = "RS256"
os.environ["JWT_PRIVATE_KEY"] = _TEST_PRIV_PEM
os.environ["JWT_PUBLIC_KEY"] = _TEST_PUB_PEM
os.environ["MFA_ENCRYPTION_KEY"] = _TEST_FERNET

from audit import _sanitize_dict  # noqa: E402
from config import ConfigurationError, get_settings, normalize_postgres_url  # noqa: E402
from database import check_db_connection, reset_engine_cache  # noqa: E402
from deps import assert_same_gym  # noqa: E402
from email_service import ResendProvider, render_email_template, send_templated_email  # noqa: E402
import main as app_main  # noqa: E402
from models import Base, Gym, User  # noqa: E402
from security import (  # noqa: E402
    create_access_jwt,
    decode_access_jwt,
    decrypt_mfa_secret,
    encrypt_mfa_secret,
    generate_totp_secret,
    hash_password,
    rate_limiter,
    validate_password_strength,
    verify_password,
    verify_totp_code,
)


class EnterpriseSecurityUnitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        get_settings.cache_clear()
        reset_engine_cache()
        cls.client = TestClient(app_main.app, raise_server_exceptions=False)

    def test_postgres_required_and_sqlite_rejected(self):
        with self.assertRaises(ConfigurationError):
            normalize_postgres_url("sqlite:///./gym.sqlite3")
        with self.assertRaises(ConfigurationError):
            normalize_postgres_url("")
        normalized = normalize_postgres_url("postgresql://postgres:pass@localhost:5432/gym_management")
        self.assertTrue(normalized.startswith("postgresql+psycopg://"))

        ok, detail = check_db_connection()
        self.assertFalse(ok)
        self.assertIn("PostgreSQL", detail)

        resp = self.client.get("/api/health")
        self.assertEqual(resp.status_code, 503)
        self.assertEqual(resp.json()["status"], "error")

    def test_argon2id_and_password_policy(self):
        self.assertIsNotNone(validate_password_strength("short1A"))
        self.assertIsNotNone(validate_password_strength("alllowercase1234"))
        self.assertIsNone(validate_password_strength("StrongPass1234!"))

        hashed = hash_password("StrongPass1234!")
        self.assertTrue(hashed.startswith("$argon2id$"))
        self.assertTrue(verify_password("StrongPass1234!", hashed))
        self.assertFalse(verify_password("WrongPass1234!", hashed))
        self.assertFalse(verify_password("StrongPass1234!", None))

    def test_rs256_jwt_minimal_claims_and_expiry(self):
        token = create_access_jwt(42, "ADMIN", "jti-abc-123")
        claims = decode_access_jwt(token)
        self.assertEqual(set(claims.keys()), {"sub", "jti", "role", "iat", "exp", "iss", "aud"})
        self.assertEqual(claims["sub"], "42")
        self.assertEqual(claims["role"], "ADMIN")

        expired = create_access_jwt(42, "USER", "jti-exp", expires_delta=timedelta(seconds=-10))
        with self.assertRaises(jwt.ExpiredSignatureError):
            decode_access_jwt(expired)

    def test_totp_mfa_and_fernet_encryption(self):
        secret = generate_totp_secret()
        encrypted = encrypt_mfa_secret(secret)
        self.assertNotEqual(secret, encrypted)
        self.assertEqual(decrypt_mfa_secret(encrypted), secret)

        code = pyotp.TOTP(secret).now()
        self.assertTrue(verify_totp_code(secret, code))
        self.assertFalse(verify_totp_code(secret, "000000"))

    def test_all_nine_email_templates_and_audit_redaction(self):
        templates = [
            "account_requested",
            "account_approved",
            "password_setup",
            "password_reset",
            "invitation",
            "account_suspended",
            "account_deactivated",
            "account_reactivated",
            "email_verification",
        ]
        for tpl in templates:
            subject, html_body, text_body = render_email_template(
                tpl,
                {
                    "app_name": "Gym Management",
                    "full_name": "Test <User>",
                    "requester_email": "req@example.com",
                    "requested_role": "USER",
                    "role": "ADMIN",
                    "gym_name": "Main Gym",
                    "expiry_minutes": "30",
                    "reason": "Policy check",
                    "action_url": "https://portal.example.com/set-password?token=abc",
                },
            )
            self.assertTrue(subject)
            self.assertIn("&lt;User&gt;", html_body)
            self.assertTrue(text_body)

        sanitized = _sanitize_dict({"password": "123", "token_hash": "xyz", "refresh_token": "abc", "gym_id": 1})
        self.assertIn("[REDACTED]", sanitized)
        self.assertNotIn("123", sanitized)
        self.assertNotIn("abc", sanitized)

    def test_resend_provider_from_and_reply_to_payload(self):
        captured: dict[str, object] = {}

        class FakeResp:
            status_code = 200

        def fake_post(url, *, headers=None, json=None, timeout=15):
            captured["url"] = url
            captured["headers"] = headers
            captured["json"] = json
            return FakeResp()

        with (
            patch.dict(
                os.environ,
                {
                    "EMAIL_PROVIDER": "resend",
                    "EMAIL_FROM": "notifications@teammusclefitness.com",
                    "EMAIL_FROM_NAME": "TMF Gym Management",
                    "EMAIL_REPLY_TO": "interviewacc2400@gmail.com",
                    "RESEND_API_KEY": "re_test_key_placeholder",
                },
            ),
            patch("email_service.httpx.post", side_effect=fake_post),
        ):
            get_settings.cache_clear()
            gym_tmf = Gym(id=1, slug="team-muscle-fitness", name="Team Muscle Fitness", contact_email="interviewacc2400@gmail.com")
            ok = send_templated_email(
                "member@example.com",
                "account_approved",
                {"app_name": gym_tmf.name, "full_name": "Member", "action_url": "https://portal.teammusclefitness.com/set-password?token=t"},
                gym=gym_tmf,
            )
            self.assertTrue(ok)
            self.assertIsInstance(captured["json"], dict)
            self.assertEqual(captured["json"]["from"], "TMF Gym Management <notifications@teammusclefitness.com>")
            self.assertEqual(captured["json"]["reply_to"], "interviewacc2400@gmail.com")
            self.assertEqual(captured["json"]["to"], ["member@example.com"])

            gym_b = Gym(id=2, slug="iron-peak", name="Iron Peak", contact_email="ironpeak@example.com")
            send_templated_email(
                "gymb-member@example.com",
                "invitation",
                {"app_name": gym_b.name, "full_name": "Gym B Member", "role": "USER", "gym_name": gym_b.name, "action_url": "https://portal.teammusclefitness.com/set-password?token=t2"},
                gym=gym_b,
            )
            self.assertEqual(captured["json"]["reply_to"], "ironpeak@example.com")

            # Changing gym contact_email updates future email Reply-To automatically
            gym_b.contact_email = "desk-b@example.com"
            send_templated_email(
                "gymb-member@example.com",
                "password_reset",
                {"app_name": gym_b.name, "full_name": "Gym B Member", "expiry_minutes": "30", "action_url": "https://portal.teammusclefitness.com/reset-password?token=t3"},
                gym=gym_b,
            )
            self.assertEqual(captured["json"]["reply_to"], "desk-b@example.com")

            # Platform email uses explicit Super Admin reply_to
            send_templated_email(
                "hkoffice2402@gmail.com",
                "account_requested",
                {"app_name": "TMF", "full_name": "Req", "requester_email": "req@example.com", "requested_role": "ADMIN", "action_url": "https://portal.teammusclefitness.com/super-admin"},
                reply_to="hkoffice2402@gmail.com",
            )
            self.assertEqual(captured["json"]["reply_to"], "hkoffice2402@gmail.com")
        get_settings.cache_clear()

    def test_security_headers_csrf_and_unauthenticated_guards(self):
        r_health = self.client.get("/api/health")
        self.assertEqual(r_health.headers.get("x-content-type-options"), "nosniff")
        self.assertEqual(r_health.headers.get("x-frame-options"), "DENY")
        self.assertIn("frame-ancestors 'none'", r_health.headers.get("content-security-policy", ""))

        # Oversized body blocked with 413
        r_big = self.client.post("/api/auth/login", content=b"x" * (1_100_000))
        self.assertEqual(r_big.status_code, 413)

        # Unauthenticated role endpoints reject with 401
        for path in ("/api/user/me", "/api/admin/dashboard", "/api/super-admin/dashboard", "/api/auth/sessions"):
            r = self.client.get(path)
            self.assertEqual(r.status_code, 401, path)

        # CSRF enforced on cookie-mutating endpoints
        r_csrf = self.client.post("/api/auth/logout")
        self.assertEqual(r_csrf.status_code, 403)

    def test_cross_tenant_guard_rate_limiter_and_schema_metadata(self):
        class DummyDb:
            def __init__(self):
                self.items = []
                self.committed = False
            def add(self, obj):
                self.items.append(obj)
            def commit(self):
                self.committed = True

        dummy_db = DummyDb()
        admin_gym_1 = User(id=10, email="a1@gym.com", full_name="Admin 1", role="ADMIN", status="ACTIVE", gym_id=1)
        # Same gym allowed
        assert_same_gym(dummy_db, admin_gym_1, 1, resource_type="user", resource_id=99)
        # Different gym blocked with 403 and security event logged
        with self.assertRaises(HTTPException) as ctx:
            assert_same_gym(dummy_db, admin_gym_1, 2, resource_type="user", resource_id=99)
        self.assertEqual(ctx.exception.status_code, 403)
        self.assertTrue(dummy_db.committed)
        self.assertEqual(dummy_db.items[0].event_type, "CROSS_TENANT_ACCESS_ATTEMPT")

        # Rate limiter throttling & reset
        key = "unit:rate:test"
        rate_limiter.reset(key)
        self.assertTrue(rate_limiter.check(key, 2, 60))
        self.assertTrue(rate_limiter.check(key, 2, 60))
        self.assertFalse(rate_limiter.check(key, 2, 60))
        rate_limiter.reset(key)
        self.assertTrue(rate_limiter.check(key, 2, 60))

        # Verify all expected PostgreSQL ORM tables exist in Base.metadata
        expected_tables = {
            "gyms",
            "users",
            "membership_plans",
            "memberships",
            "member_qr_passes",
            "scanner_devices",
            "payments",
            "visits",
            "workout_logs",
            "gym_classes",
            "class_bookings",
            "announcements",
            "member_messages",
            "account_requests",
            "sessions",
            "one_time_tokens",
            "audit_logs",
            "security_events",
            "portal_settings",
        }
        self.assertTrue(expected_tables.issubset(set(Base.metadata.tables.keys())))


if __name__ == "__main__":
    unittest.main()
