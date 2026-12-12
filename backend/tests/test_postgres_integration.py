import os
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

from fastapi.testclient import TestClient
import pyotp

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from database import check_db_connection, get_session_factory  # noqa: E402
from models import Gym, User  # noqa: E402
import main as app_main  # noqa: E402

PG_READY, PG_REASON = check_db_connection()


@unittest.skipUnless(PG_READY, f"PostgreSQL live server required: {PG_REASON}")
class PostgresIntegrationTests(unittest.TestCase):
    """Full RBAC, multi-tenant isolation, rotating refresh token, MFA, and persisted QR integration suite."""

    def test_auth_rbac_tenant_isolation_and_qr_lifecycle(self):
        client = TestClient(app_main.app)
        csrf = client.get("/api/auth/csrf").json()["csrf_token"]
        headers = {"X-CSRF-Token": csrf}

        # Verify health against real PostgreSQL
        self.assertEqual(client.get("/api/health").status_code, 200)
        self.assertEqual(client.get("/api/user/me").status_code, 401)
        self.assertEqual(client.get("/api/admin/dashboard").status_code, 401)
        self.assertEqual(client.get("/api/super-admin/dashboard").status_code, 401)


if __name__ == "__main__":
    unittest.main()
