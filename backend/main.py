import hmac
import json
import os
import re
import secrets
import sqlite3
import sys
import time
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Literal

from fastapi import Cookie, Depends, FastAPI, HTTPException, Query, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel

_BACKEND_DIR = str(Path(__file__).resolve().parent)
if _BACKEND_DIR not in sys.path:
    sys.path.insert(0, _BACKEND_DIR)

from db import (
    BILLING_PERIODS,
    CODE_PATTERN,
    EMAIL_PATTERN,
    ENQUIRY_STAGES,
    OWNER_MIN_LENGTH,
    PAYMENT_KINDS,
    PAYMENT_METHODS,
    PAYMENT_STATUSES,
    SLUG_PATTERN,
    SUPPORTED_MESSAGE_CHANNELS,
    USERNAME_PATTERN,
    WORKOUT_FEELINGS,
    attendance_series,
    build_member_qr_payload,
    check_in,
    compute_member_streak,
    digest,
    get_db_path,
    hash_staff_password,
    init_db,
    membership_block_reason,
    new_key_expiry,
    normalize_phone,
    open_db,
    parse_and_verify_qr_input,
    peak_hours_series,
    resolve_plan,
    revenue_series,
    rotate_member_key,
    save_member,
    serialize_plan,
    verify_staff_password,
)

GYM_NAME = os.environ.get("GYM_NAME", "TEAM MUSCLE FITNESS")
GYM_WHATSAPP_DEFAULT = os.environ.get("GYM_WHATSAPP", "917702553859")
PORTAL_PUBLIC_URL = os.environ.get("PORTAL_PUBLIC_URL", "https://portal.teammusclefitness.com")
MEMBER_COOKIE = "hk_member"
STAFF_COOKIE = "hk_staff"
DEV_COOKIE = "hk_dev"
COOKIE_DOMAIN = os.environ.get("COOKIE_DOMAIN") or None
SESSION_SECONDS = 8 * 60 * 60
RESET_SECONDS = 30 * 60
SECURE_COOKIES = os.environ.get("GYM_SECURE_COOKIES", "").lower() in {"1", "true", "yes"}
DUMMY_PASSWORD_HASH = hash_staff_password(secrets.token_urlsafe(24))


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db(get_db_path(), owner_password=os.environ.get("GYM_OWNER_PASSWORD"))
    yield


app = FastAPI(title=GYM_NAME, version="3.0.0", lifespan=lifespan)

cors_origins_raw = os.environ.get(
    "CORS_ORIGINS",
    "http://localhost:3000,http://127.0.0.1:3000,https://portal.teammusclefitness.com,https://www.teammusclefitness.com,https://teammusclefitness.com",
)
cors_origins = [origin.strip() for origin in cors_origins_raw.split(",") if origin.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class EnquiryPayload(BaseModel):
    name: str = ""
    email: str = ""
    phone: str = ""
    city: str = ""
    goal: str = ""


class EnquiryStagePayload(BaseModel):
    stage: Literal["new", "trial", "followup", "archived"]
    trial_date: str = ""
    notes: str = ""


class StaffLoginPayload(BaseModel):
    username: str = ""
    password: str = ""


class CheckInPayload(BaseModel):
    code: str = ""


class QrScanPayload(BaseModel):
    payload: str = ""
    auto_check_in: bool = False


class SaveMemberPayload(BaseModel):
    code: str = ""
    name: str = ""
    expires: str = ""


class WalkInMemberPayload(BaseModel):
    code: str = ""
    name: str = ""
    email: str = ""
    phone: str = ""
    plan_slug: str = "basic"
    start_date: str = ""
    expires: str = ""
    payment_due: str = ""
    issue_access_key: bool = True
    payment_amount: float | None = None
    payment_method: str = "UPI"
    payment_status: str = "confirmed"
    payment_reference: str = ""
    idempotency_key: str = ""


class StaffUpdateMemberProfilePayload(BaseModel):
    name: str = ""
    email: str = ""
    phone: str = ""
    plan_slug: str = ""
    plan: str = ""
    start_date: str = ""
    expires: str = ""
    payment_due: str = ""
    paused: bool = False
    update_price_from_plan: bool = False


class UpdateMembershipPayload(BaseModel):
    action: Literal["save", "activate", "pause"]
    plan: str = ""
    plan_slug: str = ""
    start_date: str = ""
    expires: str = ""
    payment_due: str = ""


class ResolveEnquiryPayload(BaseModel):
    code: str = ""
    plan: str = "General membership"
    plan_slug: str = ""
    start_date: str = ""
    expires: str = ""
    payment_due: str = ""


class StaffTeamPayload(BaseModel):
    action: Literal["create", "reset", "disable", "enable"]
    username: str = ""
    password: str = ""


class MemberLoginPayload(BaseModel):
    identifier: str = ""
    key: str = ""


class MemberResetPayload(BaseModel):
    token: str = ""


class MemberGoalPayload(BaseModel):
    weekly_target: int = 4
    focus: str = "Strength & Conditioning"


class MemberProfilePayload(BaseModel):
    name: str = ""
    email: str = ""
    phone: str = ""
    weekly_target: int = 4
    focus: str = "Strength & Conditioning"
    fitness_goal: str = ""
    emergency_contact: str = ""


class ChangePasswordPayload(BaseModel):
    current_password: str = ""
    new_password: str = ""


class WorkoutLogPayload(BaseModel):
    day: str = ""
    title: str = ""
    exercises: str = ""
    duration_min: int = 45
    feeling: str = "Strong"


class ClassBookingPayload(BaseModel):
    class_id: int
    session_date: str = ""


class CreatePaymentPayload(BaseModel):
    code: str = ""
    amount: float
    method: str = "UPI"
    status: str = "confirmed"
    reference: str = ""
    idempotency_key: str = ""
    kind: str = "membership"
    plan_slug: str = ""
    note: str = ""
    new_start_date: str = ""
    new_expires: str = ""
    new_payment_due: str = ""


class RefundPaymentPayload(BaseModel):
    refund_amount: float | None = None
    reason: str = ""


class PlanPayload(BaseModel):
    slug: str = ""
    name: str = ""
    description: str = ""
    price: float
    billing_period: str = "monthly"
    duration_days: int = 30
    benefits: list[str] = []
    popular: bool = False
    available: bool = True
    sort_order: int = 10


class AnnouncementPayload(BaseModel):
    title: str = ""
    body: str = ""
    audience: Literal["all", "active", "expiring"] = "all"


class ToggleAnnouncementPayload(BaseModel):
    active: bool


class SendReminderPayload(BaseModel):
    code: str = ""
    title: str = ""
    body: str = ""


class CreateClassPayload(BaseModel):
    title: str = ""
    coach: str = ""
    day_of_week: str = ""
    start_time: str = ""
    duration_min: int = 60
    capacity: int = 15
    level: str = "All levels"


class ToggleClassPayload(BaseModel):
    active: bool


def set_session_cookie(response: Response, name: str, token: str, max_age: int) -> None:
    response.set_cookie(
        key=name,
        value=token,
        max_age=max_age,
        path="/",
        domain=COOKIE_DOMAIN,
        httponly=True,
        samesite="lax",
        secure=SECURE_COOKIES,
    )


def clear_session_cookie(response: Response, name: str) -> None:
    response.delete_cookie(
        key=name,
        path="/",
        domain=COOKIE_DOMAIN,
        httponly=True,
        samesite="lax",
        secure=SECURE_COOKIES,
    )


def parse_membership_details(plan_raw: str, expires_raw: str, due_raw: str) -> tuple[str, str, str]:
    plan = plan_raw.strip()
    expires = date.fromisoformat(expires_raw)
    due = date.fromisoformat(due_raw)
    if not 1 <= len(plan) <= 80 or min(expires, due) < date.today():
        raise ValueError
    return plan, expires.isoformat(), due.isoformat()


def get_current_staff(hk_staff: str | None = Cookie(default=None)):
    if not hk_staff:
        raise HTTPException(status_code=401, detail="Sign in to the staff workspace and try again.")
    with open_db() as db:
        row = db.execute(
            """
            SELECT username, role FROM staff_account_sessions
            JOIN staff_accounts USING (username)
            WHERE token_hash = ? AND expires_at > ? AND active = 1
            """,
            (digest(hk_staff), int(time.time())),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=401, detail="Sign in to the staff workspace and try again.")
    return {"username": row[0], "role": row[1]}


def require_dev_superadmin(hk_dev: str | None = Cookie(default=None)):
    if not hk_dev:
        raise HTTPException(status_code=404, detail="Not found.")
    with open_db() as db:
        row = db.execute(
            """
            SELECT username, role FROM staff_account_sessions
            JOIN staff_accounts USING (username)
            WHERE token_hash = ? AND expires_at > ? AND active = 1 AND role = 'super_admin'
            """,
            (digest(hk_dev), int(time.time())),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Not found.")
    return {"username": row[0]}


def fetch_member_session(db: sqlite3.Connection, token: str | None):
    if not token:
        return None
    return db.execute(
        """
        SELECT membership_status.code, name, expires, plan, payment_due, valid_through, status,
               start_date, purchased_price, plan_slug
        FROM membership_status
        JOIN member_sessions USING (code)
        JOIN member_key_cycles USING (code)
        WHERE token_hash = ? AND expires_at > ?
        """,
        (digest(token), int(time.time())),
    ).fetchone()


def require_active_member(hk_member: str | None = Cookie(default=None)):
    with open_db() as db:
        member = fetch_member_session(db, hk_member)
        if not member:
            raise HTTPException(status_code=401, detail="Not signed in.")
        if member[6] != "Active":
            raise HTTPException(status_code=403, detail=membership_block_reason(member[6]))
        if member[5] < date.today().isoformat():
            raise HTTPException(status_code=401, detail="Your access key expired. Ask the front desk for a reset link.")
        return member


def _insert_payment(
    db: sqlite3.Connection,
    *,
    code: str,
    amount: float,
    method: str,
    status: str,
    reference: str,
    idempotency_key: str,
    kind: str,
    plan_name: str,
    plan_price_snapshot: float,
    note: str,
    recorded_by: str,
) -> tuple[int, str]:
    clean_ref = reference.strip()[:80]
    clean_idem = idempotency_key.strip()[:80]
    if clean_idem:
        dup_idem = db.execute("SELECT id FROM payments WHERE idempotency_key = ?", (clean_idem,)).fetchone()
        if dup_idem:
            return 409, "Duplicate payment submission detected (idempotency key already used)."
    if clean_ref:
        dup_ref = db.execute("SELECT id FROM payments WHERE reference = ?", (clean_ref,)).fetchone()
        if dup_ref:
            return 409, "A payment with this reference already exists."

    cutoff = (datetime.now() - timedelta(seconds=60)).isoformat()
    recent_dup = db.execute(
        """
        SELECT id FROM payments
        WHERE code = ? AND amount = ? AND method = ? AND status = ? AND paid_at >= ?
        """,
        (code, round(float(amount), 2), method, status, cutoff),
    ).fetchone()
    if recent_dup:
        return 409, "Duplicate payment detected within 60 seconds for the same member, amount, and method."

    db.execute(
        """
        INSERT INTO payments (
            code, amount, method, note, paid_at, recorded_by,
            status, reference, idempotency_key, kind, plan_name, plan_price_snapshot
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            code,
            round(float(amount), 2),
            method,
            note[:160],
            datetime.now().isoformat(),
            recorded_by,
            status,
            clean_ref,
            clean_idem,
            kind,
            plan_name[:80],
            round(float(plan_price_snapshot), 2),
        ),
    )
    return 200, "OK"


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/config")
def public_config():
    contact = GYM_WHATSAPP_DEFAULT
    whatsapp = contact if re.fullmatch(r"[1-9][0-9]{7,14}", contact) else ""
    return {
        "gym_name": GYM_NAME,
        "whatsapp": whatsapp,
        "supported_message_channels": list(SUPPORTED_MESSAGE_CHANNELS),
        "external_checkout_configured": False,
    }


@app.get("/api/plans")
def public_plans():
    with open_db() as db:
        rows = db.execute(
            """
            SELECT slug, name, description, price, billing_period, duration_days,
                   benefits_json, popular, available, sort_order, updated_at
            FROM plans
            WHERE available = 1
            ORDER BY sort_order ASC, name ASC
            """
        ).fetchall()
    return {
        "plans": [
            {
                "slug": item["slug"],
                "name": item["name"],
                "description": item["description"],
                "price": item["price"],
                "billing_period": item["billing_period"],
                "duration_days": item["duration_days"],
                "benefits": item["benefits"],
                "popular": item["popular"],
                "available": item["available"],
            }
            for item in (serialize_plan(r) for r in rows)
        ]
    }


@app.get("/api/public/overview")
def public_overview():
    today = date.today()
    week_start = (today - timedelta(days=today.weekday())).isoformat()
    contact = GYM_WHATSAPP_DEFAULT
    whatsapp = contact if re.fullmatch(r"[1-9][0-9]{7,14}", contact) else ""

    with open_db() as db:
        active_members = db.execute("SELECT count(*) FROM membership_status WHERE status = 'Active'").fetchone()[0]
        total_visits = db.execute("SELECT count(*) FROM visits").fetchone()[0]
        sessions_this_week = db.execute("SELECT count(*) FROM visits WHERE day >= ?", (week_start,)).fetchone()[0]
        classes_rows = db.execute(
            """
            SELECT id, title, coach, day_of_week, start_time, duration_min, capacity, level
            FROM gym_classes WHERE active = 1 ORDER BY id
            """
        ).fetchall()
        booking_counts = dict(
            db.execute(
                "SELECT class_id, count(*) FROM class_bookings WHERE session_date >= ? GROUP BY class_id",
                (today.isoformat(),),
            ).fetchall()
        )
        plan_rows = db.execute(
            """
            SELECT slug, name, description, price, billing_period, duration_days,
                   benefits_json, popular, available, sort_order, updated_at
            FROM plans WHERE available = 1 ORDER BY sort_order ASC, name ASC
            """
        ).fetchall()

    return {
        "gym_name": GYM_NAME,
        "whatsapp": whatsapp,
        "supported_message_channels": list(SUPPORTED_MESSAGE_CHANNELS),
        "external_checkout_configured": False,
        "stats": {
            "active_members": active_members,
            "total_visits": total_visits,
            "sessions_this_week": sessions_this_week,
            "classes_count": len(classes_rows),
        },
        "classes": [
            {
                "id": cid,
                "title": title,
                "coach": coach,
                "day_of_week": dow,
                "start_time": stime,
                "duration_min": dur,
                "capacity": cap,
                "level": lvl,
                "upcoming_bookings": booking_counts.get(cid, 0),
            }
            for cid, title, coach, dow, stime, dur, cap, lvl in classes_rows
        ],
        "plans": [serialize_plan(r) for r in plan_rows],
    }


@app.get("/api/classes")
def list_classes(session_date: str = Query(default="")):
    target_date = session_date or date.today().isoformat()
    try:
        date.fromisoformat(target_date)
    except ValueError:
        target_date = date.today().isoformat()

    with open_db() as db:
        rows = db.execute(
            """
            SELECT id, title, coach, day_of_week, start_time, duration_min, capacity, level
            FROM gym_classes WHERE active = 1 ORDER BY id
            """
        ).fetchall()
        counts = dict(
            db.execute(
                "SELECT class_id, count(*) FROM class_bookings WHERE session_date = ? GROUP BY class_id",
                (target_date,),
            ).fetchall()
        )
    return {
        "session_date": target_date,
        "classes": [
            {
                "id": cid,
                "title": title,
                "coach": coach,
                "day_of_week": dow,
                "start_time": stime,
                "duration_min": dur,
                "capacity": cap,
                "level": lvl,
                "booked_count": counts.get(cid, 0),
                "spots_left": max(0, cap - counts.get(cid, 0)),
            }
            for cid, title, coach, dow, stime, dur, cap, lvl in rows
        ],
    }


@app.post("/api/enquiries/{kind}", status_code=201)
def submit_enquiry(kind: Literal["signup", "demo"], payload: EnquiryPayload):
    values = {
        "name": payload.name.strip(),
        "email": payload.email.strip(),
        "phone": payload.phone.strip(),
        "city": payload.city.strip(),
        "goal": payload.goal.strip(),
    }
    email = values["email"].lower()
    phone = normalize_phone(values["phone"])
    errors: dict[str, str] = {}

    if not 1 <= len(values["name"]) <= 80:
        errors["name"] = "Enter your name."
    if len(email) > 120 or not EMAIL_PATTERN.fullmatch(email):
        errors["email"] = "Enter a valid email address."
    if not phone:
        errors["phone"] = "Enter a valid Indian mobile number."
    if not 1 <= len(values["city"]) <= 80:
        errors["city"] = "Enter your city."
    if len(values["goal"]) > 180:
        errors["goal"] = "Keep this to 180 characters."

    if not errors:
        with open_db() as db, db:
            db.execute("BEGIN IMMEDIATE")
            existing = (
                db.execute("SELECT 1 FROM member_contacts WHERE email = ? OR phone = ?", (email, phone)).fetchone()
                if kind == "signup"
                else None
            )
            try:
                if existing:
                    raise sqlite3.IntegrityError
                db.execute(
                    """
                    INSERT INTO enquiries (kind, name, email, phone, city, goal, submitted, resolved, stage)
                    VALUES (?, ?, ?, ?, ?, ?, ?, 0, 'new')
                    """,
                    (kind, values["name"], email, phone, values["city"], values["goal"], datetime.now().isoformat()),
                )
            except sqlite3.IntegrityError:
                errors["email"] = "A membership or pending request already uses this email or phone."

    if errors:
        return JSONResponse(
            status_code=422,
            content={"message": "Check the highlighted fields and try again.", "errors": errors},
        )
    return {"status": "received"}


@app.post("/api/staff/login")
def staff_login(payload: StaffLoginPayload, response: Response, hk_staff: str | None = Cookie(default=None)):
    username = payload.username.strip().lower()
    password = payload.password
    previous = digest(hk_staff or "")
    now = int(time.time())
    token = secrets.token_urlsafe(32)

    with open_db() as db:
        account = db.execute(
            "SELECT password_hash, role FROM staff_accounts WHERE username = ? AND active = 1",
            (username,),
        ).fetchone()
        password_hash = account[0] if account else DUMMY_PASSWORD_HASH
        valid = verify_staff_password(password, password_hash) and account is not None
        if valid:
            with db:
                db.execute("DELETE FROM staff_account_sessions WHERE expires_at <= ? OR token_hash = ?", (now, previous))
                saved = db.execute(
                    """
                    INSERT INTO staff_account_sessions
                    SELECT ?, username, ? FROM staff_accounts
                    WHERE username = ? AND password_hash = ? AND active = 1
                    """,
                    (digest(token), now + SESSION_SECONDS, username, password_hash),
                )
                valid = saved.rowcount == 1

    if not valid:
        return JSONResponse(
            status_code=401,
            content={"message": "The username or password is incorrect, or the account is disabled."},
        )

    set_session_cookie(response, STAFF_COOKIE, token, SESSION_SECONDS)
    return {"username": username}


@app.post("/api/staff/logout")
def staff_logout(response: Response, hk_staff: str | None = Cookie(default=None)):
    if hk_staff:
        with open_db() as db, db:
            db.execute("DELETE FROM staff_account_sessions WHERE token_hash = ?", (digest(hk_staff),))
    clear_session_cookie(response, STAFF_COOKIE)
    return {"ok": True}


@app.get("/api/staff/me")
def staff_me(staff: dict = Depends(get_current_staff)):
    return {"username": staff["username"]}


@app.post("/api/staff/change-password")
def staff_change_password(payload: ChangePasswordPayload, staff: dict = Depends(get_current_staff)):
    if not OWNER_MIN_LENGTH <= len(payload.new_password) <= 128:
        return JSONResponse(
            status_code=422,
            content={"message": f"Use a password of {OWNER_MIN_LENGTH} to 128 characters."},
        )
    with open_db() as db, db:
        row = db.execute("SELECT password_hash FROM staff_accounts WHERE username = ?", (staff["username"],)).fetchone()
        if not row or not verify_staff_password(payload.current_password, row[0]):
            return JSONResponse(status_code=401, content={"message": "Current password is incorrect."})
        db.execute(
            "UPDATE staff_accounts SET password_hash = ? WHERE username = ?",
            (hash_staff_password(payload.new_password), staff["username"]),
        )
    return {"message": "Password updated."}


@app.get("/api/staff/desk")
def staff_desk(staff: dict = Depends(get_current_staff)):
    today_date = date.today()
    today = today_date.isoformat()

    with open_db() as db, db:
        visits_rows = db.execute(
            """
            SELECT name, visits.code, checked_at FROM visits
            JOIN members USING (code) ORDER BY day DESC, checked_at DESC LIMIT 100
            """
        ).fetchall()
        today_count = db.execute("SELECT count(*) FROM visits WHERE day = ?", (today,)).fetchone()[0]
        member_rows = db.execute(
            """
            SELECT ms.code, ms.name, ms.expires, ms.plan, ms.payment_due, ms.status,
                   ms.start_date, ms.purchased_price, ms.plan_slug,
                   COALESCE(mc.email, ''), COALESCE(mc.phone, '')
            FROM membership_status ms
            LEFT JOIN member_contacts mc USING (code)
            ORDER BY ms.name, ms.code
            """
        ).fetchall()
        pending = db.execute("SELECT count(*) FROM enquiries WHERE resolved = 0").fetchone()[0]
        chart = attendance_series(db)
        peak_hours = peak_hours_series(db)
        pending_summary = db.execute(
            "SELECT count(*), COALESCE(SUM(amount), 0) FROM payments WHERE status = 'pending'"
        ).fetchone()
        payment_rows = db.execute(
            """
            SELECT p.id, p.code, COALESCE(m.name, p.code), p.amount, p.method, p.note,
                   p.paid_at, p.recorded_by, p.status, p.reference, p.kind, p.plan_name, p.refunded_amount
            FROM payments p LEFT JOIN members m USING (code)
            ORDER BY p.id DESC LIMIT 30
            """
        ).fetchall()
        plan_rows = db.execute(
            """
            SELECT slug, name, description, price, billing_period, duration_days,
                   benefits_json, popular, available, sort_order, updated_at
            FROM plans ORDER BY sort_order ASC, name ASC
            """
        ).fetchall()
        class_rows = db.execute(
            """
            SELECT id, title, coach, day_of_week, start_time, duration_min, capacity, level, active
            FROM gym_classes ORDER BY active DESC, id
            """
        ).fetchall()
        today_class_bookings = dict(
            db.execute(
                "SELECT class_id, count(*) FROM class_bookings WHERE session_date = ? GROUP BY class_id",
                (today,),
            ).fetchall()
        )
        announcement_rows = db.execute(
            """
            SELECT id, title, body, audience, created_by, created_at, active
            FROM announcements ORDER BY id DESC LIMIT 20
            """
        ).fetchall()
        member_qr_map = {
            row[0]: build_member_qr_payload(db, row[0], PORTAL_PUBLIC_URL, GYM_NAME)
            for row in member_rows
        }

    members = []
    active = 0
    expiring_soon = 0
    overdue_count = 0
    for code, name, expires, plan, payment_due, status, start_date, purchased_price, plan_slug, email, phone in member_rows:
        days_left = (date.fromisoformat(expires) - today_date).days
        if status == "Active":
            active += 1
            if 0 <= days_left <= 7:
                expiring_soon += 1
        elif status == "Payment overdue":
            overdue_count += 1
        members.append(
            {
                "code": code,
                "name": name,
                "expires": expires,
                "plan": plan,
                "plan_slug": plan_slug,
                "start_date": start_date,
                "purchased_price": float(purchased_price),
                "payment_due": payment_due,
                "status": status,
                "email": email,
                "phone": phone,
                "days_left": days_left,
                "qr_payload": member_qr_map.get(code, ""),
            }
        )

    return {
        "staff": {"username": staff["username"]},
        "today": today,
        "today_label": f"{today_date:%d %b %Y}",
        "supported_message_channels": list(SUPPORTED_MESSAGE_CHANNELS),
        "stats": {
            "today_checkins": today_count,
            "active_memberships": active,
            "inactive_memberships": len(members) - active,
            "active_rate": round(active / len(members) * 100) if members else 0,
            "expiring_soon": expiring_soon,
            "overdue_count": overdue_count,
            "pending_payments_count": int(pending_summary[0]),
            "pending_payments_amount": float(pending_summary[1]),
        },
        "pending_requests": pending,
        "chart": chart,
        "peak_hours": peak_hours,
        "members": members,
        "visits": [
            {"name": name, "code": code, "date": at[:10], "time": at[11:16]}
            for name, code, at in visits_rows
        ],
        "recent_payments": [
            {
                "id": pid,
                "code": code,
                "name": name,
                "amount": float(amount),
                "method": method,
                "note": note,
                "paid_at": paid_at[:16].replace("T", " "),
                "recorded_by": recorded_by,
                "status": pstatus,
                "reference": ref,
                "kind": kind,
                "plan_name": pname,
                "refunded_amount": float(ref_amt),
            }
            for pid, code, name, amount, method, note, paid_at, recorded_by, pstatus, ref, kind, pname, ref_amt in payment_rows
        ],
        "plans": [serialize_plan(r) for r in plan_rows],
        "classes": [
            {
                "id": cid,
                "title": title,
                "coach": coach,
                "day_of_week": dow,
                "start_time": stime,
                "duration_min": dur,
                "capacity": cap,
                "level": lvl,
                "active": bool(is_active),
                "today_bookings": today_class_bookings.get(cid, 0),
            }
            for cid, title, coach, dow, stime, dur, cap, lvl, is_active in class_rows
        ],
        "announcements": [
            {
                "id": aid,
                "title": title,
                "body": body,
                "audience": aud,
                "created_by": by,
                "created_at": at[:16].replace("T", " "),
                "active": bool(is_act),
            }
            for aid, title, body, aud, by, at, is_act in announcement_rows
        ],
    }


@app.post("/api/staff/check-in")
def staff_check_in(payload: CheckInPayload, _staff: dict = Depends(get_current_staff)):
    raw_input = payload.code.strip()
    try:
        with open_db() as db, db:
            parsed_code, sig_valid, _decoded = parse_and_verify_qr_input(db, raw_input)
            if sig_valid is False:
                return JSONResponse(
                    status_code=403,
                    content={"message": "QR pass signature invalid or tampered.", "field": "code"},
                )
            code = parsed_code.strip().upper()
            if not CODE_PATTERN.fullmatch(code):
                return JSONResponse(
                    status_code=422,
                    content={"message": "Enter 2 to 20 letters, numbers or hyphens.", "field": "code"},
                )
            status_code, message, field = check_in(db, code)
    except sqlite3.Error:
        return JSONResponse(status_code=503, content={"message": "The database is unavailable. Try again in a moment.", "field": None})
    return JSONResponse(status_code=status_code, content={"message": message, "field": field})


@app.post("/api/staff/qr/scan")
def staff_qr_scan(body: QrScanPayload, _staff: dict = Depends(get_current_staff)):
    raw_payload = body.payload.strip()
    if not raw_payload:
        return JSONResponse(status_code=422, content={"message": "Scan a QR pass or enter a member code."})

    today_d = date.today()
    today_s = today_d.isoformat()

    with open_db() as db, db:
        parsed_code, sig_valid, decoded_qr = parse_and_verify_qr_input(db, raw_payload)
        clean_code = parsed_code.strip().upper()

        if sig_valid is False:
            return JSONResponse(
                status_code=403,
                content={
                    "message": "QR pass signature invalid or tampered. Refusing automated lookup.",
                    "access": {
                        "granted": False,
                        "reason": "Invalid HMAC signature in scanned QR payload.",
                        "signature_valid": False,
                    },
                },
            )

        if not CODE_PATTERN.fullmatch(clean_code):
            return JSONResponse(
                status_code=422,
                content={"message": "Unrecognized QR pass or member code format."},
            )

        row = db.execute(
            """
            SELECT ms.code, ms.name, ms.expires, ms.plan, ms.payment_due, ms.paused, ms.status,
                   ms.start_date, ms.purchased_price, ms.plan_slug,
                   COALESCE(mc.email, ''), COALESCE(mc.phone, ''),
                   COALESCE(mkc.valid_through, ''),
                   EXISTS(SELECT 1 FROM member_access ma WHERE ma.code = ms.code)
            FROM membership_status ms
            LEFT JOIN member_contacts mc USING (code)
            LEFT JOIN member_key_cycles mkc USING (code)
            WHERE ms.code = ?
            """,
            (clean_code,),
        ).fetchone()
        if not row:
            return JSONResponse(status_code=404, content={"message": f"Member {clean_code} not found."})

        (
            code,
            name,
            expires,
            plan,
            payment_due,
            paused,
            status,
            start_date,
            purchased_price,
            plan_slug,
            email,
            phone,
            portal_valid_through,
            has_portal_key,
        ) = row

        days_left = (date.fromisoformat(expires) - today_d).days
        access_granted = status == "Active"
        access_reason = "Active membership verified." if access_granted else membership_block_reason(status)

        checked_in_today = bool(
            db.execute("SELECT 1 FROM visits WHERE code = ? AND day = ?", (code, today_s)).fetchone()
        )
        auto_checked_in = False
        check_in_message = "Already checked in today." if checked_in_today else ""

        if body.auto_check_in and access_granted and not checked_in_today:
            ci_code, ci_msg, _ci_field = check_in(db, code)
            check_in_message = ci_msg
            if ci_code in (200, 201):
                checked_in_today = True
                auto_checked_in = True

        streak = compute_member_streak(db, code)
        total_visits = db.execute("SELECT count(*) FROM visits WHERE code = ?", (code,)).fetchone()[0]
        visit_rows = db.execute(
            "SELECT day, checked_at FROM visits WHERE code = ? ORDER BY day DESC, checked_at DESC LIMIT 20",
            (code,),
        ).fetchall()
        payment_rows = db.execute(
            """
            SELECT id, amount, method, status, reference, kind, plan_name, plan_price_snapshot,
                   refunded_amount, note, paid_at, recorded_by
            FROM payments
            WHERE code = ?
            ORDER BY id DESC LIMIT 20
            """,
            (code,),
        ).fetchall()
        booking_rows = db.execute(
            """
            SELECT b.id, c.title, c.coach, c.start_time, b.session_date
            FROM class_bookings b
            JOIN gym_classes c ON c.id = b.class_id
            WHERE b.code = ? AND b.session_date >= ?
            ORDER BY b.session_date ASC, c.start_time ASC
            LIMIT 15
            """,
            (code, today_s),
        ).fetchall()
        workout_rows = db.execute(
            """
            SELECT id, day, title, exercises, duration_min, feeling
            FROM workout_logs
            WHERE code = ?
            ORDER BY day DESC, id DESC LIMIT 10
            """,
            (code,),
        ).fetchall()
        message_rows = db.execute(
            """
            SELECT id, kind, title, body, read_at, created_at
            FROM member_messages
            WHERE code = ?
            ORDER BY id DESC LIMIT 10
            """,
            (code,),
        ).fetchall()
        qr_payload = build_member_qr_payload(db, code, PORTAL_PUBLIC_URL, GYM_NAME)

    return {
        "access": {
            "granted": access_granted,
            "reason": access_reason,
            "signature_valid": sig_valid,
            "checked_in_today": checked_in_today,
            "auto_checked_in": auto_checked_in,
            "check_in_message": check_in_message,
            "decoded_pass": decoded_qr,
        },
        "qr_payload": qr_payload,
        "profile": {
            "code": code,
            "name": name,
            "email": email,
            "phone": phone,
            "status": status,
            "paused": bool(paused),
            "start_date": start_date,
            "expires": expires,
            "payment_due": payment_due,
            "days_left": days_left,
            "plan": plan,
            "plan_slug": plan_slug,
            "purchased_price": float(purchased_price),
            "portal_access_valid_through": portal_valid_through,
            "has_portal_key": bool(has_portal_key),
            "fitness_goal": streak.get("fitness_goal", ""),
            "weekly_target": streak.get("weekly_target", 4),
            "profile_complete": bool(email and phone and streak.get("fitness_goal")),
        },
        "stats": {
            "total_visits": total_visits,
            "week_streak": streak.get("week_streak", 0),
            "current_week_visits": streak.get("current_week_visits", 0),
            "last_visit": visit_rows[0][0] if visit_rows else None,
        },
        "recent_visits": [{"day": d, "time": at[11:16]} for d, at in visit_rows],
        "payments": [
            {
                "id": pid,
                "amount": float(amt),
                "method": method,
                "status": pstatus,
                "reference": ref,
                "kind": kind,
                "plan_name": pname,
                "plan_price_snapshot": float(psnap),
                "refunded_amount": float(ref_amt),
                "note": note,
                "paid_at": paid_at[:16].replace("T", " "),
                "recorded_by": rec_by,
            }
            for pid, amt, method, pstatus, ref, kind, pname, psnap, ref_amt, note, paid_at, rec_by in payment_rows
        ],
        "bookings": [
            {"id": bid, "title": title, "coach": coach, "start_time": stime, "session_date": sdate}
            for bid, title, coach, stime, sdate in booking_rows
        ],
        "workouts": [
            {
                "id": wid,
                "day": wday,
                "title": wtitle,
                "exercises": wex,
                "duration_min": wdur,
                "feeling": wfeel,
            }
            for wid, wday, wtitle, wex, wdur, wfeel in workout_rows
        ],
        "messages": [
            {
                "id": mid,
                "kind": mkind,
                "title": mtitle,
                "body": mbody,
                "read": bool(mread),
                "created_at": mat[:16].replace("T", " "),
            }
            for mid, mkind, mtitle, mbody, mread, mat in message_rows
        ],
    }


@app.post("/api/staff/members")
def staff_save_member(payload: SaveMemberPayload, _staff: dict = Depends(get_current_staff)):
    code = payload.code.strip().upper()
    if not CODE_PATTERN.fullmatch(code):
        return JSONResponse(status_code=422, content={"message": "Enter 2 to 20 letters, numbers or hyphens.", "field": "code"})
    try:
        with open_db() as db, db:
            status_code, message, field = save_member(db, code, payload.name, payload.expires)
    except sqlite3.Error:
        return JSONResponse(status_code=503, content={"message": "The database is unavailable. Try again in a moment.", "field": None})
    return JSONResponse(status_code=status_code, content={"message": message, "field": field})


@app.post("/api/staff/members/walk-in", status_code=201)
def staff_register_walk_in(payload: WalkInMemberPayload, staff: dict = Depends(get_current_staff)):
    code = payload.code.strip().upper()
    name = payload.name.strip()
    email = payload.email.strip().lower()
    phone_raw = payload.phone.strip()
    phone = normalize_phone(phone_raw) if phone_raw else ""
    today_d = date.today()

    if not CODE_PATTERN.fullmatch(code):
        return JSONResponse(status_code=422, content={"message": "Enter 2 to 20 letters, numbers or hyphens.", "field": "code"})
    if not 1 <= len(name) <= 80:
        return JSONResponse(status_code=422, content={"message": "Enter a member name up to 80 characters.", "field": "name"})
    if email and (len(email) > 120 or not EMAIL_PATTERN.fullmatch(email)):
        return JSONResponse(status_code=422, content={"message": "Enter a valid email address.", "field": "email"})
    if phone_raw and not phone:
        return JSONResponse(status_code=422, content={"message": "Enter a valid Indian mobile number.", "field": "phone"})

    try:
        start_d = date.fromisoformat(payload.start_date.strip() or today_d.isoformat())
    except ValueError:
        return JSONResponse(status_code=422, content={"message": "Enter a valid start date.", "field": "start_date"})

    with open_db() as db, db:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT 1 FROM members WHERE code = ?", (code,)).fetchone():
            return JSONResponse(status_code=409, content={"message": f"Member code {code} already exists.", "field": "code"})

        plan_obj = resolve_plan(db, plan_slug=payload.plan_slug)
        if not plan_obj:
            return JSONResponse(status_code=422, content={"message": "Select a valid membership plan.", "field": "plan_slug"})

        try:
            expires_d = (
                date.fromisoformat(payload.expires.strip())
                if payload.expires.strip()
                else start_d + timedelta(days=plan_obj["duration_days"])
            )
            due_d = (
                date.fromisoformat(payload.payment_due.strip())
                if payload.payment_due.strip()
                else expires_d
            )
        except ValueError:
            return JSONResponse(status_code=422, content={"message": "Enter valid expiry and payment due dates."})

        try:
            db.execute("INSERT INTO members (code, name, expires) VALUES (?, ?, ?)", (code, name, expires_d.isoformat()))
            db.execute(
                """
                INSERT INTO membership_settings (code, plan, payment_due, paused, start_date, purchased_price, plan_slug)
                VALUES (?, ?, ?, 0, ?, ?, ?)
                """,
                (code, plan_obj["name"], due_d.isoformat(), start_d.isoformat(), plan_obj["price"], plan_obj["slug"]),
            )
            if email or phone:
                final_email = email or f"{code.lower()}@member.local"
                final_phone = phone or f"+9100000{code[-5:].zfill(5)}"
                db.execute("INSERT INTO member_contacts (code, email, phone) VALUES (?, ?, ?)", (code, final_email, final_phone))
        except sqlite3.IntegrityError:
            return JSONResponse(status_code=409, content={"message": "Email or phone is already linked to another member."})

        issued_key = rotate_member_key(db, code) if payload.issue_access_key else None

        if payload.payment_amount is not None and payload.payment_amount > 0:
            pmethod = payload.payment_method.strip()
            pstatus = payload.payment_status.strip().lower()
            if pmethod not in PAYMENT_METHODS or pstatus not in {"confirmed", "pending"}:
                return JSONResponse(status_code=422, content={"message": "Invalid payment method or status."})
            pay_code, pay_msg = _insert_payment(
                db,
                code=code,
                amount=payload.payment_amount,
                method=pmethod,
                status=pstatus,
                reference=payload.payment_reference,
                idempotency_key=payload.idempotency_key,
                kind="membership",
                plan_name=plan_obj["name"],
                plan_price_snapshot=plan_obj["price"],
                note=f"Walk-in enrollment ({plan_obj['name']})",
                recorded_by=staff["username"],
            )
            if pay_code != 200:
                db.rollback()
                return JSONResponse(status_code=pay_code, content={"message": pay_msg})

    return {
        "message": f"Registered walk-in member {name} ({code}).",
        "code": code,
        "name": name,
        "plan": plan_obj["name"],
        "start_date": start_d.isoformat(),
        "expires": expires_d.isoformat(),
        "purchased_price": plan_obj["price"],
        "key": issued_key,
        "valid_through": new_key_expiry() if issued_key else None,
    }


@app.put("/api/staff/members/{code}/profile")
def staff_update_member_profile(
    code: str, payload: StaffUpdateMemberProfilePayload, _staff: dict = Depends(get_current_staff)
):
    clean_code = code.strip().upper()
    name = payload.name.strip()
    email = payload.email.strip().lower()
    phone_raw = payload.phone.strip()
    phone = normalize_phone(phone_raw) if phone_raw else ""

    if not 1 <= len(name) <= 80:
        return JSONResponse(status_code=422, content={"message": "Enter a valid member name."})
    if email and (len(email) > 120 or not EMAIL_PATTERN.fullmatch(email)):
        return JSONResponse(status_code=422, content={"message": "Enter a valid email address."})
    if phone_raw and not phone:
        return JSONResponse(status_code=422, content={"message": "Enter a valid Indian mobile number."})

    try:
        expires_d = date.fromisoformat(payload.expires.strip())
        due_d = date.fromisoformat(payload.payment_due.strip())
        start_s = date.fromisoformat(payload.start_date.strip()).isoformat() if payload.start_date.strip() else ""
    except ValueError:
        return JSONResponse(status_code=422, content={"message": "Enter valid ISO dates."})

    with open_db() as db, db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute(
            "SELECT plan, start_date, purchased_price, plan_slug FROM membership_status WHERE code = ?",
            (clean_code,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Member not found.")
        cur_plan, cur_start, cur_price, cur_slug = row

        resolved = resolve_plan(db, plan_slug=payload.plan_slug, plan_name=payload.plan)
        next_plan = resolved["name"] if resolved else (payload.plan.strip() or cur_plan)
        next_slug = resolved["slug"] if resolved else cur_slug
        next_price = resolved["price"] if (resolved and (payload.update_price_from_plan or cur_price == 0 or next_slug != cur_slug)) else float(cur_price)
        next_start = start_s or cur_start

        db.execute("UPDATE members SET name = ?, expires = ? WHERE code = ?", (name, expires_d.isoformat(), clean_code))
        db.execute(
            """
            INSERT INTO membership_settings (code, plan, payment_due, paused, start_date, purchased_price, plan_slug)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(code) DO UPDATE SET
                plan = excluded.plan,
                payment_due = excluded.payment_due,
                paused = excluded.paused,
                start_date = excluded.start_date,
                purchased_price = excluded.purchased_price,
                plan_slug = excluded.plan_slug
            """,
            (clean_code, next_plan[:80], due_d.isoformat(), int(payload.paused), next_start, next_price, next_slug),
        )
        if email or phone:
            try:
                existing_contact = db.execute(
                    "SELECT email, phone FROM member_contacts WHERE code = ?",
                    (clean_code,),
                ).fetchone()
                final_email = email or (existing_contact[0] if existing_contact else f"{clean_code.lower()}@member.local")
                final_phone = phone or (existing_contact[1] if existing_contact else f"+9100000{clean_code[-5:].zfill(5)}")
                db.execute(
                    """
                    INSERT INTO member_contacts (code, email, phone) VALUES (?, ?, ?)
                    ON CONFLICT(code) DO UPDATE SET email = excluded.email, phone = excluded.phone
                    """,
                    (clean_code, final_email, final_phone),
                )
            except sqlite3.IntegrityError:
                db.rollback()
                return JSONResponse(status_code=409, content={"message": "Email or phone already belongs to another member."})

    return {"message": f"Updated profile for {name}."}


@app.post("/api/staff/payments")
def staff_record_payment(payload: CreatePaymentPayload, staff: dict = Depends(get_current_staff)):
    code = payload.code.strip().upper()
    if not CODE_PATTERN.fullmatch(code):
        return JSONResponse(status_code=422, content={"message": "Enter a valid member code.", "field": "code"})
    if payload.amount <= 0 or payload.amount > 500000:
        return JSONResponse(status_code=422, content={"message": "Enter a payment amount greater than 0.", "field": "amount"})
    method = payload.method.strip()
    if method not in PAYMENT_METHODS:
        return JSONResponse(status_code=422, content={"message": "Choose a valid payment method.", "field": "method"})
    pstatus = payload.status.strip().lower()
    if pstatus not in {"confirmed", "pending"}:
        return JSONResponse(status_code=422, content={"message": "Payment status must be confirmed or pending."})
    kind = payload.kind.strip().lower()
    if kind not in PAYMENT_KINDS:
        return JSONResponse(status_code=422, content={"message": "Invalid payment kind."})
    note = payload.note.strip()[:160]

    with open_db() as db, db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute(
            "SELECT name, expires, plan, payment_due, start_date, purchased_price, plan_slug, status FROM membership_status WHERE code = ?",
            (code,),
        ).fetchone()
        if not row:
            return JSONResponse(status_code=404, content={"message": "Member code not found.", "field": "code"})
        member_name, current_expires, current_plan, current_due, current_start, current_price, current_slug, current_status = row

        resolved_plan = resolve_plan(db, plan_slug=payload.plan_slug)
        plan_name = resolved_plan["name"] if resolved_plan else current_plan
        plan_slug = resolved_plan["slug"] if resolved_plan else current_slug
        plan_price_snapshot = resolved_plan["price"] if resolved_plan else (float(current_price) or float(payload.amount))

        expires = current_expires
        due = current_due
        start_s = payload.new_start_date.strip() or current_start or date.today().isoformat()
        if payload.new_expires.strip() or payload.new_payment_due.strip():
            try:
                expires = date.fromisoformat(payload.new_expires.strip() or current_expires).isoformat()
                due = date.fromisoformat(payload.new_payment_due.strip() or expires).isoformat()
                if payload.new_start_date.strip():
                    start_s = date.fromisoformat(payload.new_start_date.strip()).isoformat()
            except ValueError:
                return JSONResponse(status_code=422, content={"message": "Enter valid ISO dates.", "field": "new_expires"})

            if kind == "renewal" and current_status == "Active" and expires <= current_expires and not resolved_plan:
                return JSONResponse(
                    status_code=409,
                    content={"message": f"Membership is already valid through {current_expires}; choose a later expiry date to renew."},
                )

            db.execute("UPDATE members SET expires = ? WHERE code = ?", (expires, code))
            db.execute(
                """
                INSERT INTO membership_settings (code, plan, payment_due, paused, start_date, purchased_price, plan_slug)
                VALUES (?, ?, ?, 0, ?, ?, ?)
                ON CONFLICT(code) DO UPDATE SET
                    plan = excluded.plan,
                    payment_due = excluded.payment_due,
                    paused = 0,
                    start_date = excluded.start_date,
                    purchased_price = excluded.purchased_price,
                    plan_slug = excluded.plan_slug
                """,
                (code, plan_name, due, start_s, plan_price_snapshot, plan_slug),
            )

        status_code, msg = _insert_payment(
            db,
            code=code,
            amount=payload.amount,
            method=method,
            status=pstatus,
            reference=payload.reference,
            idempotency_key=payload.idempotency_key,
            kind=kind,
            plan_name=plan_name,
            plan_price_snapshot=plan_price_snapshot,
            note=note,
            recorded_by=staff["username"],
        )
        if status_code != 200:
            db.rollback()
            return JSONResponse(status_code=status_code, content={"message": msg})

    return {"message": f"Recorded {pstatus} ₹{payload.amount:,.0f} ({method}) for {member_name}."}


@app.post("/api/staff/payments/{payment_id}/confirm")
def staff_confirm_payment(payment_id: int, _staff: dict = Depends(get_current_staff)):
    with open_db() as db, db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT status FROM payments WHERE id = ?", (payment_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Payment not found.")
        if row[0] == "refunded":
            return JSONResponse(status_code=409, content={"message": "Refunded payment cannot be confirmed."})
        if row[0] == "confirmed":
            return JSONResponse(status_code=409, content={"message": "Payment is already confirmed."})
        db.execute("UPDATE payments SET status = 'confirmed' WHERE id = ?", (payment_id,))
    return {"message": "Payment marked as confirmed."}


@app.get("/api/staff/plans")
def staff_list_plans(_staff: dict = Depends(get_current_staff)):
    with open_db() as db:
        rows = db.execute(
            """
            SELECT slug, name, description, price, billing_period, duration_days,
                   benefits_json, popular, available, sort_order, updated_at
            FROM plans ORDER BY sort_order ASC, name ASC
            """
        ).fetchall()
    return {"plans": [serialize_plan(r) for r in rows]}


@app.post("/api/staff/plans", status_code=201)
def staff_create_plan(payload: PlanPayload, _staff: dict = Depends(get_current_staff)):
    slug = payload.slug.strip().lower() or re.sub(r"[^a-z0-9]+", "-", payload.name.strip().lower()).strip("-")
    name = payload.name.strip()
    if not SLUG_PATTERN.fullmatch(slug) or not 2 <= len(name) <= 60:
        return JSONResponse(status_code=422, content={"message": "Enter a valid plan name and slug."})
    if payload.price < 0 or payload.billing_period not in BILLING_PERIODS or not 1 <= payload.duration_days <= 3650:
        return JSONResponse(status_code=422, content={"message": "Check plan price, billing period, and duration."})
    benefits = [b.strip()[:120] for b in payload.benefits if b.strip()]
    with open_db() as db, db:
        try:
            db.execute(
                """
                INSERT INTO plans (slug, name, description, price, billing_period, duration_days, benefits_json, popular, available, sort_order, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    slug,
                    name,
                    payload.description.strip()[:200],
                    round(float(payload.price), 2),
                    payload.billing_period,
                    payload.duration_days,
                    json.dumps(benefits),
                    int(payload.popular),
                    int(payload.available),
                    payload.sort_order,
                    datetime.now().isoformat(),
                ),
            )
        except sqlite3.IntegrityError:
            return JSONResponse(status_code=409, content={"message": f"Plan slug '{slug}' already exists."})
    return {"message": f"Created plan '{name}'.", "slug": slug}


@app.put("/api/staff/plans/{slug}")
def staff_update_plan(slug: str, payload: PlanPayload, _staff: dict = Depends(get_current_staff)):
    clean_slug = slug.strip().lower()
    name = payload.name.strip()
    if not 2 <= len(name) <= 60 or payload.price < 0 or payload.billing_period not in BILLING_PERIODS or not 1 <= payload.duration_days <= 3650:
        return JSONResponse(status_code=422, content={"message": "Check plan fields and try again."})
    benefits = [b.strip()[:120] for b in payload.benefits if b.strip()]
    with open_db() as db, db:
        res = db.execute(
            """
            UPDATE plans
            SET name = ?, description = ?, price = ?, billing_period = ?, duration_days = ?,
                benefits_json = ?, popular = ?, available = ?, sort_order = ?, updated_at = ?
            WHERE slug = ?
            """,
            (
                name,
                payload.description.strip()[:200],
                round(float(payload.price), 2),
                payload.billing_period,
                payload.duration_days,
                json.dumps(benefits),
                int(payload.popular),
                int(payload.available),
                payload.sort_order,
                datetime.now().isoformat(),
                clean_slug,
            ),
        )
        if res.rowcount == 0:
            raise HTTPException(status_code=404, detail="Plan not found.")
    return {"message": f"Updated plan '{name}'. Historical member purchase prices were preserved."}


@app.get("/api/staff/announcements")
def staff_list_announcements(_staff: dict = Depends(get_current_staff)):
    with open_db() as db:
        rows = db.execute(
            "SELECT id, title, body, audience, created_by, created_at, active FROM announcements ORDER BY id DESC LIMIT 30"
        ).fetchall()
    return {
        "supported_channels": list(SUPPORTED_MESSAGE_CHANNELS),
        "announcements": [
            {
                "id": aid,
                "title": title,
                "body": body,
                "audience": aud,
                "created_by": by,
                "created_at": at[:16].replace("T", " "),
                "active": bool(is_act),
            }
            for aid, title, body, aud, by, at, is_act in rows
        ],
    }


@app.post("/api/staff/announcements", status_code=201)
def staff_create_announcement(payload: AnnouncementPayload, staff: dict = Depends(get_current_staff)):
    title = payload.title.strip()[:100]
    body = payload.body.strip()[:400]
    if len(title) < 2 or len(body) < 4:
        return JSONResponse(status_code=422, content={"message": "Enter an announcement title and message."})
    with open_db() as db, db:
        db.execute(
            "INSERT INTO announcements (title, body, audience, created_by, created_at, active) VALUES (?, ?, ?, ?, ?, 1)",
            (title, body, payload.audience, staff["username"], datetime.now().isoformat()),
        )
    return {"message": f"Published in-app announcement '{title}'.", "channel": "in_app"}


@app.patch("/api/staff/announcements/{announcement_id}")
def staff_toggle_announcement(
    announcement_id: int, payload: ToggleAnnouncementPayload, _staff: dict = Depends(get_current_staff)
):
    with open_db() as db, db:
        res = db.execute("UPDATE announcements SET active = ? WHERE id = ?", (int(payload.active), announcement_id))
        if res.rowcount == 0:
            raise HTTPException(status_code=404, detail="Announcement not found.")
    return {"ok": True}


@app.post("/api/staff/reminders/send")
def staff_send_reminders(payload: SendReminderPayload, staff: dict = Depends(get_current_staff)):
    today_date = date.today()
    today_str = today_date.isoformat()
    target_code = payload.code.strip().upper()
    now_iso = datetime.now().isoformat()

    sent = 0
    skipped = 0
    with open_db() as db, db:
        if target_code:
            targets = db.execute(
                "SELECT code, name, expires, plan, status FROM membership_status WHERE code = ?",
                (target_code,),
            ).fetchall()
            if not targets:
                raise HTTPException(status_code=404, detail="Member not found.")
        else:
            soon_cutoff = (today_date + timedelta(days=7)).isoformat()
            targets = db.execute(
                """
                SELECT code, name, expires, plan, status FROM membership_status
                WHERE status IN ('Expired', 'Payment overdue')
                   OR (status = 'Active' AND expires <= ?)
                """,
                (soon_cutoff,),
            ).fetchall()

        for mcode, mname, mexpires, mplan, mstatus in targets:
            already_today = db.execute(
                """
                SELECT 1 FROM member_messages
                WHERE code = ? AND kind = 'reminder' AND substr(created_at, 1, 10) = ?
                """,
                (mcode, today_str),
            ).fetchone()
            if already_today:
                skipped += 1
                continue

            title = payload.title.strip()[:100] or (
                f"Membership expiry reminder ({mexpires})"
                if mstatus == "Active"
                else f"Membership {mstatus.lower()} notice"
            )
            body = payload.body.strip()[:400] or (
                f"Hi {mname}, your {mplan} plan ({mcode}) expires on {mexpires}. Visit the front desk to renew smoothly."
                if mstatus == "Active"
                else f"Hi {mname}, your {mplan} plan ({mcode}) is currently {mstatus.lower()}. Visit the front desk to restore access."
            )
            db.execute(
                """
                INSERT INTO member_messages (code, kind, title, body, channel, read_at, created_by, created_at)
                VALUES (?, 'reminder', ?, ?, 'in_app', '', ?, ?)
                """,
                (mcode, title, body, staff["username"], now_iso),
            )
            sent += 1

    return {
        "sent_count": sent,
        "skipped_count": skipped,
        "channel": "in_app",
        "message": f"Delivered {sent} in-app reminder(s) ({skipped} already reminded today).",
    }


@app.post("/api/staff/classes")
def staff_create_class(payload: CreateClassPayload, _staff: dict = Depends(get_current_staff)):
    title = payload.title.strip()
    coach = payload.coach.strip()
    dow = payload.day_of_week.strip()
    stime = payload.start_time.strip()
    level = payload.level.strip() or "All levels"
    if not (2 <= len(title) <= 80 and 2 <= len(coach) <= 60 and 2 <= len(dow) <= 40 and 3 <= len(stime) <= 20):
        return JSONResponse(status_code=422, content={"message": "Complete all class schedule fields."})
    if not (15 <= payload.duration_min <= 240 and 1 <= payload.capacity <= 100):
        return JSONResponse(status_code=422, content={"message": "Duration (15–240 min) and capacity (1–100) out of range."})

    with open_db() as db, db:
        db.execute(
            """
            INSERT INTO gym_classes (title, coach, day_of_week, start_time, duration_min, capacity, level, active)
            VALUES (?, ?, ?, ?, ?, ?, ?, 1)
            """,
            (title, coach, dow, stime, payload.duration_min, payload.capacity, level[:40]),
        )
    return {"message": f"Added class '{title}'."}


@app.patch("/api/staff/classes/{class_id}")
def staff_toggle_class(class_id: int, payload: ToggleClassPayload, _staff: dict = Depends(get_current_staff)):
    with open_db() as db, db:
        res = db.execute("UPDATE gym_classes SET active = ? WHERE id = ?", (int(payload.active), class_id))
        if res.rowcount == 0:
            raise HTTPException(status_code=404, detail="Class not found.")
    return {"ok": True}


@app.get("/api/staff/members/{code}")
def staff_get_membership(code: str, _staff: dict = Depends(get_current_staff)):
    clean_code = code.strip().upper()
    with open_db() as db, db:
        row = db.execute(
            """
            SELECT ms.code, ms.name, ms.expires, ms.plan, ms.payment_due, ms.paused, ms.status,
                   ms.start_date, ms.purchased_price, ms.plan_slug,
                   COALESCE(mc.email, ''), COALESCE(mc.phone, '')
            FROM membership_status ms
            LEFT JOIN member_contacts mc USING (code)
            WHERE ms.code = ?
            """,
            (clean_code,),
        ).fetchone()
        qr_payload = build_member_qr_payload(db, clean_code, PORTAL_PUBLIC_URL, GYM_NAME) if row else ""
    if not row:
        raise HTTPException(status_code=404, detail="Member not found.")
    return {
        "code": row[0],
        "name": row[1],
        "expires": row[2],
        "plan": row[3],
        "payment_due": row[4],
        "paused": bool(row[5]),
        "status": row[6],
        "start_date": row[7],
        "purchased_price": float(row[8]),
        "plan_slug": row[9],
        "email": row[10],
        "phone": row[11],
        "qr_payload": qr_payload,
    }


@app.post("/api/staff/members/{code}")
def staff_update_membership(code: str, payload: UpdateMembershipPayload, _staff: dict = Depends(get_current_staff)):
    clean_code = code.strip().upper()
    error = ""
    with open_db() as db, db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute(
            "SELECT code, name, expires, plan, payment_due, paused, status, start_date, purchased_price, plan_slug FROM membership_status WHERE code = ?",
            (clean_code,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Member not found.")
        _, _name, expires, plan, due, paused, status, start_date, purchased_price, plan_slug = row
        if payload.action == "pause":
            paused = 1
        elif payload.action in {"save", "activate"}:
            try:
                resolved = resolve_plan(db, plan_slug=payload.plan_slug, plan_name=payload.plan)
                chosen_plan = resolved["name"] if resolved else payload.plan
                plan, expires, due = parse_membership_details(chosen_plan, payload.expires, payload.payment_due)
                if resolved and (resolved["slug"] != plan_slug or float(purchased_price) == 0):
                    plan_slug = resolved["slug"]
                    purchased_price = resolved["price"]
                if payload.start_date.strip():
                    start_date = date.fromisoformat(payload.start_date.strip()).isoformat()
                if payload.action == "save" and status != "Active":
                    paused = 1
                if payload.action == "activate":
                    paused = 0
            except ValueError:
                error = "Enter a plan and current or future expiry and payment dates."
        if not error:
            db.execute("UPDATE members SET expires = ? WHERE code = ?", (expires, clean_code))
            db.execute(
                """
                INSERT INTO membership_settings (code, plan, payment_due, paused, start_date, purchased_price, plan_slug)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(code) DO UPDATE SET
                    plan = excluded.plan,
                    payment_due = excluded.payment_due,
                    paused = excluded.paused,
                    start_date = excluded.start_date,
                    purchased_price = excluded.purchased_price,
                    plan_slug = excluded.plan_slug
                """,
                (clean_code, plan, due, paused, start_date, float(purchased_price), plan_slug),
            )
            if payload.action == "activate" and status != "Active":
                db.execute("DELETE FROM member_sessions WHERE code = ?", (clean_code,))
            updated = db.execute(
                "SELECT code, name, expires, plan, payment_due, paused, status, start_date, purchased_price, plan_slug FROM membership_status WHERE code = ?",
                (clean_code,),
            ).fetchone()

    if error:
        return JSONResponse(status_code=422, content={"message": error})
    return {
        "message": "Membership updated",
        "member": {
            "code": updated[0],
            "name": updated[1],
            "expires": updated[2],
            "plan": updated[3],
            "payment_due": updated[4],
            "paused": bool(updated[5]),
            "status": updated[6],
            "start_date": updated[7],
            "purchased_price": float(updated[8]),
            "plan_slug": updated[9],
        },
    }


@app.get("/api/staff/member-access/{code}")
def staff_get_member_access(code: str, _staff: dict = Depends(get_current_staff)):
    clean_code = code.strip().upper()
    with open_db() as db:
        member = db.execute(
            """
            SELECT name, valid_through FROM members
            LEFT JOIN member_key_cycles USING (code)
            WHERE code = ?
            """,
            (clean_code,),
        ).fetchone()
    if not member:
        raise HTTPException(status_code=404, detail="Member not found.")
    return {"code": clean_code, "name": member[0], "valid_through": member[1]}


@app.post("/api/staff/member-access/{code}")
def staff_create_member_access(code: str, _staff: dict = Depends(get_current_staff)):
    clean_code = code.strip().upper()
    if not CODE_PATTERN.fullmatch(clean_code):
        return JSONResponse(status_code=422, content={"message": "Enter 2 to 20 letters, numbers or hyphens."})
    with open_db() as db, db:
        db.execute("BEGIN IMMEDIATE")
        member = db.execute(
            """
            SELECT name, valid_through FROM members
            LEFT JOIN member_key_cycles USING (code)
            WHERE code = ?
            """,
            (clean_code,),
        ).fetchone()
        if not member:
            raise HTTPException(status_code=404, detail="Member not found.")
        if member[1]:
            token = secrets.token_urlsafe(32)
            db.execute(
                """
                INSERT INTO member_resets VALUES (?, ?, ?)
                ON CONFLICT(code) DO UPDATE SET token_hash = excluded.token_hash,
                    expires_at = excluded.expires_at
                """,
                (clean_code, digest(token), int(time.time()) + RESET_SECONDS),
            )
            return {
                "code": clean_code,
                "name": member[0],
                "mode": "reset",
                "reset_path": f"/member/reset?token={token}",
            }
        key = rotate_member_key(db, clean_code)
        return {
            "code": clean_code,
            "name": member[0],
            "mode": "key",
            "key": key,
            "valid_through": new_key_expiry(),
        }


@app.get("/api/staff/requests")
def staff_list_requests(_staff: dict = Depends(get_current_staff)):
    with open_db() as db:
        rows = db.execute(
            """
            SELECT id, kind, name, email, phone, city, goal, submitted, resolved, stage, trial_date, notes
            FROM enquiries
            ORDER BY resolved ASC, id DESC
            """
        ).fetchall()
    stage_counts = {stage: 0 for stage in ENQUIRY_STAGES}
    items = []
    open_count = 0
    for ident, kind, name, email, phone, city, goal, submitted, resolved, stage, trial_date, notes in rows:
        if not resolved:
            open_count += 1
        norm_stage = stage if stage in stage_counts else ("converted" if resolved else "new")
        stage_counts[norm_stage] += 1
        items.append(
            {
                "id": ident,
                "kind": kind,
                "name": name,
                "email": email,
                "phone": phone,
                "city": city,
                "goal": goal,
                "submitted": submitted,
                "resolved": bool(resolved),
                "stage": norm_stage,
                "trial_date": trial_date or "",
                "notes": notes or "",
            }
        )
    return {
        "open_count": open_count,
        "stage_counts": stage_counts,
        "requests": items,
    }


@app.patch("/api/staff/requests/{enquiry_id}/stage")
def staff_update_enquiry_stage(
    enquiry_id: int, payload: EnquiryStagePayload, _staff: dict = Depends(get_current_staff)
):
    resolved = 1 if payload.stage == "archived" else 0
    trial_date = payload.trial_date.strip()[:20]
    notes = payload.notes.strip()[:300]
    with open_db() as db, db:
        res = db.execute(
            "UPDATE enquiries SET stage = ?, trial_date = ?, notes = ?, resolved = ? WHERE id = ?",
            (payload.stage, trial_date, notes, resolved, enquiry_id),
        )
        if res.rowcount == 0:
            raise HTTPException(status_code=404, detail="Request not found.")
    return {"ok": True}


@app.post("/api/staff/requests/{enquiry_id}/resolve")
def staff_resolve_request(enquiry_id: int, payload: ResolveEnquiryPayload, _staff: dict = Depends(get_current_staff)):
    code = payload.code.strip().upper()
    member_name: str | None = None
    key: str | None = None
    kind: str | None = None
    error = ""

    try:
        with open_db() as db, db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT kind, name, email, phone FROM enquiries WHERE id = ? AND resolved = 0",
                (enquiry_id,),
            ).fetchone()
            if row is None:
                error = "This request has already been handled."
            else:
                kind = row[0]
                if kind == "signup":
                    resolved_plan = resolve_plan(db, plan_slug=payload.plan_slug, plan_name=payload.plan)
                    chosen_plan = resolved_plan["name"] if resolved_plan else payload.plan
                    plan, expires, due = parse_membership_details(chosen_plan, payload.expires, payload.payment_due)
                    if not CODE_PATTERN.fullmatch(code):
                        raise ValueError
                    start_s = (
                        date.fromisoformat(payload.start_date.strip()).isoformat()
                        if payload.start_date.strip()
                        else date.today().isoformat()
                    )
                    purchased_price = resolved_plan["price"] if resolved_plan else 0.0
                    plan_slug = resolved_plan["slug"] if resolved_plan else ""
                    db.execute("INSERT INTO members VALUES (?, ?, ?)", (code, row[1], expires))
                    db.execute(
                        """
                        INSERT INTO membership_settings (code, plan, payment_due, paused, start_date, purchased_price, plan_slug)
                        VALUES (?, ?, ?, 0, ?, ?, ?)
                        """,
                        (code, plan, due, start_s, purchased_price, plan_slug),
                    )
                    db.execute("INSERT INTO member_contacts VALUES (?, ?, ?)", (code, row[2], row[3]))
                    key = rotate_member_key(db, code)
                    member_name = row[1]
                db.execute("UPDATE enquiries SET resolved = 1, stage = 'converted' WHERE id = ?", (enquiry_id,))
    except ValueError:
        error = "Enter a valid member code, plan, and current or future expiry and payment dates."
    except sqlite3.IntegrityError:
        error = "That member code, email or phone is already in use."

    if error:
        return JSONResponse(status_code=409, content={"message": error})
    return {
        "resolved": True,
        "kind": kind,
        "code": code if member_name else None,
        "name": member_name,
        "key": key,
        "valid_through": new_key_expiry() if key else None,
    }


@app.post("/api/dev/login")
def dev_login(payload: StaffLoginPayload, response: Response, hk_dev: str | None = Cookie(default=None)):
    username = payload.username.strip().lower()
    password = payload.password
    previous = digest(hk_dev or "")
    now = int(time.time())
    token = secrets.token_urlsafe(32)

    with open_db() as db:
        account = db.execute(
            "SELECT password_hash FROM staff_accounts WHERE username = ? AND active = 1 AND role = 'super_admin'",
            (username,),
        ).fetchone()
        password_hash = account[0] if account else DUMMY_PASSWORD_HASH
        valid = verify_staff_password(password, password_hash) and account is not None
        if valid:
            with db:
                db.execute("DELETE FROM staff_account_sessions WHERE expires_at <= ? OR token_hash = ?", (now, previous))
                saved = db.execute(
                    """
                    INSERT INTO staff_account_sessions
                    SELECT ?, username, ? FROM staff_accounts
                    WHERE username = ? AND password_hash = ? AND active = 1 AND role = 'super_admin'
                    """,
                    (digest(token), now + SESSION_SECONDS, username, password_hash),
                )
                valid = saved.rowcount == 1

    if not valid:
        return JSONResponse(status_code=401, content={"message": "Invalid credentials."})

    set_session_cookie(response, DEV_COOKIE, token, SESSION_SECONDS)
    return {"username": username}


@app.post("/api/dev/logout")
def dev_logout(response: Response, hk_dev: str | None = Cookie(default=None)):
    if hk_dev:
        with open_db() as db, db:
            db.execute("DELETE FROM staff_account_sessions WHERE token_hash = ?", (digest(hk_dev),))
    clear_session_cookie(response, DEV_COOKIE)
    return {"ok": True}


@app.post("/api/dev/change-password")
def dev_change_password(payload: ChangePasswordPayload, dev: dict = Depends(require_dev_superadmin)):
    if not OWNER_MIN_LENGTH <= len(payload.new_password) <= 128:
        return JSONResponse(
            status_code=422,
            content={"message": f"Use a password of {OWNER_MIN_LENGTH} to 128 characters."},
        )
    with open_db() as db, db:
        row = db.execute("SELECT password_hash FROM staff_accounts WHERE username = ?", (dev["username"],)).fetchone()
        if not row or not verify_staff_password(payload.current_password, row[0]):
            return JSONResponse(status_code=401, content={"message": "Current password is incorrect."})
        db.execute(
            "UPDATE staff_accounts SET password_hash = ? WHERE username = ?",
            (hash_staff_password(payload.new_password), dev["username"]),
        )
    return {"message": "Superadmin password updated."}


@app.get("/api/dev/overview")
def dev_overview(dev: dict = Depends(require_dev_superadmin)):
    with open_db() as db:
        accounts = db.execute(
            "SELECT username, active FROM staff_accounts WHERE role = 'admin' ORDER BY username"
        ).fetchall()
        total_members = db.execute("SELECT count(*) FROM members").fetchone()[0]
        active_members = db.execute("SELECT count(*) FROM membership_status WHERE status = 'Active'").fetchone()[0]
        total_visits = db.execute("SELECT count(*) FROM visits").fetchone()[0]
        open_enquiries = db.execute("SELECT count(*) FROM enquiries WHERE resolved = 0").fetchone()[0]
        net_revenue = db.execute(
            "SELECT COALESCE(SUM(CASE WHEN status IN ('confirmed', 'refunded') THEN amount - refunded_amount ELSE 0 END), 0) FROM payments"
        ).fetchone()[0]
    return {
        "username": dev["username"],
        "accounts": [{"username": username, "active": bool(active)} for username, active in accounts],
        "system": {
            "total_members": total_members,
            "active_members": active_members,
            "total_visits": total_visits,
            "open_enquiries": open_enquiries,
            "total_revenue": float(net_revenue),
        },
    }


@app.get("/api/dev/revenue")
def dev_revenue_report(
    from_date: str = Query(default=""),
    to_date: str = Query(default=""),
    _dev: dict = Depends(require_dev_superadmin),
):
    today = date.today()
    start_s = from_date.strip() or today.replace(day=1).isoformat()
    end_s = to_date.strip() or today.isoformat()
    try:
        start_d = date.fromisoformat(start_s)
        end_d = date.fromisoformat(end_s)
        if end_d < start_d:
            raise ValueError
    except ValueError:
        return JSONResponse(status_code=422, content={"message": "Provide valid from_date and to_date ISO dates."})

    with open_db() as db:
        rows = db.execute(
            """
            SELECT p.id, p.code, COALESCE(m.name, p.code), p.amount, p.method, p.note, p.paid_at,
                   p.recorded_by, p.status, p.reference, p.kind, p.plan_name, p.plan_price_snapshot,
                   p.refunded_amount, p.refund_reason, p.refunded_at, p.refunded_by
            FROM payments p LEFT JOIN members m USING (code)
            WHERE substr(p.paid_at, 1, 10) BETWEEN ? AND ?
            ORDER BY p.id DESC
            """,
            (start_d.isoformat(), end_d.isoformat()),
        ).fetchall()
        daily = revenue_series(db, start_d.isoformat(), end_d.isoformat())

    confirmed_gross = 0.0
    confirmed_only = 0.0
    refunded_total = 0.0
    pending_amount = 0.0
    counts = {"confirmed": 0, "pending": 0, "refunded": 0}
    by_method: dict[str, dict] = {}
    by_plan: dict[str, dict] = {}
    items = []

    for row in rows:
        (
            pid,
            code,
            mname,
            amt,
            method,
            note,
            paid_at,
            recorded_by,
            pstatus,
            ref,
            kind,
            pname,
            psnap,
            ref_amt,
            ref_reason,
            ref_at,
            ref_by,
        ) = row
        f_amt = float(amt)
        f_ref = float(ref_amt)
        counts[pstatus] = counts.get(pstatus, 0) + 1
        if pstatus in ("confirmed", "refunded"):
            confirmed_gross += f_amt
            refunded_total += f_ref
            net_row = f_amt - f_ref
            if pstatus == "confirmed":
                confirmed_only += f_amt
            m_entry = by_method.setdefault(method, {"method": method, "net": 0.0, "count": 0})
            m_entry["net"] += net_row
            m_entry["count"] += 1
            plan_key = pname or "Unspecified"
            p_entry = by_plan.setdefault(plan_key, {"plan": plan_key, "net": 0.0, "count": 0})
            p_entry["net"] += net_row
            p_entry["count"] += 1
        elif pstatus == "pending":
            pending_amount += f_amt

        items.append(
            {
                "id": pid,
                "code": code,
                "name": mname,
                "amount": f_amt,
                "method": method,
                "note": note,
                "paid_at": paid_at[:16].replace("T", " "),
                "recorded_by": recorded_by,
                "status": pstatus,
                "reference": ref,
                "kind": kind,
                "plan_name": pname,
                "plan_price_snapshot": float(psnap),
                "refunded_amount": f_ref,
                "refund_reason": ref_reason,
                "refunded_at": ref_at[:16].replace("T", " ") if ref_at else "",
                "refunded_by": ref_by,
            }
        )

    net_collected = round(confirmed_gross - refunded_total, 2)
    return {
        "from_date": start_d.isoformat(),
        "to_date": end_d.isoformat(),
        "summary": {
            "confirmed_gross": round(confirmed_gross, 2),
            "confirmed_only": round(confirmed_only, 2),
            "refunded_total": round(refunded_total, 2),
            "net_collected": net_collected,
            "pending_amount": round(pending_amount, 2),
            "payment_count": len(items),
            "confirmed_count": counts["confirmed"],
            "pending_count": counts["pending"],
            "refunded_count": counts["refunded"],
        },
        "definitions": {
            "confirmed_gross": "Total gross amount of payments recorded as confirmed (including payments later refunded).",
            "refunded_total": "Total amount refunded across refunded transactions in the date window.",
            "net_collected": "Actual net revenue collected (confirmed_gross minus refunded_total).",
            "pending_amount": "Unconfirmed/pending payment promises not yet included in net_collected.",
        },
        "by_method": list(by_method.values()),
        "by_plan": list(by_plan.values()),
        "daily_series": daily,
        "payments": items,
    }


@app.post("/api/dev/payments/{payment_id}/refund")
def dev_refund_payment(payment_id: int, payload: RefundPaymentPayload, dev: dict = Depends(require_dev_superadmin)):
    reason = payload.reason.strip()[:160] or "Refund issued by owner"
    with open_db() as db, db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT amount, status FROM payments WHERE id = ?", (payment_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Payment not found.")
        amount, pstatus = float(row[0]), row[1]
        if pstatus == "refunded":
            return JSONResponse(status_code=409, content={"message": "Payment has already been refunded."})
        if pstatus != "confirmed":
            return JSONResponse(status_code=409, content={"message": "Only confirmed payments can be refunded."})

        ref_amt = amount if payload.refund_amount is None else float(payload.refund_amount)
        if not 0 < ref_amt <= amount:
            return JSONResponse(status_code=422, content={"message": f"Refund amount must be between 0 and {amount}."})

        db.execute(
            """
            UPDATE payments
            SET status = 'refunded', refunded_amount = ?, refund_reason = ?, refunded_at = ?, refunded_by = ?
            WHERE id = ?
            """,
            (round(ref_amt, 2), reason, datetime.now().isoformat(), dev["username"], payment_id),
        )
    return {"message": f"Refunded ₹{ref_amt:,.0f} on payment #{payment_id}."}


@app.post("/api/dev/team")
def dev_update_team(payload: StaffTeamPayload, _dev: dict = Depends(require_dev_superadmin)):
    username = payload.username.strip().lower()
    password = payload.password
    error = ""

    if not USERNAME_PATTERN.fullmatch(username) or username == "owner":
        error = "Use a username of 3 to 32 letters, numbers, dots, underscores or hyphens. The owner account is reserved."
    elif payload.action in {"create", "reset"} and not OWNER_MIN_LENGTH <= len(password) <= 128:
        error = f"Use a password of {OWNER_MIN_LENGTH} to 128 characters."

    if not error:
        password_hash = hash_staff_password(password) if payload.action in {"create", "reset"} else None
        with open_db() as db, db:
            db.execute("BEGIN IMMEDIATE")
            account = db.execute("SELECT role FROM staff_accounts WHERE username = ?", (username,)).fetchone()
            if payload.action == "create" and not account:
                db.execute("INSERT INTO staff_accounts VALUES (?, ?, 'admin', 1)", (username, password_hash))
            elif payload.action != "create" and account and account[0] == "admin":
                if payload.action == "reset":
                    db.execute("UPDATE staff_accounts SET password_hash = ? WHERE username = ?", (password_hash, username))
                else:
                    db.execute("UPDATE staff_accounts SET active = ? WHERE username = ?", (int(payload.action == "enable"), username))
                db.execute("DELETE FROM staff_account_sessions WHERE username = ?", (username,))
            else:
                error = "The username is already in use or the admin account cannot be found."

    if error:
        return JSONResponse(status_code=422, content={"message": error})
    return {"ok": True}


@app.post("/api/member/login")
def member_login(payload: MemberLoginPayload, response: Response, hk_member: str | None = Cookie(default=None)):
    identifier = payload.identifier.strip()
    key = payload.key
    token = secrets.token_urlsafe(32)
    now = int(time.time())

    with open_db() as db:
        db.execute("BEGIN IMMEDIATE")
        candidates = db.execute(
            """
            SELECT member_access.code, key_hash, valid_through, status
            FROM member_access
            JOIN member_key_cycles USING (code)
            JOIN membership_status USING (code)
            LEFT JOIN member_contacts USING (code)
            WHERE member_access.code = ? OR email = ? OR phone = ?
            """,
            (identifier.upper(), identifier.lower(), normalize_phone(identifier)),
        ).fetchall()
        key_hash = digest(key)
        access = next((row for row in candidates if hmac.compare_digest(row[1], key_hash)), None)
        expired = bool(access and access[2] < date.today().isoformat())
        blocked = membership_block_reason(access[3]) if access else ""
        if access and not expired and not blocked:
            db.execute("DELETE FROM member_sessions WHERE expires_at <= ?", (now,))
            if hk_member:
                db.execute("DELETE FROM member_sessions WHERE token_hash = ?", (digest(hk_member),))
            db.execute("INSERT INTO member_sessions VALUES (?, ?, ?)", (digest(token), access[0], now + SESSION_SECONDS))
        db.commit()

    if blocked:
        return JSONResponse(status_code=403, content={"message": blocked})
    if expired:
        return JSONResponse(
            status_code=403,
            content={"message": "Your access key expired. Ask the front desk for a reset link."},
        )
    if not access:
        return JSONResponse(status_code=401, content={"message": "The sign-in details are incorrect."})

    set_session_cookie(response, MEMBER_COOKIE, token, SESSION_SECONDS)
    return {"ok": True}


@app.post("/api/member/logout")
def member_logout(response: Response, hk_member: str | None = Cookie(default=None)):
    if hk_member:
        with open_db() as db, db:
            db.execute("DELETE FROM member_sessions WHERE token_hash = ?", (digest(hk_member),))
    clear_session_cookie(response, MEMBER_COOKIE)
    return {"ok": True}


@app.get("/api/member/me")
def member_me(member=Depends(require_active_member)):
    code, name, expires, plan, payment_due, valid_through, status, start_date, purchased_price, plan_slug = member
    today = date.today()
    days_until_expiry = (date.fromisoformat(expires) - today).days

    with open_db() as db, db:
        visits = db.execute(
            "SELECT day, checked_at FROM visits WHERE code = ? ORDER BY day DESC LIMIT 100",
            (code,),
        ).fetchall()
        total_visits = db.execute("SELECT count(*) FROM visits WHERE code = ?", (code,)).fetchone()[0]
        chart = attendance_series(db, code)
        streak = compute_member_streak(db, code)
        workout_rows = db.execute(
            """
            SELECT id, day, title, exercises, duration_min, feeling
            FROM workout_logs WHERE code = ? ORDER BY day DESC, id DESC LIMIT 20
            """,
            (code,),
        ).fetchall()
        booking_rows = db.execute(
            """
            SELECT b.id, b.class_id, c.title, c.coach, c.start_time, b.session_date
            FROM class_bookings b JOIN gym_classes c ON c.id = b.class_id
            WHERE b.code = ? AND b.session_date >= ?
            ORDER BY b.session_date ASC, c.start_time ASC
            """,
            (code, today.isoformat()),
        ).fetchall()
        payment_rows = db.execute(
            """
            SELECT id, amount, method, note, paid_at, status, reference, plan_name, refunded_amount
            FROM payments WHERE code = ? ORDER BY id DESC LIMIT 20
            """,
            (code,),
        ).fetchall()
        contact_row = db.execute("SELECT email, phone FROM member_contacts WHERE code = ?", (code,)).fetchone()
        allowed_audiences = ("all", "active", "expiring") if days_until_expiry <= 7 else ("all", "active")
        placeholders = ",".join("?" for _ in allowed_audiences)
        ann_rows = db.execute(
            f"""
            SELECT id, title, body, audience, created_at FROM announcements
            WHERE active = 1 AND audience IN ({placeholders})
            ORDER BY id DESC LIMIT 10
            """,
            allowed_audiences,
        ).fetchall()
        msg_rows = db.execute(
            """
            SELECT id, kind, title, body, channel, read_at, created_at
            FROM member_messages WHERE code = ? ORDER BY id DESC LIMIT 25
            """,
            (code,),
        ).fetchall()
        qr_payload = build_member_qr_payload(db, code, PORTAL_PUBLIC_URL, GYM_NAME)

    email = contact_row[0] if contact_row else ""
    phone = contact_row[1] if contact_row else ""
    days_left = (date.fromisoformat(valid_through) - today).days
    unread_count = sum(1 for r in msg_rows if not r[5])

    return {
        "code": code,
        "name": name,
        "email": email,
        "phone": phone,
        "profile_complete": bool(email and phone and streak.get("fitness_goal")),
        "qr_payload": qr_payload,
        "start_date": start_date,
        "expires": expires,
        "days_until_expiry": days_until_expiry,
        "plan": plan,
        "plan_slug": plan_slug,
        "purchased_price": float(purchased_price),
        "payment_due": payment_due,
        "valid_through": valid_through,
        "status": "Active" if expires >= today.isoformat() else "Expired",
        "key_renewal_reminder": days_left <= 7,
        "total_visits": total_visits,
        "last_visit": visits[0][0] if visits else None,
        "chart": chart,
        "streak": streak,
        "visits": [{"day": day, "time": at[11:16]} for day, at in visits],
        "workouts": [
            {
                "id": wid,
                "day": day,
                "title": title,
                "exercises": exercises,
                "duration_min": dur,
                "feeling": feeling,
            }
            for wid, day, title, exercises, dur, feeling in workout_rows
        ],
        "bookings": [
            {
                "id": bid,
                "class_id": cid,
                "title": title,
                "coach": coach,
                "start_time": stime,
                "session_date": sdate,
            }
            for bid, cid, title, coach, stime, sdate in booking_rows
        ],
        "payments": [
            {
                "id": pid,
                "amount": float(amt),
                "method": method,
                "note": note,
                "paid_at": paid_at[:10],
                "status": pstatus,
                "reference": ref,
                "plan_name": pname,
                "refunded_amount": float(ref_amt),
            }
            for pid, amt, method, note, paid_at, pstatus, ref, pname, ref_amt in payment_rows
        ],
        "announcements": [
            {"id": aid, "title": title, "body": body, "audience": aud, "created_at": at[:10]}
            for aid, title, body, aud, at in ann_rows
        ],
        "messages": [
            {
                "id": mid,
                "kind": mkind,
                "title": mtitle,
                "body": mbody,
                "channel": mchan,
                "read": bool(mread),
                "created_at": mat[:16].replace("T", " "),
            }
            for mid, mkind, mtitle, mbody, mchan, mread, mat in msg_rows
        ],
        "unread_messages_count": unread_count,
        "supported_message_channels": list(SUPPORTED_MESSAGE_CHANNELS),
    }


@app.post("/api/member/messages/{msg_id}/read")
def member_mark_message_read(msg_id: int, member=Depends(require_active_member)):
    code = member[0]
    with open_db() as db, db:
        res = db.execute(
            "UPDATE member_messages SET read_at = ? WHERE id = ? AND code = ? AND read_at = ''",
            (datetime.now().isoformat(), msg_id, code),
        )
        if res.rowcount == 0:
            exists = db.execute("SELECT 1 FROM member_messages WHERE id = ? AND code = ?", (msg_id, code)).fetchone()
            if not exists:
                raise HTTPException(status_code=404, detail="Message not found.")
    return {"ok": True}


@app.put("/api/member/goal")
def member_update_goal(payload: MemberGoalPayload, member=Depends(require_active_member)):
    code = member[0]
    if not 1 <= payload.weekly_target <= 7:
        return JSONResponse(status_code=422, content={"message": "Weekly target must be between 1 and 7 days."})
    focus = payload.focus.strip()[:80] or "Strength & Conditioning"
    with open_db() as db, db:
        db.execute(
            """
            INSERT INTO member_goals (code, weekly_target, focus) VALUES (?, ?, ?)
            ON CONFLICT(code) DO UPDATE SET weekly_target = excluded.weekly_target, focus = excluded.focus
            """,
            (code, payload.weekly_target, focus),
        )
    return {"ok": True}


@app.put("/api/member/profile")
def member_update_profile(payload: MemberProfilePayload, member=Depends(require_active_member)):
    code = member[0]
    name = payload.name.strip()
    email = payload.email.strip().lower()
    phone_raw = payload.phone.strip()
    phone = normalize_phone(phone_raw) if phone_raw else ""
    focus = payload.focus.strip()[:80] or "Strength & Conditioning"
    fitness_goal = payload.fitness_goal.strip()[:160]
    emergency_contact = payload.emergency_contact.strip()[:80]

    if not 1 <= len(name) <= 80:
        return JSONResponse(status_code=422, content={"message": "Enter your name (up to 80 characters)."})
    if email and (len(email) > 120 or not EMAIL_PATTERN.fullmatch(email)):
        return JSONResponse(status_code=422, content={"message": "Enter a valid email address."})
    if phone_raw and not phone:
        return JSONResponse(status_code=422, content={"message": "Enter a valid 10-digit Indian mobile number."})
    if not 1 <= payload.weekly_target <= 7:
        return JSONResponse(status_code=422, content={"message": "Weekly target must be between 1 and 7 days."})

    try:
        with open_db() as db, db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("UPDATE members SET name = ? WHERE code = ?", (name, code))
            if email or phone:
                existing = db.execute("SELECT email, phone FROM member_contacts WHERE code = ?", (code,)).fetchone()
                final_email = email or (existing[0] if existing else f"{code.lower()}@member.local")
                final_phone = phone or (existing[1] if existing else f"+9100000{code[-5:].zfill(5)}")
                db.execute(
                    """
                    INSERT INTO member_contacts (code, email, phone) VALUES (?, ?, ?)
                    ON CONFLICT(code) DO UPDATE SET email = excluded.email, phone = excluded.phone
                    """,
                    (code, final_email, final_phone),
                )
            db.execute(
                """
                INSERT INTO member_goals (code, weekly_target, focus, fitness_goal, emergency_contact)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(code) DO UPDATE SET
                    weekly_target = excluded.weekly_target,
                    focus = excluded.focus,
                    fitness_goal = excluded.fitness_goal,
                    emergency_contact = excluded.emergency_contact
                """,
                (code, payload.weekly_target, focus, fitness_goal, emergency_contact),
            )
    except sqlite3.IntegrityError:
        return JSONResponse(status_code=409, content={"message": "That email or phone is already linked to another member."})

    return {"message": "Profile updated."}


@app.post("/api/member/workouts", status_code=201)
def member_add_workout(payload: WorkoutLogPayload, member=Depends(require_active_member)):
    code = member[0]
    title = payload.title.strip()[:80]
    exercises = payload.exercises.strip()[:400]
    feeling = payload.feeling.strip() if payload.feeling.strip() in WORKOUT_FEELINGS else "Strong"
    if not title or not exercises:
        return JSONResponse(status_code=422, content={"message": "Enter a workout title and exercises."})
    if not 5 <= payload.duration_min <= 300:
        return JSONResponse(status_code=422, content={"message": "Duration must be between 5 and 300 minutes."})
    try:
        day = date.fromisoformat(payload.day.strip() or date.today().isoformat()).isoformat()
    except ValueError:
        return JSONResponse(status_code=422, content={"message": "Enter a valid workout date."})

    with open_db() as db, db:
        db.execute(
            """
            INSERT INTO workout_logs (code, day, title, exercises, duration_min, feeling, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (code, day, title, exercises, payload.duration_min, feeling, datetime.now().isoformat()),
        )
    return {"ok": True}


@app.delete("/api/member/workouts/{workout_id}")
def member_delete_workout(workout_id: int, member=Depends(require_active_member)):
    code = member[0]
    with open_db() as db, db:
        res = db.execute("DELETE FROM workout_logs WHERE id = ? AND code = ?", (workout_id, code))
        if res.rowcount == 0:
            raise HTTPException(status_code=404, detail="Workout log not found.")
    return {"ok": True}


@app.post("/api/member/bookings", status_code=201)
def member_book_class(payload: ClassBookingPayload, member=Depends(require_active_member)):
    code = member[0]
    try:
        sdate = date.fromisoformat(payload.session_date.strip() or date.today().isoformat())
    except ValueError:
        return JSONResponse(status_code=422, content={"message": "Enter a valid session date."})
    if sdate < date.today():
        return JSONResponse(status_code=422, content={"message": "Choose today or a future date."})

    with open_db() as db, db:
        db.execute("BEGIN IMMEDIATE")
        cls = db.execute(
            "SELECT title, capacity FROM gym_classes WHERE id = ? AND active = 1",
            (payload.class_id,),
        ).fetchone()
        if not cls:
            raise HTTPException(status_code=404, detail="Class not found.")
        already = db.execute(
            "SELECT 1 FROM class_bookings WHERE class_id = ? AND code = ? AND session_date = ?",
            (payload.class_id, code, sdate.isoformat()),
        ).fetchone()
        if already:
            return JSONResponse(status_code=409, content={"message": "You have already booked this session."})
        booked = db.execute(
            "SELECT count(*) FROM class_bookings WHERE class_id = ? AND session_date = ?",
            (payload.class_id, sdate.isoformat()),
        ).fetchone()[0]
        if booked >= cls[1]:
            return JSONResponse(status_code=409, content={"message": "This session is full."})
        try:
            db.execute(
                "INSERT INTO class_bookings (class_id, code, session_date, booked_at) VALUES (?, ?, ?, ?)",
                (payload.class_id, code, sdate.isoformat(), datetime.now().isoformat()),
            )
        except sqlite3.IntegrityError:
            return JSONResponse(status_code=409, content={"message": "You have already booked this session."})
    return {"message": f"Booked {cls[0]} on {sdate.isoformat()}."}


@app.delete("/api/member/bookings/{booking_id}")
def member_cancel_booking(booking_id: int, member=Depends(require_active_member)):
    code = member[0]
    with open_db() as db, db:
        res = db.execute("DELETE FROM class_bookings WHERE id = ? AND code = ?", (booking_id, code))
        if res.rowcount == 0:
            raise HTTPException(status_code=404, detail="Booking not found.")
    return {"ok": True}


@app.post("/api/member/rotate")
def member_rotate(response: Response, hk_member: str | None = Cookie(default=None)):
    with open_db() as db, db:
        db.execute("BEGIN IMMEDIATE")
        row = fetch_member_session(db, hk_member)
        if not row or row[6] != "Active" or row[5] < date.today().isoformat():
            return JSONResponse(
                status_code=401,
                content={"message": "Sign in again or contact staff for a reset link."},
            )
        key = rotate_member_key(db, row[0])
    clear_session_cookie(response, MEMBER_COOKIE)
    return {"key": key, "valid_through": new_key_expiry()}


@app.get("/api/member/reset")
def member_reset_check(token: str = Query(default="")):
    with open_db() as db:
        valid = db.execute(
            "SELECT 1 FROM member_resets WHERE token_hash = ? AND expires_at > ?",
            (digest(token), int(time.time())),
        ).fetchone()
    if not valid:
        return JSONResponse(
            status_code=410,
            content={"valid": False, "message": "This link is invalid or has expired. Ask the front desk for a new one."},
        )
    return {"valid": True}


@app.post("/api/member/reset")
def member_reset(payload: MemberResetPayload, response: Response):
    with open_db() as db, db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute(
            "SELECT code FROM member_resets WHERE token_hash = ? AND expires_at > ?",
            (digest(payload.token), int(time.time())),
        ).fetchone()
        key = rotate_member_key(db, row[0]) if row else None
    if not key:
        return JSONResponse(
            status_code=410,
            content={"message": "This link is invalid or has expired. Ask the front desk for a new one."},
        )
    clear_session_cookie(response, MEMBER_COOKIE)
    return {"key": key, "valid_through": new_key_expiry()}
