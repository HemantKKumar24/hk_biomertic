import json
import secrets
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, EmailStr
from sqlalchemy import asc, desc, func, or_, select
from sqlalchemy.orm import Session

from audit import log_audit
from checkin_service import (
    IdentityInput,
    issue_scanner_pairing_token,
    process_check_in,
    query_attendance_page,
    register_scanner_device,
    serialize_scanner_device,
    update_scanner_status,
)
from config import get_settings
from database import get_db
from deps import assert_same_gym, require_admin, require_csrf
from email_service import send_templated_email
from helpers import (
    CODE_PATTERN,
    EMAIL_PATTERN,
    PENDING_PAYMENT_GRACE_DAYS,
    SLUG_PATTERN,
    attendance_series,
    compute_effective_membership_status,
    compute_membership_payment_summary,
    compute_payment_summaries_for_users,
    compute_user_streak,
    dispatch_scanner_pairing_email,
    enforce_pending_payment_suspension,
    format_gym_time,
    gym_today,
    issue_password_reset_for_user,
    normalize_phone,
    peak_hours_series,
    permanently_delete_user,
    serialize_plan,
    transition_user_account_status,
)
from models import (
    AccountRequest,
    Announcement,
    BILLING_PERIODS,
    ClassBooking,
    Gym,
    GymClass,
    MemberMessage,
    MemberQrPass,
    Membership,
    MembershipPlan,
    OneTimeToken,
    PAYMENT_KINDS,
    PAYMENT_METHODS,
    Payment,
    ScannerDevice,
    User,
    UserSession,
    Visit,
    WorkoutLog,
)
from qr_service import get_persisted_member_qr, issue_member_qr_pass, sync_persisted_member_qr, verify_scanned_qr_input
from security import revoke_all_user_sessions, sha256_hex, utcnow

router = APIRouter(prefix="/api/admin", tags=["admin"])


class AdminCreateMemberPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: str
    email: EmailStr
    phone: str = ""
    member_code: str = ""
    plan_slug: str = "basic"
    start_date: str = ""
    expires_at: str = ""
    payment_due_at: str = ""
    payment_amount: float | None = None
    payment_method: str = "UPI"
    payment_status: str = "confirmed"
    payment_reference: str = ""
    idempotency_key: str = ""
    send_setup_email: bool = True


class AdminUpdateMemberProfilePayload(BaseModel):
    full_name: str
    phone: str = ""
    plan_slug: str = ""
    plan_name: str = ""
    start_date: str = ""
    expires_at: str
    payment_due_at: str
    paused: bool = False
    update_price_from_plan: bool = False


class AdminMemberStatusPayload(BaseModel):
    status: Literal["ACTIVE", "SUSPENDED", "DEACTIVATED"]
    reason: str = ""


class AdminCheckInPayload(BaseModel):
    code: str


class AdminQrScanPayload(BaseModel):
    payload: str
    auto_check_in: bool = False


class AdminCreateScannerPayload(BaseModel):
    device_name: str
    device_type: Literal["PHONE", "QR_HARDWARE", "BIOMETRIC_HARDWARE", "NFC_HARDWARE"] = "PHONE"
    device_identifier: str = ""
    send_to_email: str = ""
    public_base_url: str = ""


class AdminScannerPairTokenPayload(BaseModel):
    send_to_email: str = ""
    public_base_url: str = ""


class AdminUpdateScannerPayload(BaseModel):
    status: Literal["ACTIVE", "SUSPENDED", "REVOKED"]


class AdminPlanPayload(BaseModel):
    slug: str = ""
    name: str
    description: str = ""
    price: float
    billing_period: str = "monthly"
    duration_days: int = 30
    benefits: list[str] = []
    popular: bool = False
    available: bool = True
    sort_order: int = 10


class AdminPaymentPayload(BaseModel):
    user_id: int
    amount: float
    method: str = "UPI"
    status: str = "confirmed"
    reference: str = ""
    idempotency_key: str = ""
    kind: str = "renewal"
    plan_slug: str = ""
    note: str = ""
    new_expires_at: str = ""
    new_payment_due_at: str = ""


class AdminClassPayload(BaseModel):
    title: str
    coach: str
    day_of_week: str
    start_time: str
    duration_min: int = 60
    capacity: int = 15
    level: str = "All levels"


class ToggleActivePayload(BaseModel):
    active: bool


class AdminAnnouncementPayload(BaseModel):
    title: str
    body: str
    audience: Literal["all", "active", "expiring"] = "all"


class AdminReminderPayload(BaseModel):
    user_id: int | None = None
    title: str = ""
    body: str = ""


class AdminEnquiryStagePayload(BaseModel):
    stage: Literal["new", "trial", "followup", "archived"]
    trial_date: str = ""
    notes: str = ""


class AdminGymSettingsPayload(BaseModel):
    name: str
    city: str = ""
    address: str = ""
    phone: str = ""
    email: str = ""
    contact_email: str | None = None
    website: str | None = None


def _insert_gym_payment(
    db: Session,
    *,
    gym_id: int,
    user_id: int,
    membership_id: int | None,
    recorded_by_user_id: int,
    amount: float,
    method: str,
    status: str,
    reference: str,
    idempotency_key: str,
    kind: str,
    plan_name: str,
    plan_price_snapshot: float,
    note: str,
) -> None:
    clean_ref = reference.strip()[:80]
    clean_idem = idempotency_key.strip()[:80]
    if clean_idem:
        dup = db.execute(
            select(Payment.id).where(Payment.gym_id == gym_id, Payment.idempotency_key == clean_idem)
        ).scalar_one_or_none()
        if dup:
            raise HTTPException(status_code=409, detail="Duplicate payment submission detected (idempotency key used).")
    if clean_ref:
        dup_ref = db.execute(
            select(Payment.id).where(Payment.gym_id == gym_id, Payment.reference == clean_ref)
        ).scalar_one_or_none()
        if dup_ref:
            raise HTTPException(status_code=409, detail="A payment with this receipt reference already exists.")

    cutoff = utcnow() - timedelta(seconds=60)
    recent_dup = db.execute(
        select(Payment.id).where(
            Payment.gym_id == gym_id,
            Payment.user_id == user_id,
            Payment.amount == Decimal(f"{float(amount):.2f}"),
            Payment.method == method,
            Payment.status == status,
            Payment.paid_at >= cutoff,
        )
    ).scalar_one_or_none()
    if recent_dup:
        raise HTTPException(status_code=409, detail="Duplicate payment detected within 60 seconds.")

    db.add(
        Payment(
            gym_id=gym_id,
            user_id=user_id,
            membership_id=membership_id,
            recorded_by_user_id=recorded_by_user_id,
            amount=Decimal(f"{float(amount):.2f}"),
            method=method,
            status=status,
            reference=clean_ref,
            idempotency_key=clean_idem,
            kind=kind,
            plan_name=plan_name[:80],
            plan_price_snapshot=Decimal(f"{float(plan_price_snapshot):.2f}"),
            note=note[:200],
            paid_at=utcnow(),
        )
    )


@router.get("/dashboard")
def admin_dashboard(
    principal: tuple[User, UserSession] = Depends(require_admin),
    db: Session = Depends(get_db),
):
    admin_user, _ = principal
    gym_id = admin_user.gym_id or 0
    today = gym_today()
    gym = db.execute(select(Gym).where(Gym.id == gym_id)).scalar_one()

    total_members = int(
        db.execute(select(func.count(User.id)).where(User.gym_id == gym_id, User.role == "USER")).scalar_one()
    )
    memberships = db.execute(select(Membership).where(Membership.gym_id == gym_id)).scalars().all()
    active_count = 0
    expiring_soon = 0
    overdue_count = 0
    for m in memberships:
        eff = compute_effective_membership_status(m, today)
        if eff == "ACTIVE":
            active_count += 1
            if 0 <= (m.expires_at - today).days <= 7:
                expiring_soon += 1
        elif eff == "OVERDUE":
            overdue_count += 1

    today_checkins = int(
        db.execute(select(func.count(Visit.id)).where(Visit.gym_id == gym_id, Visit.visit_day == today)).scalar_one()
    )
    pending_pay_count, pending_pay_amt = db.execute(
        select(func.count(Payment.id), func.coalesce(func.sum(Payment.amount), 0)).where(
            Payment.gym_id == gym_id, Payment.status == "pending"
        )
    ).one()
    confirmed_net = db.execute(
        select(func.coalesce(func.sum(Payment.amount - Payment.refunded_amount), 0)).where(
            Payment.gym_id == gym_id, Payment.status.in_(("confirmed", "refunded"))
        )
    ).scalar_one()
    open_requests = int(
        db.execute(
            select(func.count(AccountRequest.id)).where(
                AccountRequest.gym_id == gym_id, AccountRequest.status == "PENDING"
            )
        ).scalar_one()
    )

    recent_visits = db.execute(
        select(Visit, User)
        .join(User, User.id == Visit.user_id)
        .where(Visit.gym_id == gym_id)
        .order_by(Visit.checked_at.desc())
        .limit(20)
    ).all()

    return {
        "admin": {
            "id": admin_user.id,
            "email": admin_user.email,
            "full_name": admin_user.full_name,
            "login_count": int(admin_user.login_count or 0),
        },
        "gym": {
            "id": gym.id,
            "slug": gym.slug,
            "name": gym.name,
            "city": gym.city,
            "address": gym.address,
            "phone": gym.phone,
            "email": gym.contact_email or gym.email,
            "contact_email": gym.contact_email or gym.email,
            "website": gym.website,
            "status": gym.status,
        },
        "today": today.isoformat(),
        "stats": {
            "total_members": total_members,
            "active_memberships": active_count,
            "inactive_memberships": max(0, total_members - active_count),
            "active_rate": round(active_count / total_members * 100) if total_members else 0,
            "expiring_soon": expiring_soon,
            "overdue_count": overdue_count,
            "today_checkins": today_checkins,
            "pending_payments_count": int(pending_pay_count),
            "pending_payments_amount": float(pending_pay_amt),
            "net_revenue": float(confirmed_net),
            "open_requests": open_requests,
        },
        "chart": attendance_series(db, gym_id=gym_id),
        "peak_hours": peak_hours_series(db, gym_id=gym_id),
        "recent_visits": [
            {
                "id": v.id,
                "name": u.full_name,
                "code": u.member_code or f"USR-{u.id}",
                "date": v.visit_day.isoformat(),
                "time": format_gym_time(v.checked_at),
            }
            for v, u in recent_visits
        ],
    }


@router.get("/members")
def list_gym_members(
    search: str = Query(default=""),
    status: str = Query(default=""),
    membership_status: str = Query(default=""),
    sort_by: str = Query(default="created_at"),
    sort_dir: str = Query(default="desc"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    principal: tuple[User, UserSession] = Depends(require_admin),
    db: Session = Depends(get_db),
):
    admin_user, _ = principal
    gym_id = admin_user.gym_id or 0
    today = gym_today()

    stmt = (
        select(User, Membership, MemberQrPass)
        .outerjoin(Membership, Membership.user_id == User.id)
        .outerjoin(MemberQrPass, MemberQrPass.user_id == User.id)
        .where(User.gym_id == gym_id, User.role == "USER")
    )
    q = search.strip()
    if q:
        like = f"%{q}%"
        stmt = stmt.where(
            or_(
                User.full_name.ilike(like),
                User.email.ilike(like),
                User.member_code.ilike(like),
                User.phone.ilike(like),
            )
        )
    if status:
        stmt = stmt.where(User.status == status.upper())

    sort_col = {
        "full_name": User.full_name,
        "email": User.email,
        "created_at": User.created_at,
        "expires_at": Membership.expires_at,
    }.get(sort_by, User.created_at)
    stmt = stmt.order_by(asc(sort_col) if sort_dir.lower() == "asc" else desc(sort_col))

    rows = db.execute(stmt).all()
    filtered_rows = []
    for u, m, qr in rows:
        eff_m = compute_effective_membership_status(m, today) if m else "NONE"
        if membership_status and eff_m != membership_status.upper():
            continue
        filtered_rows.append((u, m, qr, eff_m))

    summaries = compute_payment_summaries_for_users(db, {u.id: m for u, m, _qr, _em in filtered_rows}, today=today)
    items = []
    for u, m, qr, eff_m in filtered_rows:
        ps = summaries.get(u.id, {})
        if u.status == "ACTIVE" and m is not None and enforce_pending_payment_suspension(
            db, user=u, membership=m, summary=ps, today=today
        ):
            eff_m = compute_effective_membership_status(m, today)
        items.append(
            {
                "id": u.id,
                "email": u.email,
                "full_name": u.full_name,
                "phone": u.phone or "",
                "code": u.member_code or f"USR-{u.id}",
                "account_status": u.status,
                "login_count": int(u.login_count or 0),
                "membership_status": eff_m,
                "plan": m.plan_name if m else "—",
                "purchased_price": float(m.purchased_price) if m else 0.0,
                "start_date": m.start_date.isoformat() if m else "",
                "expires_at": m.expires_at.isoformat() if m else "",
                "payment_due_at": m.payment_due_at.isoformat() if m else "",
                "days_left": (m.expires_at - today).days if m else 0,
                "has_qr_pass": qr is not None,
                "qr_version": qr.version if qr else 0,
                "payment_summary": ps,
            }
        )

    total = len(items)
    start = (page - 1) * page_size
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": items[start : start + page_size],
    }


@router.post("/members", status_code=201, dependencies=[Depends(require_csrf)])
def create_gym_member(
    payload: AdminCreateMemberPayload,
    request: Request,
    principal: tuple[User, UserSession] = Depends(require_admin),
    db: Session = Depends(get_db),
):
    admin_user, _ = principal
    settings = get_settings()
    gym_id = admin_user.gym_id or 0
    email = payload.email.strip().lower()
    full_name = payload.full_name.strip()
    if not 1 <= len(full_name) <= 120:
        raise HTTPException(status_code=422, detail="Enter member full name.")
    phone = normalize_phone(payload.phone.strip()) if payload.phone.strip() else None
    if payload.phone.strip() and not phone:
        raise HTTPException(status_code=422, detail="Enter a valid mobile number.")

    if db.execute(select(User.id).where(User.email == email)).scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Email is already registered.")
    if phone and db.execute(select(User.id).where(User.phone == phone)).scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Phone is already registered.")

    code = payload.member_code.strip().upper()
    if code:
        if not CODE_PATTERN.fullmatch(code):
            raise HTTPException(status_code=422, detail="Member code must be 2–20 uppercase letters, digits, or hyphens.")
        if db.execute(select(User.id).where(User.member_code == code)).scalar_one_or_none():
            raise HTTPException(status_code=409, detail="Member code already in use.")
    else:
        code = f"TMF-{secrets.randbelow(90000) + 10000}"

    plan = db.execute(
        select(MembershipPlan).where(MembershipPlan.gym_id == gym_id, MembershipPlan.slug == payload.plan_slug.strip().lower())
    ).scalar_one_or_none()
    if not plan:
        raise HTTPException(status_code=422, detail="Selected membership plan not found in your gym.")

    today = gym_today()
    try:
        start_d = date.fromisoformat(payload.start_date.strip()) if payload.start_date.strip() else today
        expires_d = (
            date.fromisoformat(payload.expires_at.strip())
            if payload.expires_at.strip()
            else start_d + timedelta(days=plan.duration_days)
        )
        init_paid = float(payload.payment_amount or 0)
        plan_price = float(plan.price)
        if payload.payment_due_at.strip():
            due_d = date.fromisoformat(payload.payment_due_at.strip())
        elif plan_price > 0 and init_paid < plan_price:
            due_d = start_d + timedelta(days=PENDING_PAYMENT_GRACE_DAYS)
        else:
            due_d = expires_d
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Enter valid ISO dates.") from exc

    user = User(
        email=email,
        phone=phone,
        full_name=full_name,
        member_code=code,
        role="USER",
        status="PENDING",
        gym_id=gym_id,
        password_hash=None,
    )
    db.add(user)
    db.flush()

    membership = Membership(
        gym_id=gym_id,
        user_id=user.id,
        plan_id=plan.id,
        plan_name=plan.name,
        purchased_price=plan.price,
        start_date=start_d,
        expires_at=expires_d,
        payment_due_at=due_d,
        status="ACTIVE",
        paused=False,
    )
    db.add(membership)
    db.flush()

    if payload.payment_amount is not None and payload.payment_amount > 0:
        if payload.payment_method not in PAYMENT_METHODS or payload.payment_status not in {"confirmed", "pending"}:
            raise HTTPException(status_code=422, detail="Invalid payment method or status.")
        _insert_gym_payment(
            db,
            gym_id=gym_id,
            user_id=user.id,
            membership_id=membership.id,
            recorded_by_user_id=admin_user.id,
            amount=payload.payment_amount,
            method=payload.payment_method,
            status=payload.payment_status,
            reference=payload.payment_reference,
            idempotency_key=payload.idempotency_key,
            kind="membership",
            plan_name=plan.name,
            plan_price_snapshot=float(plan.price),
            note=f"Member onboarding ({plan.name})",
        )

    log_audit(
        db,
        "ACCOUNT_CREATED",
        actor_user_id=admin_user.id,
        target_user_id=user.id,
        gym_id=gym_id,
        resource_type="user",
        resource_id=user.id,
        request=request,
        metadata={"role": "USER", "code": code, "plan": plan.name, "status": "PENDING"},
    )
    db.commit()

    return {
        "id": user.id,
        "code": code,
        "email": user.email,
        "full_name": user.full_name,
        "plan": plan.name,
        "expires_at": expires_d.isoformat(),
        "status": user.status,
        "message": f"Created member {user.full_name} ({code}) in PENDING status. Approve the account to activate and send setup link.",
    }


@router.get("/members/{user_id}")
def get_gym_member(
    user_id: int,
    request: Request,
    principal: tuple[User, UserSession] = Depends(require_admin),
    db: Session = Depends(get_db),
):
    admin_user, _ = principal
    user = db.execute(select(User).where(User.id == user_id, User.role == "USER")).scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="Member not found.")
    assert_same_gym(db, admin_user, user.gym_id, request=request, resource_type="user", resource_id=user_id)

    m = db.execute(select(Membership).where(Membership.user_id == user.id)).scalar_one_or_none()
    qr = get_persisted_member_qr(db, user.id)
    payments = db.execute(select(Payment).where(Payment.user_id == user.id).order_by(Payment.id.desc()).limit(20)).scalars().all()
    visits = db.execute(select(Visit).where(Visit.user_id == user.id).order_by(Visit.visit_day.desc()).limit(20)).scalars().all()
    streak = compute_user_streak(db, user)

    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "phone": user.phone or "",
        "code": user.member_code or f"USR-{user.id}",
        "account_status": user.status,
        "login_count": int(user.login_count or 0),
        "payment_summary": compute_membership_payment_summary(db, user_id=user.id, membership=m),
        "membership": {
            "id": m.id,
            "plan_name": m.plan_name,
            "purchased_price": float(m.purchased_price),
            "start_date": m.start_date.isoformat(),
            "expires_at": m.expires_at.isoformat(),
            "payment_due_at": m.payment_due_at.isoformat(),
            "paused": m.paused,
            "status": compute_effective_membership_status(m),
        }
        if m
        else None,
        "qr_payload": qr.qr_payload if qr else "",
        "qr_version": qr.version if qr else 0,
        "qr_updated_at": qr.updated_at.isoformat() if qr else "",
        "streak": streak,
        "visits": [{"day": v.visit_day.isoformat(), "time": format_gym_time(v.checked_at)} for v in visits],
        "payments": [
            {
                "id": p.id,
                "amount": float(p.amount),
                "method": p.method,
                "status": p.status,
                "reference": p.reference,
                "plan_name": p.plan_name,
                "refunded_amount": float(p.refunded_amount),
                "paid_at": f"{p.paid_at:%Y-%m-%d %H:%M}",
            }
            for p in payments
        ],
    }


@router.put("/members/{user_id}/profile", dependencies=[Depends(require_csrf)])
def update_gym_member(
    user_id: int,
    payload: AdminUpdateMemberProfilePayload,
    request: Request,
    principal: tuple[User, UserSession] = Depends(require_admin),
    db: Session = Depends(get_db),
):
    admin_user, _ = principal
    user = db.execute(select(User).where(User.id == user_id, User.role == "USER")).scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="Member not found.")
    assert_same_gym(db, admin_user, user.gym_id, request=request, resource_type="user", resource_id=user_id)

    name = payload.full_name.strip()
    if not 1 <= len(name) <= 120:
        raise HTTPException(status_code=422, detail="Enter valid full name.")
    phone = normalize_phone(payload.phone.strip()) if payload.phone.strip() else None
    if payload.phone.strip() and not phone:
        raise HTTPException(status_code=422, detail="Invalid mobile number.")
    if phone and db.execute(select(User.id).where(User.phone == phone, User.id != user.id)).scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Phone already linked to another account.")

    try:
        expires_d = date.fromisoformat(payload.expires_at)
        due_d = date.fromisoformat(payload.payment_due_at)
        start_d = date.fromisoformat(payload.start_date) if payload.start_date.strip() else gym_today()
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Enter valid ISO dates.") from exc

    user.full_name = name
    user.phone = phone

    m = db.execute(select(Membership).where(Membership.user_id == user.id)).scalar_one_or_none()
    plan = (
        db.execute(
            select(MembershipPlan).where(
                MembershipPlan.gym_id == admin_user.gym_id,
                MembershipPlan.slug == payload.plan_slug.strip().lower(),
            )
        ).scalar_one_or_none()
        if payload.plan_slug.strip()
        else None
    )
    if not m:
        m = Membership(
            gym_id=admin_user.gym_id or 0,
            user_id=user.id,
            plan_id=plan.id if plan else None,
            plan_name=plan.name if plan else (payload.plan_name.strip() or "General membership"),
            purchased_price=plan.price if plan else Decimal("0.00"),
            start_date=start_d,
            expires_at=expires_d,
            payment_due_at=due_d,
            paused=payload.paused,
            status="PAUSED" if payload.paused else "ACTIVE",
        )
        db.add(m)
    else:
        if plan:
            changed_plan = m.plan_id != plan.id
            m.plan_id = plan.id
            m.plan_name = plan.name
            if payload.update_price_from_plan or float(m.purchased_price) == 0 or changed_plan:
                m.purchased_price = plan.price
        elif payload.plan_name.strip():
            m.plan_name = payload.plan_name.strip()[:80]
        m.start_date = start_d
        m.expires_at = expires_d
        m.payment_due_at = due_d
        m.paused = payload.paused
        m.status = compute_effective_membership_status(m)

    db.flush()
    sync_persisted_member_qr(db, user.id)
    log_audit(
        db,
        "MEMBERSHIP_UPDATED",
        actor_user_id=admin_user.id,
        target_user_id=user.id,
        gym_id=admin_user.gym_id,
        resource_type="membership",
        resource_id=m.id,
        request=request,
    )
    db.commit()
    return {"message": f"Updated profile and membership for {user.full_name}."}


@router.post("/members/{user_id}/approve", dependencies=[Depends(require_csrf)])
def approve_gym_member(
    user_id: int,
    request: Request,
    principal: tuple[User, UserSession] = Depends(require_admin),
    db: Session = Depends(get_db),
):
    admin_user, _ = principal
    user = db.execute(select(User).where(User.id == user_id, User.role == "USER")).scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="Member not found.")
    assert_same_gym(db, admin_user, user.gym_id, request=request, resource_type="user", resource_id=user_id)
    if user.status == "ACTIVE":
        return {"ok": True, "status": "ACTIVE", "message": f"{user.full_name} is already ACTIVE."}

    gym = db.execute(select(Gym).where(Gym.id == admin_user.gym_id)).scalar_one_or_none()
    if user.status == "SUSPENDED":
        m = db.execute(select(Membership).where(Membership.user_id == user.id)).scalar_one_or_none()
        ps = compute_membership_payment_summary(db, user_id=user.id, membership=m)
        if ps.get("payment_status") == "PARTIAL" and ps.get("grace_expired"):
            raise HTTPException(
                status_code=409,
                detail=(
                    f"Cannot reactivate while ₹{float(ps['pending_amount']):,.0f} remains unpaid past the "
                    f"7-day grace deadline ({ps['grace_deadline']}). Record full payment first."
                ),
            )
    result = transition_user_account_status(
        db,
        user=user,
        new_status="ACTIVE",
        actor_user_id=admin_user.id,
        gym=gym,
        reason="Approved by gym administrator",
        default_reason="Updated by gym administrator",
        revoke_prefix="account",
        request=request,
    )
    email_sent = bool(result.get("email_sent"))
    msg = (
        f"Approved {user.full_name} — account is now ACTIVE and setup email sent."
        if result["approved"] and email_sent
        else f"Approved {user.full_name} — account is now ACTIVE, but setup email could not be delivered."
        if result["approved"]
        else f"Activated {user.full_name}."
    )
    resp: dict[str, object] = {"ok": True, "status": result["status"], "email_sent": email_sent, "message": msg}
    if result["setup_path"] and get_settings().app_env == "development":
        resp["setup_path"] = result["setup_path"]
    return resp


@router.post("/members/{user_id}/status", dependencies=[Depends(require_csrf)])
def update_gym_member_status(
    user_id: int,
    payload: AdminMemberStatusPayload,
    request: Request,
    principal: tuple[User, UserSession] = Depends(require_admin),
    db: Session = Depends(get_db),
):
    admin_user, _ = principal
    user = db.execute(select(User).where(User.id == user_id, User.role == "USER")).scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="Member not found.")
    assert_same_gym(db, admin_user, user.gym_id, request=request, resource_type="user", resource_id=user_id)

    gym = db.execute(select(Gym).where(Gym.id == admin_user.gym_id)).scalar_one_or_none()
    if user.status == "SUSPENDED" and payload.status == "ACTIVE":
        m = db.execute(select(Membership).where(Membership.user_id == user.id)).scalar_one_or_none()
        ps = compute_membership_payment_summary(db, user_id=user.id, membership=m)
        if ps.get("payment_status") == "PARTIAL" and ps.get("grace_expired"):
            raise HTTPException(
                status_code=409,
                detail=(
                    f"Cannot reactivate while ₹{float(ps['pending_amount']):,.0f} remains unpaid past the "
                    f"7-day grace deadline ({ps['grace_deadline']}). Record full payment first."
                ),
            )
    result = transition_user_account_status(
        db,
        user=user,
        new_status=payload.status,
        actor_user_id=admin_user.id,
        gym=gym,
        reason=payload.reason,
        default_reason="Updated by gym administrator",
        revoke_prefix="account",
        request=request,
    )
    email_sent = bool(result.get("email_sent"))
    msg = (
        f"Approved {user.full_name} — account is now ACTIVE and setup email sent."
        if result["approved"] and email_sent
        else f"Approved {user.full_name} — account is now ACTIVE, but setup email could not be delivered."
        if result["approved"]
        else f"Member status updated to {result['status']}."
    )
    resp: dict[str, object] = {"ok": True, "status": result["status"], "email_sent": email_sent, "message": msg}
    if result["setup_path"] and get_settings().app_env == "development":
        resp["setup_path"] = result["setup_path"]
    return resp


@router.post("/members/{user_id}/reset-password", dependencies=[Depends(require_csrf)])
def reset_gym_member_password(
    user_id: int,
    request: Request,
    principal: tuple[User, UserSession] = Depends(require_admin),
    db: Session = Depends(get_db),
):
    admin_user, _ = principal
    user = db.execute(select(User).where(User.id == user_id, User.role == "USER")).scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="Member not found.")
    assert_same_gym(db, admin_user, user.gym_id, request=request, resource_type="user", resource_id=user_id)

    gym = db.execute(select(Gym).where(Gym.id == admin_user.gym_id)).scalar_one_or_none()
    raw, email_sent = issue_password_reset_for_user(
        db,
        target_user=user,
        actor_user_id=admin_user.id,
        gym=gym,
        revoke_reason="admin_password_reset",
        request=request,
    )
    resp: dict[str, object] = {
        "email_sent": email_sent,
        "message": (
            f"Password reset link issued for {user.email}."
            if email_sent
            else f"Password reset token issued for {user.email}, but email delivery failed."
        ),
    }
    if get_settings().app_env == "development":
        resp["reset_path"] = f"/reset-password?token={raw}"
    return resp


@router.delete("/members/{user_id}", dependencies=[Depends(require_csrf)])
def delete_gym_member(
    user_id: int,
    request: Request,
    principal: tuple[User, UserSession] = Depends(require_admin),
    db: Session = Depends(get_db),
):
    admin_user, _ = principal
    user = db.execute(select(User).where(User.id == user_id, User.role == "USER")).scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="Member not found.")
    assert_same_gym(db, admin_user, user.gym_id, request=request, resource_type="user", resource_id=user_id)

    result = permanently_delete_user(db, target_user=user, actor_user_id=admin_user.id, request=request)
    return {"ok": True, **result, "message": f"Member '{result['deleted_email']}' permanently deleted."}


@router.post("/members/{user_id}/qr/regenerate", dependencies=[Depends(require_csrf)])
def admin_regenerate_member_qr(
    user_id: int,
    request: Request,
    principal: tuple[User, UserSession] = Depends(require_admin),
    db: Session = Depends(get_db),
):
    admin_user, _ = principal
    user = db.execute(select(User).where(User.id == user_id, User.role == "USER")).scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="Member not found.")
    assert_same_gym(db, admin_user, user.gym_id, request=request, resource_type="user", resource_id=user_id)

    m = db.execute(select(Membership).where(Membership.user_id == user.id)).scalar_one_or_none()
    gym = db.execute(select(Gym).where(Gym.id == user.gym_id)).scalar_one_or_none()
    qr = issue_member_qr_pass(db, user, m, gym, force_new=True)
    log_audit(
        db,
        "QR_PASS_REGENERATED",
        actor_user_id=admin_user.id,
        target_user_id=user.id,
        gym_id=admin_user.gym_id,
        resource_type="member_qr_pass",
        resource_id=qr.qr_id,
        request=request,
    )
    db.commit()
    return {
        "message": f"Issued QR pass v{qr.version} for {user.full_name}.",
        "qr_payload": qr.qr_payload,
        "qr_version": qr.version,
        "qr_updated_at": qr.updated_at.isoformat(),
    }


@router.post("/check-in", dependencies=[Depends(require_csrf)])
def admin_check_in(
    payload: AdminCheckInPayload,
    request: Request,
    principal: tuple[User, UserSession] = Depends(require_admin),
    db: Session = Depends(get_db),
):
    admin_user, _ = principal
    raw = (payload.code or "").strip()
    method = "QR" if raw.startswith("{") else "MEMBER_ID"
    outcome = process_check_in(
        db,
        IdentityInput(method=method, credential=raw),
        gym_id=admin_user.gym_id or 0,
        request=request,
        source_type="ADMIN_PORTAL",
        actor_user_id=admin_user.id,
        record_visit=True,
    )
    db.commit()
    return JSONResponse(
        status_code=outcome.http_status,
        content={"result": outcome.result_code, "message": outcome.message, "checked_in_at": outcome.checked_in_at},
    )


@router.post("/qr/scan", dependencies=[Depends(require_csrf)])
def admin_qr_scan(
    payload: AdminQrScanPayload,
    request: Request,
    principal: tuple[User, UserSession] = Depends(require_admin),
    db: Session = Depends(get_db),
):
    admin_user, _ = principal
    raw = (payload.payload or "").strip()
    method = "QR" if raw.startswith("{") else "MEMBER_ID"
    outcome = process_check_in(
        db,
        IdentityInput(method=method, credential=raw),
        gym_id=admin_user.gym_id or 0,
        request=request,
        source_type="ADMIN_PORTAL",
        actor_user_id=admin_user.id,
        record_visit=payload.auto_check_in,
    )
    db.commit()

    if outcome.result_code in {"INVALID_QR", "QR_MALFORMED", "QR_REVOKED", "QR_WRONG_GYM", "QR_WRONG_MEMBER", "MEMBER_WRONG_GYM"}:
        return JSONResponse(
            status_code=403,
            content={
                "result": outcome.result_code,
                "message": outcome.message,
                "access": {
                    "granted": False,
                    "signature_valid": outcome.qr_signature_valid,
                    "reason": outcome.message,
                },
            },
        )
    if outcome.result_code == "MEMBER_NOT_FOUND":
        raise HTTPException(status_code=404, detail=outcome.message)

    member = outcome.member or {}
    streak = outcome.streak or {"visits_this_week": 0, "week_streak": 0}
    checked_today = bool(outcome.checked_in_at) or outcome.result_code == "ALREADY_CHECKED_IN"
    auto_checked_in = bool(payload.auto_check_in and outcome.granted)
    return {
        "result": outcome.result_code,
        "access": {
            "granted": outcome.granted or outcome.result_code == "ALREADY_CHECKED_IN",
            "reason": outcome.message,
            "signature_valid": outcome.qr_signature_valid,
            "checked_in_today": checked_today,
            "auto_checked_in": auto_checked_in,
            "check_in_message": outcome.message,
            "decoded_pass": outcome.qr_decoded,
        },
        "qr_payload": outcome.qr_payload,
        "qr_version": outcome.qr_version,
        "profile": {
            "id": member.get("id", 0),
            "code": member.get("member_code", ""),
            "full_name": member.get("full_name", ""),
            "account_status": member.get("account_status", ""),
            "membership_status": member.get("membership_status", ""),
            "plan": member.get("plan", "—"),
            "expires_at": member.get("valid_until", ""),
            "days_left": member.get("days_left", 0),
        },
        "stats": {
            "current_week_visits": streak.get("visits_this_week", 0),
            "week_streak": streak.get("week_streak", 0),
        },
    }


@router.get("/attendance")
def list_gym_attendance(
    from_date: str = Query(default=""),
    to_date: str = Query(default=""),
    member_id: int | None = Query(default=None),
    search: str = Query(default=""),
    method: str = Query(default=""),
    scanner_device_id: str = Query(default=""),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    principal: tuple[User, UserSession] = Depends(require_admin),
    db: Session = Depends(get_db),
):
    admin_user, _ = principal
    return query_attendance_page(
        db,
        gym_id=admin_user.gym_id,
        user_id=member_id,
        search=search,
        from_date=from_date,
        to_date=to_date,
        method=method,
        scanner_device_id=scanner_device_id,
        page=page,
        page_size=page_size,
    )


@router.get("/scanners")
def list_gym_scanners(
    principal: tuple[User, UserSession] = Depends(require_admin),
    db: Session = Depends(get_db),
):
    admin_user, _ = principal
    gym = db.execute(select(Gym).where(Gym.id == admin_user.gym_id)).scalar_one()
    rows = (
        db.execute(
            select(ScannerDevice).where(ScannerDevice.gym_id == admin_user.gym_id).order_by(ScannerDevice.id.asc())
        )
        .scalars()
        .all()
    )
    return {"items": [serialize_scanner_device(d, gym.name) for d in rows]}


@router.post("/scanners", status_code=201, dependencies=[Depends(require_csrf)])
def create_gym_scanner(
    payload: AdminCreateScannerPayload,
    request: Request,
    principal: tuple[User, UserSession] = Depends(require_admin),
    db: Session = Depends(get_db),
):
    admin_user, _ = principal
    gym = db.execute(select(Gym).where(Gym.id == admin_user.gym_id)).scalar_one()
    device, raw_pairing, expires_at = register_scanner_device(
        db,
        gym=gym,
        device_name=payload.device_name,
        device_type=payload.device_type,
        actor_user_id=admin_user.id,
        request=request,
        device_identifier=payload.device_identifier,
    )
    db.commit()
    link_info = dispatch_scanner_pairing_email(
        device=device,
        gym=gym,
        raw_pairing_token=raw_pairing,
        target_email=payload.send_to_email,
        public_base_url=payload.public_base_url,
        request=request,
    )
    return {
        "scanner": serialize_scanner_device(device, gym.name),
        "scanner_id": device.id,
        "pairing_token": raw_pairing,
        "pairing_url": link_info["pairing_url"],
        "emailed_to": link_info["emailed_to"],
        "pairing_expires_at": expires_at.isoformat(),
    }


@router.post("/scanners/{scanner_id}/pair-token", dependencies=[Depends(require_csrf)])
def refresh_gym_scanner_pairing(
    scanner_id: int,
    request: Request,
    payload: AdminScannerPairTokenPayload | None = None,
    principal: tuple[User, UserSession] = Depends(require_admin),
    db: Session = Depends(get_db),
):
    admin_user, _ = principal
    device = db.execute(select(ScannerDevice).where(ScannerDevice.id == scanner_id)).scalar_one_or_none()
    if not device:
        raise HTTPException(status_code=404, detail="Scanner device not found.")
    assert_same_gym(db, admin_user, device.gym_id, request=request, resource_type="scanner_device", resource_id=scanner_id)
    gym = db.execute(select(Gym).where(Gym.id == device.gym_id)).scalar_one_or_none()
    raw_pairing, expires_at = issue_scanner_pairing_token(db, device=device, actor_user_id=admin_user.id, request=request)
    db.commit()
    link_info = dispatch_scanner_pairing_email(
        device=device,
        gym=gym,
        raw_pairing_token=raw_pairing,
        target_email=payload.send_to_email if payload else "",
        public_base_url=payload.public_base_url if payload else "",
        request=request,
    )
    return {
        "scanner_id": device.id,
        "device_identifier": device.device_identifier,
        "pairing_token": raw_pairing,
        "pairing_url": link_info["pairing_url"],
        "emailed_to": link_info["emailed_to"],
        "pairing_expires_at": expires_at.isoformat(),
    }


@router.patch("/scanners/{scanner_id}", dependencies=[Depends(require_csrf)])
def update_gym_scanner_status(
    scanner_id: int,
    payload: AdminUpdateScannerPayload,
    request: Request,
    principal: tuple[User, UserSession] = Depends(require_admin),
    db: Session = Depends(get_db),
):
    admin_user, _ = principal
    device = db.execute(select(ScannerDevice).where(ScannerDevice.id == scanner_id)).scalar_one_or_none()
    if not device:
        raise HTTPException(status_code=404, detail="Scanner device not found.")
    assert_same_gym(db, admin_user, device.gym_id, request=request, resource_type="scanner_device", resource_id=scanner_id)
    update_scanner_status(db, device=device, status=payload.status, actor_user_id=admin_user.id, request=request)
    db.commit()
    return {"ok": True, "status": device.status}


@router.get("/plans")
def list_gym_plans(
    principal: tuple[User, UserSession] = Depends(require_admin),
    db: Session = Depends(get_db),
):
    admin_user, _ = principal
    rows = (
        db.execute(
            select(MembershipPlan)
            .where(MembershipPlan.gym_id == admin_user.gym_id)
            .order_by(MembershipPlan.sort_order.asc(), MembershipPlan.name.asc())
        )
        .scalars()
        .all()
    )
    return {"plans": [serialize_plan(p) for p in rows]}


@router.post("/plans", status_code=201, dependencies=[Depends(require_csrf)])
def create_gym_plan(
    payload: AdminPlanPayload,
    principal: tuple[User, UserSession] = Depends(require_admin),
    db: Session = Depends(get_db),
):
    admin_user, _ = principal
    slug = payload.slug.strip().lower() or payload.name.strip().lower().replace(" ", "-")
    if not SLUG_PATTERN.fullmatch(slug) or payload.price < 0 or payload.billing_period not in BILLING_PERIODS:
        raise HTTPException(status_code=422, detail="Invalid plan fields.")
    if db.execute(
        select(MembershipPlan.id).where(MembershipPlan.gym_id == admin_user.gym_id, MembershipPlan.slug == slug)
    ).scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Plan slug already exists in your gym.")

    plan = MembershipPlan(
        gym_id=admin_user.gym_id or 0,
        slug=slug,
        name=payload.name.strip()[:80],
        description=payload.description.strip()[:240],
        price=Decimal(f"{payload.price:.2f}"),
        billing_period=payload.billing_period,
        duration_days=payload.duration_days,
        benefits_json=json.dumps([b.strip()[:120] for b in payload.benefits if b.strip()]),
        popular=payload.popular,
        available=payload.available,
        sort_order=payload.sort_order,
    )
    db.add(plan)
    db.commit()
    return {"message": f"Created plan {plan.name}.", "plan": serialize_plan(plan)}


@router.put("/plans/{plan_id}", dependencies=[Depends(require_csrf)])
def update_gym_plan(
    plan_id: int,
    payload: AdminPlanPayload,
    request: Request,
    principal: tuple[User, UserSession] = Depends(require_admin),
    db: Session = Depends(get_db),
):
    admin_user, _ = principal
    plan = db.execute(select(MembershipPlan).where(MembershipPlan.id == plan_id)).scalar_one_or_none()
    if not plan:
        raise HTTPException(status_code=404, detail="Plan not found.")
    assert_same_gym(db, admin_user, plan.gym_id, request=request, resource_type="membership_plan", resource_id=plan_id)

    if payload.price < 0 or payload.billing_period not in BILLING_PERIODS:
        raise HTTPException(status_code=422, detail="Invalid plan values.")
    plan.name = payload.name.strip()[:80]
    plan.description = payload.description.strip()[:240]
    plan.price = Decimal(f"{payload.price:.2f}")
    plan.billing_period = payload.billing_period
    plan.duration_days = payload.duration_days
    plan.benefits_json = json.dumps([b.strip()[:120] for b in payload.benefits if b.strip()])
    plan.popular = payload.popular
    plan.available = payload.available
    plan.sort_order = payload.sort_order
    db.commit()
    return {"message": f"Updated plan {plan.name}. Historical member prices preserved.", "plan": serialize_plan(plan)}


@router.get("/payments")
def list_gym_payments(
    status: str = Query(default=""),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    principal: tuple[User, UserSession] = Depends(require_admin),
    db: Session = Depends(get_db),
):
    admin_user, _ = principal
    stmt = (
        select(Payment, User)
        .join(User, User.id == Payment.user_id)
        .where(Payment.gym_id == admin_user.gym_id)
        .order_by(Payment.id.desc())
    )
    if status:
        stmt = stmt.where(Payment.status == status.lower())
    rows = db.execute(stmt).all()
    total = len(rows)
    start = (page - 1) * page_size
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [
            {
                "id": p.id,
                "user_id": u.id,
                "full_name": u.full_name,
                "code": u.member_code or f"USR-{u.id}",
                "amount": float(p.amount),
                "method": p.method,
                "status": p.status,
                "reference": p.reference,
                "kind": p.kind,
                "plan_name": p.plan_name,
                "plan_price_snapshot": float(p.plan_price_snapshot),
                "refunded_amount": float(p.refunded_amount),
                "note": p.note,
                "paid_at": f"{p.paid_at:%Y-%m-%d %H:%M}",
            }
            for p, u in rows[start : start + page_size]
        ],
    }


@router.post("/payments", status_code=201, dependencies=[Depends(require_csrf)])
def record_gym_payment(
    payload: AdminPaymentPayload,
    request: Request,
    principal: tuple[User, UserSession] = Depends(require_admin),
    db: Session = Depends(get_db),
):
    admin_user, _ = principal
    user = db.execute(select(User).where(User.id == payload.user_id, User.role == "USER")).scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="Member not found.")
    assert_same_gym(db, admin_user, user.gym_id, request=request, resource_type="user", resource_id=user.id)

    if payload.amount <= 0 or payload.method not in PAYMENT_METHODS or payload.status not in {"confirmed", "pending"}:
        raise HTTPException(status_code=422, detail="Invalid payment details.")
    if payload.kind not in PAYMENT_KINDS:
        raise HTTPException(status_code=422, detail="Invalid payment kind.")

    m = db.execute(select(Membership).where(Membership.user_id == user.id)).scalar_one_or_none()
    plan = (
        db.execute(
            select(MembershipPlan).where(
                MembershipPlan.gym_id == admin_user.gym_id, MembershipPlan.slug == payload.plan_slug.strip().lower()
            )
        ).scalar_one_or_none()
        if payload.plan_slug.strip()
        else None
    )

    plan_name = plan.name if plan else (m.plan_name if m else "General membership")
    price_snap = float(plan.price) if plan else (float(m.purchased_price) if m else payload.amount)

    today = gym_today()
    explicit_due = bool(payload.new_payment_due_at.strip())
    if payload.status == "confirmed" and payload.kind in {"membership", "renewal"}:
        if payload.new_expires_at.strip():
            exp_d = date.fromisoformat(payload.new_expires_at.strip())
            due_d = date.fromisoformat(payload.new_payment_due_at.strip()) if explicit_due else exp_d
        else:
            days = plan.duration_days if plan else 30
            base_d = max(today, m.expires_at) if m else today
            exp_d = base_d + timedelta(days=days)
            due_d = exp_d

        if m and payload.kind == "renewal" and payload.new_expires_at.strip() and exp_d <= m.expires_at:
            raise HTTPException(status_code=409, detail="Choose a later expiry date to renew an active membership.")

        if not m:
            m = Membership(
                gym_id=admin_user.gym_id or 0,
                user_id=user.id,
                plan_id=plan.id if plan else None,
                plan_name=plan_name,
                purchased_price=Decimal(f"{price_snap:.2f}"),
                start_date=today,
                expires_at=exp_d,
                payment_due_at=due_d,
                status="ACTIVE",
                paused=False,
            )
            db.add(m)
            db.flush()
        else:
            if m.expires_at < today:
                m.start_date = today
            m.plan_id = plan.id if plan else m.plan_id
            m.plan_name = plan_name
            m.purchased_price = Decimal(f"{price_snap:.2f}")
            m.expires_at = exp_d
            m.payment_due_at = due_d
            m.paused = False
            m.status = "ACTIVE"

    _insert_gym_payment(
        db,
        gym_id=admin_user.gym_id or 0,
        user_id=user.id,
        membership_id=m.id if m else None,
        recorded_by_user_id=admin_user.id,
        amount=payload.amount,
        method=payload.method,
        status=payload.status,
        reference=payload.reference,
        idempotency_key=payload.idempotency_key,
        kind=payload.kind,
        plan_name=plan_name,
        plan_price_snapshot=price_snap,
        note=payload.note,
    )
    extra_msg = ""
    if payload.status == "confirmed" and m is not None:
        db.flush()
        ps = compute_membership_payment_summary(db, user_id=user.id, membership=m, today=today)
        if ps.get("payment_status") == "PAID":
            m.payment_due_at = m.expires_at
            m.status = compute_effective_membership_status(m, today)
            if user.status == "SUSPENDED":
                extra_msg = " Full balance paid — account is still SUSPENDED; reactivate member to restore access."
            elif payload.kind in {"membership", "renewal"}:
                extra_msg = f" Membership renewed until {m.expires_at.isoformat()}."
        elif ps.get("payment_status") == "PARTIAL" and not explicit_due:
            gd = ps.get("grace_deadline")
            if gd:
                m.payment_due_at = date.fromisoformat(str(gd))
            m.status = compute_effective_membership_status(m, today)
            extra_msg = (
                f" Pending ₹{float(ps['pending_amount']):,.0f} due by {ps['grace_deadline']} "
                "(7-day grace from original payment)."
            )
        sync_persisted_member_qr(db, user.id)
    log_audit(
        db,
        "PAYMENT_RECORDED",
        actor_user_id=admin_user.id,
        target_user_id=user.id,
        gym_id=admin_user.gym_id,
        request=request,
        metadata={"amount": payload.amount, "status": payload.status, "method": payload.method},
    )
    db.commit()
    return {"message": f"Recorded {payload.status} payment of ₹{payload.amount:,.0f} for {user.full_name}.{extra_msg}"}


@router.post("/payments/{payment_id}/confirm", dependencies=[Depends(require_csrf)])
def confirm_gym_payment(
    payment_id: int,
    request: Request,
    principal: tuple[User, UserSession] = Depends(require_admin),
    db: Session = Depends(get_db),
):
    admin_user, _ = principal
    p = db.execute(select(Payment).where(Payment.id == payment_id)).scalar_one_or_none()
    if not p:
        raise HTTPException(status_code=404, detail="Payment not found.")
    assert_same_gym(db, admin_user, p.gym_id, request=request, resource_type="payment", resource_id=payment_id)
    if p.status != "pending":
        raise HTTPException(status_code=409, detail=f"Payment is already {p.status}.")
    p.status = "confirmed"
    db.commit()
    return {"message": "Payment confirmed."}


@router.get("/classes")
def list_admin_classes(
    principal: tuple[User, UserSession] = Depends(require_admin),
    db: Session = Depends(get_db),
):
    admin_user, _ = principal
    today = gym_today()
    classes = db.execute(select(GymClass).where(GymClass.gym_id == admin_user.gym_id).order_by(GymClass.id.asc())).scalars().all()
    booked = {
        cid: int(cnt)
        for cid, cnt in db.execute(
            select(ClassBooking.class_id, func.count(ClassBooking.id))
            .where(ClassBooking.gym_id == admin_user.gym_id, ClassBooking.session_date == today)
            .group_by(ClassBooking.class_id)
        ).all()
    }
    return {
        "classes": [
            {
                "id": c.id,
                "title": c.title,
                "coach": c.coach,
                "day_of_week": c.day_of_week,
                "start_time": c.start_time,
                "duration_min": c.duration_min,
                "capacity": c.capacity,
                "level": c.level,
                "active": c.active,
                "today_bookings": booked.get(c.id, 0),
            }
            for c in classes
        ]
    }


@router.post("/classes", status_code=201, dependencies=[Depends(require_csrf)])
def create_admin_class(
    payload: AdminClassPayload,
    principal: tuple[User, UserSession] = Depends(require_admin),
    db: Session = Depends(get_db),
):
    admin_user, _ = principal
    cls = GymClass(
        gym_id=admin_user.gym_id or 0,
        title=payload.title.strip()[:80],
        coach=payload.coach.strip()[:80],
        day_of_week=payload.day_of_week.strip()[:40],
        start_time=payload.start_time.strip()[:20],
        duration_min=payload.duration_min,
        capacity=payload.capacity,
        level=payload.level.strip()[:40] or "All levels",
        active=True,
    )
    db.add(cls)
    db.commit()
    return {"message": f"Added class {cls.title}.", "id": cls.id}


@router.patch("/classes/{class_id}", dependencies=[Depends(require_csrf)])
def toggle_admin_class(
    class_id: int,
    payload: ToggleActivePayload,
    request: Request,
    principal: tuple[User, UserSession] = Depends(require_admin),
    db: Session = Depends(get_db),
):
    admin_user, _ = principal
    cls = db.execute(select(GymClass).where(GymClass.id == class_id)).scalar_one_or_none()
    if not cls:
        raise HTTPException(status_code=404, detail="Class not found.")
    assert_same_gym(db, admin_user, cls.gym_id, request=request, resource_type="gym_class", resource_id=class_id)
    cls.active = payload.active
    db.commit()
    return {"ok": True}


@router.get("/announcements")
def list_announcements(
    principal: tuple[User, UserSession] = Depends(require_admin),
    db: Session = Depends(get_db),
):
    admin_user, _ = principal
    rows = (
        db.execute(
            select(Announcement).where(Announcement.gym_id == admin_user.gym_id).order_by(Announcement.id.desc()).limit(30)
        )
        .scalars()
        .all()
    )
    return {
        "announcements": [
            {
                "id": a.id,
                "title": a.title,
                "body": a.body,
                "audience": a.audience,
                "active": a.active,
                "created_at": f"{a.created_at:%Y-%m-%d %H:%M}",
            }
            for a in rows
        ]
    }


@router.post("/announcements", status_code=201, dependencies=[Depends(require_csrf)])
def create_announcement(
    payload: AdminAnnouncementPayload,
    principal: tuple[User, UserSession] = Depends(require_admin),
    db: Session = Depends(get_db),
):
    admin_user, _ = principal
    db.add(
        Announcement(
            gym_id=admin_user.gym_id or 0,
            title=payload.title.strip()[:120],
            body=payload.body.strip()[:600],
            audience=payload.audience,
            created_by_user_id=admin_user.id,
            active=True,
        )
    )
    db.commit()
    return {"message": "Published in-app announcement."}


@router.patch("/announcements/{ann_id}", dependencies=[Depends(require_csrf)])
def toggle_announcement(
    ann_id: int,
    payload: ToggleActivePayload,
    request: Request,
    principal: tuple[User, UserSession] = Depends(require_admin),
    db: Session = Depends(get_db),
):
    admin_user, _ = principal
    row = db.execute(select(Announcement).where(Announcement.id == ann_id)).scalar_one_or_none()
    if not row:
        raise HTTPException(status_code=404, detail="Announcement not found.")
    assert_same_gym(db, admin_user, row.gym_id, request=request, resource_type="announcement", resource_id=ann_id)
    row.active = payload.active
    db.commit()
    return {"ok": True}


@router.post("/reminders/send", dependencies=[Depends(require_csrf)])
def send_reminders(
    payload: AdminReminderPayload,
    request: Request,
    principal: tuple[User, UserSession] = Depends(require_admin),
    db: Session = Depends(get_db),
):
    admin_user, _ = principal
    today = gym_today()
    soon = today + timedelta(days=7)

    if payload.user_id is not None:
        u = db.execute(select(User).where(User.id == payload.user_id, User.role == "USER")).scalar_one_or_none()
        if not u:
            raise HTTPException(status_code=404, detail="Member not found.")
        assert_same_gym(db, admin_user, u.gym_id, request=request, resource_type="user", resource_id=u.id)
        targets = [u]
    else:
        rows = db.execute(
            select(User)
            .join(Membership, Membership.user_id == User.id)
            .where(User.gym_id == admin_user.gym_id, User.role == "USER", Membership.expires_at <= soon)
        ).scalars().all()
        targets = list(rows)

    sent = 0
    for u in targets:
        db.add(
            MemberMessage(
                gym_id=admin_user.gym_id or 0,
                user_id=u.id,
                kind="reminder",
                title=payload.title.strip()[:120] or "Membership renewal reminder",
                body=payload.body.strip()[:600]
                or f"Hi {u.full_name}, please visit the front desk to keep your membership active.",
                channel="in_app",
                created_by_user_id=admin_user.id,
            )
        )
        sent += 1
    db.commit()
    return {"sent_count": sent, "message": f"Delivered {sent} in-app reminder(s)."}


@router.get("/reports")
def admin_reports(
    from_date: str = Query(default=""),
    to_date: str = Query(default=""),
    principal: tuple[User, UserSession] = Depends(require_admin),
    db: Session = Depends(get_db),
):
    admin_user, _ = principal
    today = gym_today()
    try:
        start_d = date.fromisoformat(from_date.strip()) if from_date.strip() else today.replace(day=1)
        end_d = date.fromisoformat(to_date.strip()) if to_date.strip() else today
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail="Enter valid ISO dates (YYYY-MM-DD) for from_date and to_date.",
        ) from exc
    if start_d > end_d:
        raise HTTPException(status_code=422, detail="from_date must be on or before to_date.")
    start_dt = datetime.combine(start_d, datetime.min.time(), tzinfo=timezone.utc)
    end_dt = datetime.combine(end_d, datetime.max.time(), tzinfo=timezone.utc)

    payments = (
        db.execute(
            select(Payment).where(
                Payment.gym_id == admin_user.gym_id,
                Payment.paid_at.between(start_dt, end_dt),
            )
        )
        .scalars()
        .all()
    )
    confirmed_gross = sum(float(p.amount) for p in payments if p.status in {"confirmed", "refunded"})
    refunded_total = sum(float(p.refunded_amount) for p in payments if p.status in {"confirmed", "refunded"})
    pending_amount = sum(float(p.amount) for p in payments if p.status == "pending")

    return {
        "from_date": start_d.isoformat(),
        "to_date": end_d.isoformat(),
        "summary": {
            "confirmed_gross": round(confirmed_gross, 2),
            "refunded_total": round(refunded_total, 2),
            "net_collected": round(confirmed_gross - refunded_total, 2),
            "pending_amount": round(pending_amount, 2),
            "payment_count": len(payments),
        },
        "attendance_series": attendance_series(db, gym_id=admin_user.gym_id),
        "peak_hours": peak_hours_series(db, gym_id=admin_user.gym_id),
    }


@router.put("/gym-settings", dependencies=[Depends(require_csrf)])
def update_gym_settings(
    payload: AdminGymSettingsPayload,
    request: Request,
    principal: tuple[User, UserSession] = Depends(require_admin),
    db: Session = Depends(get_db),
):
    admin_user, _ = principal
    gym = db.execute(select(Gym).where(Gym.id == admin_user.gym_id)).scalar_one()
    resolved_email = payload.contact_email if payload.contact_email is not None else (payload.email or None)
    if resolved_email is not None:
        contact_email = resolved_email.strip().lower()[:160]
        if contact_email and not EMAIL_PATTERN.fullmatch(contact_email):
            raise HTTPException(status_code=422, detail="Enter a valid gym contact email address.")
        gym.contact_email = contact_email
        gym.email = contact_email[:120]
    gym.name = payload.name.strip()[:120]
    gym.city = payload.city.strip()[:80]
    gym.address = payload.address.strip()[:300]
    gym.phone = payload.phone.strip()[:32]
    if payload.website is not None:
        gym.website = payload.website.strip()[:255]
    log_audit(db, "GYM_SETTINGS_UPDATED", actor_user_id=admin_user.id, gym_id=gym.id, request=request)
    db.commit()
    return {"message": "Gym settings saved."}
