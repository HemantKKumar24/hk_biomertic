import http.cookiejar
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from datetime import date, timedelta
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
ROOT_DIR = BACKEND_DIR.parent
REAL_DB = ROOT_DIR / "gym.sqlite3"


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


class ApiClient:
    def __init__(self, base_url: str):
        self.base_url = base_url
        self.jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))

    def request(self, method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
        data = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {"Accept": "application/json"}
        if data is not None:
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(f"{self.base_url}{path}", data=data, headers=headers, method=method)
        try:
            with self.opener.open(req, timeout=10) as resp:
                raw = resp.read().decode("utf-8")
                return resp.status, json.loads(raw) if raw else {}
        except urllib.error.HTTPError as err:
            raw = err.read().decode("utf-8")
            return err.code, json.loads(raw) if raw else {}


class PortalWorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp_dir = Path(tempfile.mkdtemp(prefix="tmf_test_"))
        cls.test_db = cls.tmp_dir / "test_gym.sqlite3"
        if REAL_DB.exists():
            shutil.copy2(REAL_DB, cls.test_db)

        cls.port = free_port()
        cls.base_url = f"http://127.0.0.1:{cls.port}"
        env = os.environ.copy()
        env["GYM_DB_PATH"] = str(cls.test_db)
        env["GYM_OWNER_PASSWORD"] = "test-owner-pass-123"

        subprocess.run(
            [sys.executable, str(BACKEND_DIR / "app.py"), "--db", str(cls.test_db), "--reset-owner-password"],
            env=env,
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        cls.server = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", str(cls.port)],
            cwd=str(BACKEND_DIR),
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        client = ApiClient(cls.base_url)
        for _ in range(40):
            try:
                status, payload = client.request("GET", "/api/health")
                if status == 200 and payload.get("status") == "ok":
                    return
            except Exception:
                time.sleep(0.2)
        raise RuntimeError("Test FastAPI server failed to start")

    @classmethod
    def tearDownClass(cls):
        if cls.server and cls.server.poll() is None:
            cls.server.terminate()
            cls.server.wait(timeout=5)
        shutil.rmtree(cls.tmp_dir, ignore_errors=True)

    def test_end_to_end_portal_workflows(self):
        pub = ApiClient(self.base_url)
        owner = ApiClient(self.base_url)
        staff = ApiClient(self.base_url)
        member = ApiClient(self.base_url)

        # 1. Public read-only endpoints expose only non-PII plans & classes
        st, plans_res = pub.request("GET", "/api/plans")
        self.assertEqual(st, 200)
        slugs = {p["slug"] for p in plans_res["plans"]}
        self.assertTrue({"basic", "silver", "gold", "platinum"}.issubset(slugs))

        st, cls_res = pub.request("GET", "/api/classes")
        self.assertEqual(st, 200)
        self.assertGreaterEqual(len(cls_res["classes"]), 4)

        # 2. Owner logs into /api/dev/login and creates a front-desk admin
        st, _ = owner.request("POST", "/api/dev/login", {"username": "owner", "password": "test-owner-pass-123"})
        self.assertEqual(st, 200)
        st, _ = owner.request("POST", "/api/dev/team", {"action": "create", "username": "desk1", "password": "desk-password-123"})
        self.assertEqual(st, 200)

        # 3. Regular admin cannot access owner /api/dev/* endpoints
        st, _ = staff.request("POST", "/api/dev/login", {"username": "desk1", "password": "desk-password-123"})
        self.assertEqual(st, 401)
        st, _ = staff.request("GET", "/api/dev/revenue")
        self.assertEqual(st, 404)

        # Admin logs into /api/staff/login
        st, staff_login = staff.request("POST", "/api/staff/login", {"username": "desk1", "password": "desk-password-123"})
        self.assertEqual(st, 200)
        self.assertEqual(staff_login["username"], "desk1")

        # Existing DB record preserved
        st, desk_init = staff.request("GET", "/api/staff/desk")
        self.assertEqual(st, 200)
        if REAL_DB.exists():
            self.assertTrue(any(m["code"] == "HK02" for m in desk_init["members"]))

        # 4. Walk-in registration with plan assignment + initial payment
        today = date.today()
        exp1 = (today + timedelta(days=30)).isoformat()
        exp_soon = (today + timedelta(days=4)).isoformat()
        st, walkin = staff.request(
            "POST",
            "/api/staff/members/walk-in",
            {
                "code": "TMF-801",
                "name": "Walkin Athlete",
                "email": "walkin801@example.com",
                "phone": "9844455566",
                "plan_slug": "silver",
                "start_date": today.isoformat(),
                "expires": exp_soon,
                "payment_due": exp_soon,
                "issue_access_key": True,
                "payment_amount": 2999,
                "payment_method": "UPI",
                "payment_status": "confirmed",
                "payment_reference": "UTR-801-INIT",
                "idempotency_key": "idem-walkin-801",
            },
        )
        self.assertEqual(st, 201, walkin)
        self.assertEqual(walkin["purchased_price"], 2999.0)
        member_key = walkin["key"]
        self.assertTrue(member_key)

        # 5. Updating plan price preserves existing member's purchased_price snapshot
        silver = next(p for p in plans_res["plans"] if p["slug"] == "silver")
        st, upd_plan = staff.request(
            "PUT",
            "/api/staff/plans/silver",
            {
                "slug": "silver",
                "name": "Silver",
                "description": silver["description"],
                "price": 3499,
                "billing_period": "monthly",
                "duration_days": 30,
                "benefits": silver["benefits"],
                "popular": True,
                "available": True,
                "sort_order": 2,
            },
        )
        self.assertEqual(st, 200, upd_plan)
        st, m_details = staff.request("GET", "/api/staff/members/TMF-801")
        self.assertEqual(st, 200)
        self.assertEqual(m_details["purchased_price"], 2999.0)

        # 6. Duplicate payment reference & idempotency blocked; renewal + pending payment + confirm
        st, dup_ref = staff.request(
            "POST",
            "/api/staff/payments",
            {
                "code": "TMF-801",
                "amount": 2999,
                "method": "UPI",
                "status": "confirmed",
                "reference": "UTR-801-INIT",
                "kind": "renewal",
                "new_expires": exp1,
            },
        )
        self.assertEqual(st, 409)

        # Duplicate renewal with <= current expiry blocked
        st, dup_ren = staff.request(
            "POST",
            "/api/staff/payments",
            {
                "code": "TMF-801",
                "amount": 3499,
                "method": "Card",
                "status": "confirmed",
                "reference": "CARD-DUP-EXP",
                "kind": "renewal",
                "new_expires": exp_soon,
            },
        )
        self.assertEqual(st, 409)

        # Valid renewal payment
        exp_renewed = (today + timedelta(days=60)).isoformat()
        st, ren_ok = staff.request(
            "POST",
            "/api/staff/payments",
            {
                "code": "TMF-801",
                "amount": 3499,
                "method": "Card",
                "status": "confirmed",
                "reference": "CARD-801-REN",
                "idempotency_key": "idem-ren-801",
                "kind": "renewal",
                "plan_slug": "silver",
                "new_expires": exp_renewed,
                "new_payment_due": exp_renewed,
                "note": "Monthly renewal",
            },
        )
        self.assertEqual(st, 200, ren_ok)

        # Pending payment recorded
        st, pend_ok = staff.request(
            "POST",
            "/api/staff/payments",
            {
                "code": "TMF-801",
                "amount": 500,
                "method": "Cash",
                "status": "pending",
                "reference": "CASH-PEND-801",
                "kind": "other",
                "note": "PT add-on",
            },
        )
        self.assertEqual(st, 200, pend_ok)

        # 7. Owner revenue report & refund verification
        st, rev = owner.request("GET", f"/api/dev/revenue?from_date={today.isoformat()}&to_date={today.isoformat()}")
        self.assertEqual(st, 200, rev)
        self.assertEqual(rev["summary"]["confirmed_gross"], 6498.0)
        self.assertEqual(rev["summary"]["pending_amount"], 500.0)
        self.assertEqual(rev["summary"]["net_collected"], 6498.0)

        ren_payment = next(p for p in rev["payments"] if p["reference"] == "CARD-801-REN")
        st, ref_res = owner.request(
            "POST",
            f"/api/dev/payments/{ren_payment['id']}/refund",
            {"refund_amount": 499, "reason": "Loyalty adjustment"},
        )
        self.assertEqual(st, 200, ref_res)
        # Double refund blocked
        st, ref_dup = owner.request("POST", f"/api/dev/payments/{ren_payment['id']}/refund", {"reason": "Retry"})
        self.assertEqual(st, 409)

        st, rev2 = owner.request("GET", f"/api/dev/revenue?from_date={today.isoformat()}&to_date={today.isoformat()}")
        self.assertEqual(rev2["summary"]["refunded_total"], 499.0)
        self.assertEqual(rev2["summary"]["net_collected"], 5999.0)

        # 8. In-app announcements, reminders & attendance check-in
        st, ann = staff.request(
            "POST",
            "/api/staff/announcements",
            {"title": "Sunday Mobility", "body": "Extra mobility session at 9 AM.", "audience": "all"},
        )
        self.assertEqual(st, 201, ann)

        st, rem1 = staff.request("POST", "/api/staff/reminders/send", {"code": "TMF-801"})
        self.assertEqual(st, 200)
        self.assertEqual(rem1["sent_count"], 1)
        st, rem2 = staff.request("POST", "/api/staff/reminders/send", {"code": "TMF-801"})
        self.assertEqual(rem2["sent_count"], 0)
        self.assertEqual(rem2["skipped_count"], 1)

        st, ci1 = staff.request("POST", "/api/staff/check-in", {"code": "TMF-801"})
        self.assertEqual(st, 200)
        st, ci2 = staff.request("POST", "/api/staff/check-in", {"code": "TMF-801"})
        self.assertEqual(st, 409)

        # 9. Member login, own data isolation, message read & class booking capacity enforcement
        st, _ = member.request("POST", "/api/member/login", {"identifier": "TMF-801", "key": member_key})
        self.assertEqual(st, 200)
        st, me = member.request("GET", "/api/member/me")
        self.assertEqual(st, 200)
        self.assertEqual(me["code"], "TMF-801")
        self.assertEqual(me["start_date"], today.isoformat())
        self.assertEqual(me["expires"], exp_renewed)
        self.assertEqual(len(me["payments"]), 3)
        self.assertEqual(me["unread_messages_count"], 1)
        self.assertGreaterEqual(len(me["announcements"]), 1)

        # Member cannot access staff or owner endpoints
        st, _ = member.request("GET", "/api/staff/desk")
        self.assertEqual(st, 401)
        st, _ = member.request("GET", "/api/dev/revenue")
        self.assertEqual(st, 404)

        # Mark message read
        msg_id = me["messages"][0]["id"]
        st, _ = member.request("POST", f"/api/member/messages/{msg_id}/read")
        self.assertEqual(st, 200)

        # Create a 1-capacity class and verify duplicate booking & capacity enforcement
        st, _ = staff.request(
            "POST",
            "/api/staff/classes",
            {
                "title": "1-Spot Test Clinic",
                "coach": "Coach Rahemathkhan",
                "day_of_week": "Friday",
                "start_time": "17:00",
                "duration_min": 45,
                "capacity": 1,
                "level": "All levels",
            },
        )
        self.assertEqual(st, 200)
        st, classes_after = pub.request("GET", f"/api/classes?session_date={exp1}")
        clinic = next(c for c in classes_after["classes"] if c["title"] == "1-Spot Test Clinic")

        st, _ = member.request("POST", "/api/member/bookings", {"class_id": clinic["id"], "session_date": exp1})
        self.assertEqual(st, 201)
        st, dup_book = member.request("POST", "/api/member/bookings", {"class_id": clinic["id"], "session_date": exp1})
        self.assertEqual(dup_book.get("message"), "You have already booked this session.")
        self.assertEqual(st, 409)

        # Second member blocked by capacity=1
        st, w2 = staff.request(
            "POST",
            "/api/staff/members/walk-in",
            {
                "code": "TMF-802",
                "name": "Second Member",
                "email": "second802@example.com",
                "phone": "9844455577",
                "plan_slug": "basic",
                "issue_access_key": True,
            },
        )
        self.assertEqual(st, 201)
        member2 = ApiClient(self.base_url)
        st, _ = member2.request("POST", "/api/member/login", {"identifier": "TMF-802", "key": w2["key"]})
        self.assertEqual(st, 200)
        st, cap_err = member2.request("POST", "/api/member/bookings", {"class_id": clinic["id"], "session_date": exp1})
        self.assertEqual(st, 409)
        self.assertEqual(cap_err.get("message"), "This session is full.")

        # Verify member QR pass contains signed full details & staff QR lookup returns complete dossier
        st, me_with_qr = member.request("GET", "/api/member/me")
        self.assertEqual(st, 200)
        qr_raw = me_with_qr.get("qr_payload", "")
        self.assertTrue(qr_raw.startswith("{"))
        qr_json = json.loads(qr_raw)
        self.assertEqual(qr_json["code"], "TMF-801")
        self.assertEqual(qr_json["name"], "Walkin Athlete")
        self.assertEqual(qr_json["plan"], "Silver")
        self.assertTrue(qr_json["sig"])

        st, dossier = staff.request("POST", "/api/staff/qr/scan", {"payload": qr_raw, "auto_check_in": False})
        self.assertEqual(st, 200)
        self.assertTrue(dossier["access"]["granted"])
        self.assertIs(dossier["access"]["signature_valid"], True)
        self.assertEqual(dossier["profile"]["code"], "TMF-801")
        self.assertEqual(dossier["profile"]["email"], "walkin801@example.com")
        self.assertGreaterEqual(len(dossier["payments"]), 2)
        self.assertGreaterEqual(len(dossier["bookings"]), 1)
        self.assertGreaterEqual(len(dossier["messages"]), 1)

        # Verify tampered QR payload is rejected
        tampered = dict(qr_json)
        tampered["exp"] = "2099-12-31"
        st, bad_qr = staff.request("POST", "/api/staff/qr/scan", {"payload": json.dumps(tampered)})
        self.assertEqual(st, 403)
        self.assertIs(bad_qr["access"]["signature_valid"], False)

        # Verify auto_check_in=True via QR scan checks in TMF-802 cleanly
        st, m2_me = member2.request("GET", "/api/member/me")
        self.assertEqual(st, 200)
        st, m2_dossier = staff.request(
            "POST",
            "/api/staff/qr/scan",
            {"payload": m2_me["qr_payload"], "auto_check_in": True},
        )
        self.assertEqual(st, 200)
        self.assertTrue(m2_dossier["access"]["auto_checked_in"])
        self.assertTrue(m2_dossier["access"]["checked_in_today"])


if __name__ == "__main__":
    unittest.main()
