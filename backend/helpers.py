import json
import re
import secrets
import socket
from datetime import date, datetime, timedelta, timezone
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

GYM_TZ = ZoneInfo("Asia/Kolkata")


def gym_today() -> date:
    """Current calendar date in the gym's operating timezone (IST / Asia/Kolkata)."""
    return datetime.now(GYM_TZ).date()


def format_gym_time(dt: datetime) -> str:
    """Format a timestamp as HH:MM in the gym's operating timezone (IST / Asia/Kolkata)."""
    aware = dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt
    return aware.astimezone(GYM_TZ).strftime("%H:%M")

from fastapi import HTTPException, Request
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from audit import log_audit
from config import get_settings
from email_service import send_templated_email
from models import Gym, MemberMessage, Membership, MembershipPlan, OneTimeToken, Payment, ScannerDevice, User, Visit
from security import revoke_all_user_sessions, sha256_hex, utcnow

EMAIL_PATTERN = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
CODE_PATTERN = re.compile(r"[A-Z0-9-]{2,20}")
SLUG_PATTERN = re.compile(r"[a-z0-9][a-z0-9-]{1,60}")


def normalize_phone(value: str) -> str:
    digits = re.sub(r"[ ()+-]", "", value or "")
    if re.fullmatch(r"[6-9][0-9]{9}", digits):
        return "+91" + digits
    if re.fullmatch(r"91[6-9][0-9]{9}", digits):
        return "+" + digits
    if re.fullmatch(r"[1-9][0-9]{7,14}", digits):
        return "+" + digits
    return ""


def compute_effective_membership_status(m: Membership, today: date | None = None) -> str:
    d = today or gym_today()
    if m.paused or m.status == "PAUSED":
        return "PAUSED"
    if m.start_date > d:
        return "NOT_STARTED"
    if m.expires_at < d:
        return "EXPIRED"
    if m.payment_due_at < d:
        return "OVERDUE"
    return "ACTIVE"


def serialize_plan(plan: MembershipPlan) -> dict:
    try:
        benefits = json.loads(plan.benefits_json) if plan.benefits_json else []
    except json.JSONDecodeError:
        benefits = []
    return {
        "id": plan.id,
        "gym_id": plan.gym_id,
        "slug": plan.slug,
        "name": plan.name,
        "description": plan.description,
        "price": float(plan.price),
        "billing_period": plan.billing_period,
        "duration_days": plan.duration_days,
        "benefits": benefits if isinstance(benefits, list) else [],
        "popular": bool(plan.popular),
        "available": bool(plan.available),
        "sort_order": plan.sort_order,
        "updated_at": plan.updated_at.isoformat() if plan.updated_at else "",
    }


def attendance_series(db: Session, *, gym_id: int | None = None, user_id: int | None = None) -> list[dict]:
    today = gym_today()
    days = [today - timedelta(days=offset) for offset in range(6, -1, -1)]
    stmt = select(Visit.visit_day, func.count(Visit.id)).where(Visit.visit_day.between(days[0], today))
    if gym_id is not None:
        stmt = stmt.where(Visit.gym_id == gym_id)
    if user_id is not None:
        stmt = stmt.where(Visit.user_id == user_id)
    rows = db.execute(stmt.group_by(Visit.visit_day)).all()
    counts = {d: int(c) for d, c in rows}
    return [
        {
            "day": day.isoformat(),
            "weekday": f"{day:%a}",
            "date_label": f"{day:%d %b}",
            "count": counts.get(day, 0),
        }
        for day in days
    ]


def peak_hours_series(db: Session, *, gym_id: int | None = None) -> list[dict]:
    stmt = select(Visit.checked_at)
    if gym_id is not None:
        stmt = stmt.where(Visit.gym_id == gym_id)
    rows = db.execute(stmt).scalars().all()
    counts: dict[str, int] = {}
    for dt in rows:
        hr = f"{dt.astimezone(GYM_TZ):%H}" if dt.tzinfo else f"{dt.replace(tzinfo=timezone.utc).astimezone(GYM_TZ):%H}"
        counts[hr] = counts.get(hr, 0) + 1
    buckets = [
        ("05-08", "5–8 AM", ("05", "06", "07", "08")),
        ("09-12", "9–12 PM", ("09", "10", "11", "12")),
        ("13-16", "1–4 PM", ("13", "14", "15", "16")),
        ("17-20", "5–8 PM", ("17", "18", "19", "20")),
        ("21-23", "9–11 PM", ("21", "22", "23")),
    ]
    return [{"slot": s, "label": lbl, "count": sum(counts.get(h, 0) for h in hrs)} for s, lbl, hrs in buckets]


def compute_user_streak(db: Session, user: User) -> dict:
    today = gym_today()
    week_start = today - timedelta(days=today.weekday())
    month_start = today.replace(day=1)

    visits_week = int(
        db.execute(
            select(func.count(Visit.id)).where(Visit.user_id == user.id, Visit.visit_day >= week_start)
        ).scalar_one()
    )
    visits_month = int(
        db.execute(
            select(func.count(Visit.id)).where(Visit.user_id == user.id, Visit.visit_day >= month_start)
        ).scalar_one()
    )
    visit_days = db.execute(
        select(Visit.visit_day).where(Visit.user_id == user.id).order_by(Visit.visit_day.desc())
    ).scalars().all()

    week_counts: dict[date, int] = {}
    for d in visit_days:
        wk = d - timedelta(days=d.weekday())
        week_counts[wk] = week_counts.get(wk, 0) + 1

    week_streak = 0
    cursor = week_start
    if week_counts.get(cursor, 0) == 0:
        cursor = week_start - timedelta(days=7)
    while week_counts.get(cursor, 0) > 0:
        week_streak += 1
        cursor -= timedelta(days=7)

    return {
        "visits_this_week": visits_week,
        "visits_this_month": visits_month,
        "weekly_target": user.weekly_target,
        "focus": user.training_focus,
        "fitness_goal": user.fitness_goal,
        "emergency_contact": user.emergency_contact,
        "week_streak": week_streak,
    }


def issue_password_reset_for_user(
    db: Session,
    *,
    target_user: User,
    actor_user_id: int,
    gym: Gym | None,
    revoke_reason: str,
    request: Request | None = None,
) -> tuple[str, bool]:
    """Invalidate old reset tokens, create a single-use 30m token, revoke active sessions, audit, and email user."""
    if target_user.status != "ACTIVE":
        raise HTTPException(
            status_code=400,
            detail="Only ACTIVE accounts can receive a password reset link. Approve or activate the account first.",
        )
    settings = get_settings()
    now = utcnow()
    db.execute(
        update(OneTimeToken)
        .where(
            OneTimeToken.user_id == target_user.id,
            OneTimeToken.purpose == "PASSWORD_RESET",
            OneTimeToken.used_at.is_(None),
        )
        .values(used_at=now)
    )
    raw = secrets.token_urlsafe(32)
    db.add(
        OneTimeToken(
            user_id=target_user.id,
            purpose="PASSWORD_RESET",
            token_hash=sha256_hex(raw),
            expires_at=now + timedelta(minutes=30),
            created_at=now,
        )
    )
    revoke_all_user_sessions(db, target_user.id, revoke_reason)
    log_audit(
        db,
        "PASSWORD_RESET",
        actor_user_id=actor_user_id,
        target_user_id=target_user.id,
        gym_id=target_user.gym_id,
        request=request,
    )
    db.commit()

    email_sent = send_templated_email(
        target_user.email,
        "password_reset",
        {
            "app_name": gym.name if gym else settings.gym_name,
            "full_name": target_user.full_name,
            "expiry_minutes": "30",
            "action_url": f"{settings.app_base_url}/reset-password?token={raw}",
        },
        gym=gym,
        reply_to=settings.initial_super_admin_email if target_user.gym_id is None else None,
    )
    return raw, email_sent


def transition_user_account_status(
    db: Session,
    *,
    user: User,
    new_status: str,
    actor_user_id: int,
    gym: Gym | None,
    reason: str = "",
    default_reason: str = "Updated by administrator",
    revoke_prefix: str = "account",
    request: Request | None = None,
) -> dict[str, object]:
    """Approve PENDING accounts or suspend/deactivate/reactivate existing accounts with single-use setup emails."""
    settings = get_settings()
    prev_status = user.status
    user.status = new_status
    if new_status in {"SUSPENDED", "DEACTIVATED"}:
        revoke_all_user_sessions(db, user.id, f"{revoke_prefix}_{new_status.lower()}")

    is_approval = prev_status == "PENDING" and new_status == "ACTIVE"
    setup_token: str | None = None
    setup_path: str | None = None
    now = utcnow()

    if is_approval:
        if not user.password_hash:
            db.execute(
                update(OneTimeToken)
                .where(
                    OneTimeToken.user_id == user.id,
                    OneTimeToken.purpose.in_(("PASSWORD_SETUP", "INVITATION")),
                    OneTimeToken.used_at.is_(None),
                )
                .values(used_at=now)
            )
            setup_token = secrets.token_urlsafe(32)
            db.add(
                OneTimeToken(
                    user_id=user.id,
                    purpose="PASSWORD_SETUP",
                    token_hash=sha256_hex(setup_token),
                    expires_at=now + timedelta(hours=24),
                    created_at=now,
                )
            )
            setup_path = f"/set-password?token={setup_token}"
        action = "ACCOUNT_APPROVED"
    else:
        action = f"ACCOUNT_{new_status if new_status != 'ACTIVE' else 'REACTIVATED'}"

    log_audit(
        db,
        action,
        actor_user_id=actor_user_id,
        target_user_id=user.id,
        gym_id=user.gym_id,
        request=request,
        metadata={"reason": reason, "from_status": prev_status, "to_status": new_status},
    )
    db.commit()

    reply_to = settings.initial_super_admin_email if user.gym_id is None else None
    app_name = gym.name if gym else settings.gym_name
    email_sent = False
    if is_approval and setup_token:
        email_sent = send_templated_email(
            user.email,
            "account_approved",
            {
                "app_name": app_name,
                "full_name": user.full_name,
                "action_url": f"{settings.app_base_url}/set-password?token={setup_token}",
            },
            gym=gym,
            reply_to=reply_to,
        )
    else:
        tpl = {"SUSPENDED": "account_suspended", "DEACTIVATED": "account_deactivated", "ACTIVE": "account_reactivated"}[
            new_status
        ]
        email_sent = send_templated_email(
            user.email,
            tpl,
            {
                "app_name": app_name,
                "full_name": user.full_name,
                "reason": reason or default_reason,
                "action_url": f"{settings.app_base_url}/login",
            },
            gym=gym,
            reply_to=reply_to,
        )
    return {"status": user.status, "approved": is_approval, "setup_path": setup_path, "email_sent": email_sent}


def permanently_delete_user(
    db: Session,
    *,
    target_user: User,
    actor_user_id: int,
    request: Request | None = None,
) -> dict[str, object]:
    """Permanently delete a user and restricted child records while logging an audit summary."""
    deleted_id = target_user.id
    deleted_email = target_user.email
    deleted_role = target_user.role
    deleted_gym_id = target_user.gym_id
    deleted_code = target_user.member_code or f"USR-{deleted_id}"

    revoke_all_user_sessions(db, deleted_id, "account_deleted")
    db.execute(delete(Payment).where(Payment.user_id == deleted_id))
    db.execute(delete(Membership).where(Membership.user_id == deleted_id))
    db.execute(delete(User).where(User.id == deleted_id))
    db.expire_all()

    log_audit(
        db,
        "ACCOUNT_DELETED",
        actor_user_id=actor_user_id,
        target_user_id=None,
        gym_id=deleted_gym_id,
        resource_type="user",
        resource_id=deleted_id,
        request=request,
        metadata={
            "deleted_user_id": deleted_id,
            "deleted_email": deleted_email,
            "deleted_role": deleted_role,
            "member_code": deleted_code,
        },
    )
    db.commit()
    return {
        "deleted_user_id": deleted_id,
        "deleted_email": deleted_email,
        "deleted_role": deleted_role,
    }


def permanently_delete_gym(
    db: Session,
    *,
    gym: Gym,
    actor_user_id: int,
    request: Request | None = None,
) -> dict[str, object]:
    """Permanently delete a gym and all tenant-scoped records while keeping Super Admin accounts intact."""
    gym_id = gym.id
    gym_name = gym.name
    gym_slug = gym.slug

    gym_user_ids = db.execute(select(User.id).where(User.gym_id == gym_id)).scalars().all()
    for uid in gym_user_ids:
        revoke_all_user_sessions(db, uid, "gym_deleted")

    db.execute(delete(Payment).where(Payment.gym_id == gym_id))
    db.execute(delete(Membership).where(Membership.gym_id == gym_id))
    db.execute(delete(ScannerDevice).where(ScannerDevice.gym_id == gym_id))
    db.execute(delete(User).where(User.gym_id == gym_id))
    db.execute(delete(Gym).where(Gym.id == gym_id))
    db.expire_all()

    log_audit(
        db,
        "GYM_DELETED",
        actor_user_id=actor_user_id,
        gym_id=None,
        resource_type="gym",
        resource_id=gym_id,
        request=request,
        metadata={
            "deleted_gym_id": gym_id,
            "deleted_gym_name": gym_name,
            "deleted_gym_slug": gym_slug,
            "deleted_users_count": len(gym_user_ids),
        },
    )
    db.commit()
    return {
        "deleted_gym_id": gym_id,
        "deleted_gym_name": gym_name,
        "deleted_users_count": len(gym_user_ids),
    }


def detect_local_lan_ip() -> str:
    """Best-effort detection of the host's LAN IPv4 address for local Wi-Fi phone testing."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("10.255.255.255", 1))
        ip = sock.getsockname()[0]
        if ip and not ip.startswith("127."):
            return ip
    except OSError:
        return ""
    finally:
        sock.close()
    return ""


def _resolve_safe_pairing_base_url(
    *,
    requested_base_url: str = "",
    request: Request | None = None,
) -> str:
    settings = get_settings()
    base_url = settings.app_base_url.rstrip("/")

    candidate = (requested_base_url or "").strip().rstrip("/")
    if not candidate and request is not None:
        candidate = (request.headers.get("origin") or "").strip().rstrip("/")

    if candidate:
        parsed = urlparse(candidate)
        host = (parsed.hostname or "").lower()
        if parsed.scheme in {"http", "https"} and host and not parsed.username and not parsed.password and not parsed.path and not parsed.query:
            if settings.is_production:
                if parsed.scheme == "https" and (candidate in settings.cors_allowed_origins or candidate == base_url):
                    base_url = candidate
            else:
                base_url = candidate

    if not settings.is_production:
        parsed_base = urlparse(base_url)
        if (parsed_base.hostname or "").lower() in {"localhost", "127.0.0.1"}:
            lan_ip = detect_local_lan_ip()
            if lan_ip:
                port = f":{parsed_base.port}" if parsed_base.port else ""
                base_url = f"{parsed_base.scheme}://{lan_ip}{port}"
    return base_url


def dispatch_scanner_pairing_email(
    *,
    device: ScannerDevice,
    gym: Gym | None,
    raw_pairing_token: str,
    target_email: str = "",
    public_base_url: str = "",
    request: Request | None = None,
) -> dict[str, str]:
    """Build a safe scanner pairing URL and optionally email it to a target device inbox."""
    settings = get_settings()
    base_url = _resolve_safe_pairing_base_url(requested_base_url=public_base_url, request=request)
    pairing_url = f"{base_url}/scanner?token={raw_pairing_token}"

    clean_email = (target_email or "").strip().lower()[:160]
    if clean_email:
        if not EMAIL_PATTERN.fullmatch(clean_email):
            raise HTTPException(status_code=422, detail="Enter a valid recipient email address.")
        gym_name = gym.name if gym else settings.gym_name
        send_templated_email(
            clean_email,
            "scanner_pairing",
            {
                "app_name": gym_name,
                "gym_name": gym_name,
                "device_name": device.device_name,
                "device_identifier": device.device_identifier,
                "expiry_minutes": "15",
                "action_url": pairing_url,
            },
            gym=gym,
        )
    return {"pairing_url": pairing_url, "emailed_to": clean_email}


PENDING_PAYMENT_GRACE_DAYS = 7


def compute_payment_summaries_for_users(
    db: Session,
    memberships_by_user: dict[int, Membership | None],
    today: date | None = None,
) -> dict[int, dict[str, object]]:
    """Compute plan price, paid amount, pending balance, 7-day grace deadline, and status per user."""
    cur_day = today or gym_today()
    user_ids = list(memberships_by_user.keys())
    payments_by_user: dict[int, list[Payment]] = {uid: [] for uid in user_ids}
    if user_ids:
        rows = (
            db.execute(select(Payment).where(Payment.user_id.in_(user_ids)).order_by(Payment.id.asc()))
            .scalars()
            .all()
        )
        for p in rows:
            payments_by_user.setdefault(p.user_id, []).append(p)

    summaries: dict[int, dict[str, object]] = {}
    for uid in user_ids:
        m = memberships_by_user.get(uid)
        plan_amount = round(float(m.purchased_price), 2) if m else 0.0
        u_payments = payments_by_user.get(uid, [])

        # Reset cycle summation at the most recent confirmed/refunded renewal payment
        cycle_start = 0
        for idx, p in enumerate(u_payments):
            if p.kind == "renewal" and p.status in {"confirmed", "refunded"}:
                cycle_start = idx
        cycle_payments = u_payments[cycle_start:]

        paid_amount = 0.0
        unconfirmed_amount = 0.0
        original_payment_date: date | None = None
        for p in cycle_payments:
            if p.status in {"confirmed", "refunded"}:
                net_p = max(0.0, float(p.amount) - float(p.refunded_amount))
                paid_amount += net_p
                if net_p > 0 and p.paid_at is not None:
                    p_day = p.paid_at.date()
                    if original_payment_date is None or p_day < original_payment_date:
                        original_payment_date = p_day
            elif p.status == "pending":
                unconfirmed_amount += float(p.amount)

        paid_amount = round(paid_amount, 2)
        unconfirmed_amount = round(unconfirmed_amount, 2)
        pending_amount = round(max(0.0, plan_amount - paid_amount), 2)

        if m is None:
            payment_status = "NONE"
        elif plan_amount <= 0:
            payment_status = "PAID"
        elif pending_amount <= 0.009:
            payment_status = "PAID"
            pending_amount = 0.0
        elif paid_amount > 0:
            payment_status = "PARTIAL"
        else:
            payment_status = "PENDING"

        grace_deadline: date | None = None
        grace_days_left: int | None = None
        grace_expired = False
        if payment_status == "PARTIAL" and original_payment_date is not None:
            grace_deadline = original_payment_date + timedelta(days=PENDING_PAYMENT_GRACE_DAYS)
            grace_days_left = (grace_deadline - cur_day).days
            grace_expired = cur_day > grace_deadline
        elif payment_status == "PENDING" and m is not None and m.payment_due_at is not None:
            grace_deadline = m.payment_due_at
            grace_days_left = (grace_deadline - cur_day).days
            grace_expired = cur_day > grace_deadline

        summaries[uid] = {
            "plan_amount": plan_amount,
            "paid_amount": paid_amount,
            "pending_amount": pending_amount,
            "unconfirmed_amount": unconfirmed_amount,
            "payment_status": payment_status,
            "original_payment_date": original_payment_date.isoformat() if original_payment_date else None,
            "grace_deadline": grace_deadline.isoformat() if grace_deadline else None,
            "grace_days_left": grace_days_left,
            "grace_expired": grace_expired,
        }
    return summaries


def compute_membership_payment_summary(
    db: Session,
    *,
    user_id: int,
    membership: Membership | None,
    today: date | None = None,
) -> dict[str, object]:
    """Return plan amount, paid amount, pending balance, 7-day grace deadline, and status for a single user."""
    return compute_payment_summaries_for_users(db, {user_id: membership}, today=today)[user_id]


def enforce_pending_payment_suspension(
    db: Session,
    *,
    user: User,
    membership: Membership | None,
    summary: dict[str, object],
    today: date | None = None,
    request: Request | None = None,
    send_email: bool = True,
) -> bool:
    """
    Auto-suspend an ACTIVE USER if a PARTIAL payment balance remains unpaid past
    the 7-day grace window from the original payment date.
    Returns True if the account was transitioned to SUSPENDED.
    """
    if user.role != "USER" or user.status != "ACTIVE" or membership is None:
        return False
    if summary.get("payment_status") != "PARTIAL" or not summary.get("grace_expired"):
        return False

    pending_amount = float(summary.get("pending_amount") or 0)
    grace_deadline_str = str(summary.get("grace_deadline") or "")
    orig_date_str = str(summary.get("original_payment_date") or "")

    user.status = "SUSPENDED"
    if grace_deadline_str:
        try:
            membership.payment_due_at = date.fromisoformat(grace_deadline_str)
        except ValueError:
            pass
    membership.status = "OVERDUE"

    revoke_all_user_sessions(db, user.id, "pending_payment_grace_expired")

    reason = (
        f"Pending balance of ₹{pending_amount:,.0f} was not cleared within 7 days of the "
        f"original payment ({orig_date_str}; deadline {grace_deadline_str}). "
        "Please pay the full remaining balance so an admin can restore your access."
    )
    db.add(
        MemberMessage(
            gym_id=user.gym_id or 0,
            user_id=user.id,
            kind="reminder",
            title="Account suspended — pending payment overdue",
            body=reason[:600],
            channel="in_app",
        )
    )
    log_audit(
        db,
        "ACCOUNT_AUTO_SUSPENDED",
        target_user_id=user.id,
        gym_id=user.gym_id,
        resource_type="user",
        resource_id=user.id,
        request=request,
        metadata={
            "pending_amount": pending_amount,
            "original_payment_date": orig_date_str,
            "grace_deadline": grace_deadline_str,
        },
    )
    db.commit()

    if send_email:
        try:
            settings = get_settings()
            gym = db.execute(select(Gym).where(Gym.id == user.gym_id)).scalar_one_or_none() if user.gym_id else None
            send_templated_email(
                user.email,
                "account_suspended",
                {
                    "app_name": gym.name if gym else settings.gym_name,
                    "full_name": user.full_name,
                    "reason": reason,
                    "action_url": f"{settings.app_base_url}/login",
                },
                gym=gym,
            )
        except Exception:
            pass
    return True
