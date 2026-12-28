from datetime import date, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from audit import extract_client_meta, log_audit
from config import get_settings
from database import check_db_connection, get_db
from deps import get_current_principal
from email_service import send_templated_email
from helpers import (
    EMAIL_PATTERN,
    detect_local_lan_ip,
    gym_today,
    normalize_phone,
    serialize_plan,
)
from models import AccountRequest, ClassBooking, Gym, GymClass, MembershipPlan, User, UserSession
from security import rate_limiter

router = APIRouter(prefix="/api", tags=["public"])


class AccountRequestPayload(BaseModel):
    full_name: str = ""
    name: str = ""
    email: str = ""
    phone: str = ""
    city: str = ""
    goal: str = ""
    requested_role: Literal["USER", "ADMIN"] = "USER"
    gym_id: int | None = None
    requested_gym_name: str = ""


def _resolve_public_gym(db: Session, gym_slug: str = "") -> Gym | None:
    if gym_slug:
        return db.execute(
            select(Gym).where(Gym.slug == gym_slug.strip().lower(), Gym.status == "ACTIVE")
        ).scalar_one_or_none()
    return db.execute(select(Gym).where(Gym.status == "ACTIVE").order_by(Gym.id.asc())).scalars().first()


def _resolve_authenticated_gym(db: Session, user: User, gym_slug: str = "") -> Gym | None:
    if user.role == "SUPER_ADMIN":
        return _resolve_public_gym(db, gym_slug)
    if user.gym_id is None:
        return None
    return db.execute(select(Gym).where(Gym.id == user.gym_id, Gym.status == "ACTIVE")).scalar_one_or_none()


@router.get("/health")
def health():
    ok, detail = check_db_connection()
    if not ok:
        return JSONResponse(status_code=503, content={"status": "error", "database": detail})
    return {"status": "ok", "database": "postgresql"}


@router.get("/config")
def public_config():
    settings = get_settings()
    return {
        "gym_name": settings.gym_name,
        "whatsapp": settings.gym_whatsapp,
        "supported_message_channels": ["in_app"],
        "external_checkout_configured": False,
        "database_backend": "postgresql",
        "dev_lan_ip": detect_local_lan_ip() if not settings.is_production else "",
    }


@router.get("/public/gyms")
def public_gyms(db: Session = Depends(get_db)):
    # Minimal fields only for the account-request gym picker (no emails or internal metadata).
    gyms = db.execute(select(Gym).where(Gym.status == "ACTIVE").order_by(Gym.name.asc())).scalars().all()
    return {
        "gyms": [
            {
                "id": g.id,
                "slug": g.slug,
                "name": g.name,
                "city": g.city,
            }
            for g in gyms
        ]
    }


@router.get("/plans")
def authenticated_plans(
    gym_slug: str = Query(default=""),
    principal: tuple[User, UserSession] = Depends(get_current_principal),
    db: Session = Depends(get_db),
):
    user, _ = principal
    gym = _resolve_authenticated_gym(db, user, gym_slug)
    if not gym:
        return {"plans": []}
    plans = (
        db.execute(
            select(MembershipPlan)
            .where(MembershipPlan.gym_id == gym.id, MembershipPlan.available.is_(True))
            .order_by(MembershipPlan.sort_order.asc(), MembershipPlan.name.asc())
        )
        .scalars()
        .all()
    )
    return {"plans": [serialize_plan(p) for p in plans]}


@router.get("/classes")
def authenticated_classes(
    session_date: str = Query(default=""),
    gym_slug: str = Query(default=""),
    principal: tuple[User, UserSession] = Depends(get_current_principal),
    db: Session = Depends(get_db),
):
    user, _ = principal
    try:
        target_d = date.fromisoformat(session_date) if session_date else gym_today()
    except ValueError:
        target_d = gym_today()

    gym = _resolve_authenticated_gym(db, user, gym_slug)
    if not gym:
        return {"session_date": target_d.isoformat(), "classes": []}

    classes = (
        db.execute(
            select(GymClass).where(GymClass.gym_id == gym.id, GymClass.active.is_(True)).order_by(GymClass.id.asc())
        )
        .scalars()
        .all()
    )
    booking_rows = db.execute(
        select(ClassBooking.class_id, func.count(ClassBooking.id))
        .where(ClassBooking.gym_id == gym.id, ClassBooking.session_date == target_d)
        .group_by(ClassBooking.class_id)
    ).all()
    counts = {cid: int(cnt) for cid, cnt in booking_rows}

    return {
        "session_date": target_d.isoformat(),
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
                "booked_count": counts.get(c.id, 0),
                "spots_left": max(0, c.capacity - counts.get(c.id, 0)),
            }
            for c in classes
        ],
    }


@router.get("/public/overview")
def public_overview():
    """Showcase-only static sample payload. Never exposes live database records publicly."""
    settings = get_settings()
    return {
        "gym_name": settings.gym_name,
        "is_sample_data": True,
        "supported_message_channels": ["in_app"],
        "external_checkout_configured": False,
        "stats": {
            "total_members": 0,
            "active_members": 0,
            "active_rate": 0,
            "total_visits": 0,
            "sessions_this_week": 0,
            "classes_count": 0,
            "plans_count": 0,
        },
        "attendance_series": [],
        "peak_hours": [],
        "classes": [],
        "plans": [],
    }


def _create_account_request(
    db: Session,
    request: Request,
    payload: AccountRequestPayload,
    request_type: str,
) -> dict:
    settings = get_settings()
    ip, _ = extract_client_meta(request)
    if not rate_limiter.check(f"req:{ip}", 10, 600):
        raise HTTPException(status_code=429, detail="Too many requests. Try again shortly.")

    full_name = (payload.full_name or payload.name).strip()
    email = payload.email.strip().lower()
    phone = normalize_phone(payload.phone.strip()) if payload.phone.strip() else ""
    city = payload.city.strip()
    goal = payload.goal.strip()[:200]
    errors: dict[str, str] = {}

    if not 1 <= len(full_name) <= 120:
        errors["name"] = "Enter your full name."
    if len(email) > 160 or not EMAIL_PATTERN.fullmatch(email):
        errors["email"] = "Enter a valid email address."
    if payload.phone.strip() and not phone:
        errors["phone"] = "Enter a valid mobile number."
    if not 1 <= len(city) <= 80:
        errors["city"] = "Enter your city."
    if errors:
        return JSONResponse(status_code=422, content={"message": "Check the highlighted fields.", "errors": errors})

    existing_user = db.execute(select(User.id).where(User.email == email)).scalar_one_or_none()
    if existing_user:
        return JSONResponse(
            status_code=422,
            content={
                "message": "An account with this email already exists.",
                "errors": {"email": "Email already registered."},
            },
        )
    pending_req = db.execute(
        select(AccountRequest.id).where(AccountRequest.email == email, AccountRequest.status == "PENDING")
    ).scalar_one_or_none()
    if pending_req:
        return JSONResponse(
            status_code=422,
            content={
                "message": "A pending account request already exists for this email.",
                "errors": {"email": "Pending request already submitted."},
            },
        )

    gym = None
    if payload.gym_id:
        gym = db.execute(select(Gym).where(Gym.id == payload.gym_id, Gym.status == "ACTIVE")).scalar_one_or_none()
    if not gym and payload.requested_role == "USER":
        gym = _resolve_public_gym(db)

    req_row = AccountRequest(
        request_type=request_type,
        gym_id=gym.id if gym else None,
        requested_gym_name=payload.requested_gym_name.strip()[:120],
        full_name=full_name,
        email=email,
        phone=phone,
        city=city,
        goal=goal,
        requested_role=payload.requested_role,
        status="PENDING",
        stage="new",
    )
    db.add(req_row)
    db.flush()
    log_audit(
        db,
        "ACCOUNT_REQUESTED",
        gym_id=req_row.gym_id,
        resource_type="account_request",
        resource_id=req_row.id,
        request=request,
        metadata={"email": email, "requested_role": payload.requested_role},
    )
    db.commit()

    # Notify active Super Admins via review link (never embeds credentials/auth)
    super_admins = (
        db.execute(select(User).where(User.role == "SUPER_ADMIN", User.status == "ACTIVE")).scalars().all()
    )
    review_url = f"{settings.app_base_url}/super-admin?tab=requests&request_id={req_row.id}"
    for sa in super_admins:
        send_templated_email(
            sa.email,
            "account_requested",
            {
                "app_name": settings.gym_name,
                "full_name": full_name,
                "requester_email": email,
                "requested_role": payload.requested_role,
                "action_url": review_url,
            },
            reply_to=settings.initial_super_admin_email or None,
        )
    return {"status": "received", "request_id": req_row.id, "account_status": "PENDING"}


@router.post("/enquiries/{kind}", status_code=201)
def submit_enquiry(
    kind: Literal["signup", "demo"],
    payload: AccountRequestPayload,
    request: Request,
    db: Session = Depends(get_db),
):
    req_type = "USER_SIGNUP" if kind == "signup" else "DEMO_TRIAL"
    return _create_account_request(db, request, payload, req_type)


@router.post("/account-requests", status_code=201)
def submit_account_request(
    payload: AccountRequestPayload,
    request: Request,
    db: Session = Depends(get_db),
):
    req_type = "ADMIN_GYM_REQUEST" if payload.requested_role == "ADMIN" else "USER_SIGNUP"
    return _create_account_request(db, request, payload, req_type)
