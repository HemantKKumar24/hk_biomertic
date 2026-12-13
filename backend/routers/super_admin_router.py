import json
import secrets
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, EmailStr
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from audit import log_audit
from bootstrap import seed_gym_defaults
from config import get_settings
from database import get_db
from deps import require_csrf, require_super_admin, require_super_admin_reauth
from email_service import send_templated_email
from helpers import EMAIL_PATTERN, SLUG_PATTERN, compute_effective_membership_status, normalize_phone
from models import (
    AccountRequest,
    AuditLog,
    Gym,
    Membership,
    OneTimeToken,
    Payment,
    PortalSetting,
    SecurityEvent,
    User,
    UserSession,
)
from security import revoke_all_user_sessions, sha256_hex, utcnow

router = APIRouter(prefix="/api/super-admin", tags=["super-admin"])


class CreateGymPayload(BaseModel):
    slug: str = ""
    name: str
    city: str = ""
    address: str = ""
    phone: str = ""
    email: str = ""
    contact_email: str = ""
    website: str = ""


class UpdateGymPayload(BaseModel):
    status: Literal["ACTIVE", "SUSPENDED", "DEACTIVATED"] | None = None
    name: str | None = None
    city: str | None = None
    address: str | None = None
    phone: str | None = None
    contact_email: str | None = None
    website: str | None = None


class CreatePlatformUserPayload(BaseModel):
    full_name: str
    email: EmailStr
    phone: str = ""
    role: Literal["USER", "ADMIN"]
    gym_id: int
    member_code: str = ""
    send_invite_email: bool = True


class UpdateUserStatusPayload(BaseModel):
    status: Literal["ACTIVE", "SUSPENDED", "DEACTIVATED"]
    reason: str = ""


class ChangeUserRolePayload(BaseModel):
    role: Literal["USER", "ADMIN", "SUPER_ADMIN"]
    gym_id: int | None = None


class ApproveRequestPayload(BaseModel):
    gym_id: int | None = None
    member_code: str = ""
    role: Literal["USER", "ADMIN"] | None = None


class RejectRequestPayload(BaseModel):
    reason: str = ""


class RefundPayload(BaseModel):
    refund_amount: float | None = None
    reason: str = ""


class PlatformSettingsPayload(BaseModel):
    settings: dict


@router.get("/dashboard")
def super_admin_dashboard(
    principal: tuple[User, UserSession] = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    sa_user, _ = principal
    total_gyms = int(db.execute(select(func.count(Gym.id))).scalar_one())
    active_gyms = int(db.execute(select(func.count(Gym.id)).where(Gym.status == "ACTIVE")).scalar_one())
    total_admins = int(db.execute(select(func.count(User.id)).where(User.role == "ADMIN")).scalar_one())
    total_users = int(db.execute(select(func.count(User.id)).where(User.role == "USER")).scalar_one())
    pending_requests = int(
        db.execute(select(func.count(AccountRequest.id)).where(AccountRequest.status == "PENDING")).scalar_one()
    )
    active_sessions = int(
        db.execute(
            select(func.count(UserSession.id)).where(UserSession.revoked_at.is_(None), UserSession.expires_at > utcnow())
        ).scalar_one()
    )
    net_revenue = db.execute(
        select(func.coalesce(func.sum(Payment.amount - Payment.refunded_amount), 0)).where(
            Payment.status.in_(("confirmed", "refunded"))
        )
    ).scalar_one()
    recent_security = int(
        db.execute(
            select(func.count(SecurityEvent.id)).where(SecurityEvent.created_at >= utcnow() - timedelta(hours=24))
        ).scalar_one()
    )
    return {
        "operator": {"id": sa_user.id, "email": sa_user.email, "full_name": sa_user.full_name},
        "stats": {
            "total_gyms": total_gyms,
            "active_gyms": active_gyms,
            "total_admins": total_admins,
            "total_users": total_users,
            "pending_requests": pending_requests,
            "active_sessions": active_sessions,
            "net_revenue": float(net_revenue),
            "security_events_24h": recent_security,
        },
    }


@router.get("/gyms")
def list_gyms(
    search: str = Query(default=""),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _principal: tuple[User, UserSession] = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    stmt = select(Gym).order_by(Gym.id.asc())
    if search.strip():
        like = f"%{search.strip()}%"
        stmt = stmt.where(or_(Gym.name.ilike(like), Gym.city.ilike(like), Gym.slug.ilike(like)))
    gyms = db.execute(stmt).scalars().all()
    total = len(gyms)
    start = (page - 1) * page_size
    slice_gyms = gyms[start : start + page_size]

    items = []
    for g in slice_gyms:
        admins_count = int(
            db.execute(select(func.count(User.id)).where(User.gym_id == g.id, User.role == "ADMIN")).scalar_one()
        )
        users_count = int(
            db.execute(select(func.count(User.id)).where(User.gym_id == g.id, User.role == "USER")).scalar_one()
        )
        items.append(
            {
                "id": g.id,
                "slug": g.slug,
                "name": g.name,
                "city": g.city,
                "address": g.address,
                "phone": g.phone,
                "email": g.contact_email or g.email,
                "contact_email": g.contact_email or g.email,
                "website": g.website,
                "status": g.status,
                "admins_count": admins_count,
                "users_count": users_count,
                "created_at": g.created_at.isoformat(),
            }
        )
    return {"total": total, "page": page, "page_size": page_size, "items": items}


@router.post("/gyms", status_code=201, dependencies=[Depends(require_csrf)])
def create_gym(
    payload: CreateGymPayload,
    request: Request,
    principal: tuple[User, UserSession] = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    sa_user, _ = principal
    slug = payload.slug.strip().lower() or payload.name.strip().lower().replace(" ", "-")
    if not SLUG_PATTERN.fullmatch(slug):
        raise HTTPException(status_code=422, detail="Invalid gym slug.")
    if db.execute(select(Gym.id).where(Gym.slug == slug)).scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Gym slug already exists.")

    contact_email = (payload.contact_email or payload.email).strip().lower()[:160]
    if contact_email and not EMAIL_PATTERN.fullmatch(contact_email):
        raise HTTPException(status_code=422, detail="Enter a valid gym contact email address.")

    gym = Gym(
        slug=slug,
        name=payload.name.strip()[:120],
        city=payload.city.strip()[:80],
        address=payload.address.strip()[:300],
        phone=payload.phone.strip()[:32],
        email=contact_email[:120],
        contact_email=contact_email,
        website=payload.website.strip()[:255],
        status="ACTIVE",
    )
    db.add(gym)
    db.flush()
    seed_gym_defaults(db, gym)
    log_audit(
        db,
        "GYM_CREATED",
        actor_user_id=sa_user.id,
        gym_id=gym.id,
        resource_type="gym",
        resource_id=gym.id,
        request=request,
        metadata={"name": gym.name, "slug": gym.slug, "contact_email": gym.contact_email},
    )
    db.commit()
    return {
        "id": gym.id,
        "slug": gym.slug,
        "name": gym.name,
        "contact_email": gym.contact_email,
        "website": gym.website,
    }


@router.patch("/gyms/{gym_id}", dependencies=[Depends(require_csrf)])
def update_gym(
    gym_id: int,
    payload: UpdateGymPayload,
    request: Request,
    principal: tuple[User, UserSession] = Depends(require_super_admin_reauth),
    db: Session = Depends(get_db),
):
    sa_user, _ = principal
    gym = db.execute(select(Gym).where(Gym.id == gym_id)).scalar_one_or_none()
    if not gym:
        raise HTTPException(status_code=404, detail="Gym not found.")

    changes: dict[str, str] = {}
    if payload.name is not None and payload.name.strip():
        gym.name = payload.name.strip()[:120]
        changes["name"] = gym.name
    if payload.city is not None:
        gym.city = payload.city.strip()[:80]
        changes["city"] = gym.city
    if payload.address is not None:
        gym.address = payload.address.strip()[:300]
    if payload.phone is not None:
        gym.phone = payload.phone.strip()[:32]
    if payload.contact_email is not None:
        clean_email = payload.contact_email.strip().lower()[:160]
        if clean_email and not EMAIL_PATTERN.fullmatch(clean_email):
            raise HTTPException(status_code=422, detail="Enter a valid gym contact email address.")
        gym.contact_email = clean_email
        gym.email = clean_email[:120]
        changes["contact_email"] = clean_email
    if payload.website is not None:
        gym.website = payload.website.strip()[:255]
        changes["website"] = gym.website
    if payload.status is not None:
        gym.status = payload.status
        changes["status"] = payload.status
        if payload.status in {"SUSPENDED", "DEACTIVATED"}:
            gym_users = db.execute(select(User.id).where(User.gym_id == gym_id)).scalars().all()
            for uid in gym_users:
                revoke_all_user_sessions(db, uid, f"gym_{payload.status.lower()}")

    log_audit(
        db,
        "GYM_UPDATED" if payload.status is None else "GYM_STATUS_CHANGED",
        actor_user_id=sa_user.id,
        gym_id=gym.id,
        resource_type="gym",
        resource_id=gym.id,
        request=request,
        metadata=changes,
    )
    db.commit()
    return {
        "ok": True,
        "status": gym.status,
        "name": gym.name,
        "contact_email": gym.contact_email,
        "website": gym.website,
    }


@router.get("/account-requests")
def list_account_requests(
    status: str = Query(default=""),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _principal: tuple[User, UserSession] = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    stmt = select(AccountRequest).order_by(AccountRequest.id.desc())
    if status:
        stmt = stmt.where(AccountRequest.status == status.upper())
    rows = db.execute(stmt).scalars().all()
    total = len(rows)
    start = (page - 1) * page_size
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [
            {
                "id": r.id,
                "request_type": r.request_type,
                "gym_id": r.gym_id,
                "requested_gym_name": r.requested_gym_name,
                "full_name": r.full_name,
                "email": r.email,
                "phone": r.phone,
                "city": r.city,
                "goal": r.goal,
                "requested_role": r.requested_role,
                "status": r.status,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows[start : start + page_size]
        ],
    }


@router.post("/account-requests/{request_id}/approve", dependencies=[Depends(require_csrf)])
def approve_account_request(
    request_id: int,
    payload: ApproveRequestPayload,
    request: Request,
    principal: tuple[User, UserSession] = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    sa_user, _ = principal
    settings = get_settings()
    req_row = db.execute(select(AccountRequest).where(AccountRequest.id == request_id)).scalar_one_or_none()
    if not req_row:
        raise HTTPException(status_code=404, detail="Account request not found.")
    if req_row.status != "PENDING":
        raise HTTPException(status_code=409, detail=f"Request is already {req_row.status}.")

    if db.execute(select(User.id).where(User.email == req_row.email)).scalar_one_or_none():
        raise HTTPException(status_code=409, detail="An account with this email already exists.")

    target_role = payload.role or req_row.requested_role
    target_gym_id = payload.gym_id or req_row.gym_id
    if not target_gym_id:
        default_gym = db.execute(select(Gym).order_by(Gym.id.asc())).scalars().first()
        if not default_gym:
            raise HTTPException(status_code=400, detail="Create or specify a gym before approving.")
        target_gym_id = default_gym.id

    code = payload.member_code.strip().upper() or (
        f"TMF-{secrets.randbelow(90000) + 10000}" if target_role == "USER" else None
    )
    user = User(
        email=req_row.email,
        phone=req_row.phone or None,
        full_name=req_row.full_name,
        member_code=code,
        role=target_role,
        status="ACTIVE",
        gym_id=target_gym_id,
        password_hash=None,
    )
    db.add(user)
    db.flush()

    req_row.status = "APPROVED"
    req_row.stage = "converted"
    req_row.reviewed_by_user_id = sa_user.id
    req_row.reviewed_at = utcnow()
    req_row.created_user_id = user.id

    setup_token = secrets.token_urlsafe(32)
    db.add(
        OneTimeToken(
            user_id=user.id,
            purpose="PASSWORD_SETUP",
            token_hash=sha256_hex(setup_token),
            expires_at=utcnow() + timedelta(hours=24),
            created_at=utcnow(),
        )
    )
    log_audit(
        db,
        "ACCOUNT_APPROVED",
        actor_user_id=sa_user.id,
        target_user_id=user.id,
        gym_id=target_gym_id,
        resource_type="account_request",
        resource_id=req_row.id,
        request=request,
        metadata={"role": target_role},
    )
    db.commit()

    target_gym = db.execute(select(Gym).where(Gym.id == target_gym_id)).scalar_one_or_none()
    send_templated_email(
        user.email,
        "account_approved",
        {
            "app_name": target_gym.name if target_gym else settings.gym_name,
            "full_name": user.full_name,
            "action_url": f"{settings.app_base_url}/set-password?token={setup_token}",
        },
        gym=target_gym,
    )
    return {
        "message": f"Approved {user.full_name} ({target_role}). Password setup email dispatched.",
        "user_id": user.id,
        "setup_path": f"/set-password?token={setup_token}",
    }


@router.post("/account-requests/{request_id}/reject", dependencies=[Depends(require_csrf)])
def reject_account_request(
    request_id: int,
    payload: RejectRequestPayload,
    request: Request,
    principal: tuple[User, UserSession] = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    sa_user, _ = principal
    req_row = db.execute(select(AccountRequest).where(AccountRequest.id == request_id)).scalar_one_or_none()
    if not req_row:
        raise HTTPException(status_code=404, detail="Request not found.")
    req_row.status = "REJECTED"
    req_row.notes = payload.reason.strip()[:400]
    req_row.reviewed_by_user_id = sa_user.id
    req_row.reviewed_at = utcnow()
    log_audit(
        db,
        "ACCOUNT_REJECTED",
        actor_user_id=sa_user.id,
        gym_id=req_row.gym_id,
        resource_type="account_request",
        resource_id=req_row.id,
        request=request,
    )
    db.commit()
    return {"ok": True}


@router.get("/users")
def list_platform_users(
    role: str = Query(default=""),
    status: str = Query(default=""),
    gym_id: int | None = Query(default=None),
    search: str = Query(default=""),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    _principal: tuple[User, UserSession] = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    stmt = select(User, Gym).outerjoin(Gym, Gym.id == User.gym_id).order_by(User.id.desc())
    if role:
        stmt = stmt.where(User.role == role.upper())
    if status:
        stmt = stmt.where(User.status == status.upper())
    if gym_id is not None:
        stmt = stmt.where(User.gym_id == gym_id)
    if search.strip():
        like = f"%{search.strip()}%"
        stmt = stmt.where(or_(User.full_name.ilike(like), User.email.ilike(like), User.member_code.ilike(like)))
    rows = db.execute(stmt).all()
    total = len(rows)
    start = (page - 1) * page_size
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [
            {
                "id": u.id,
                "email": u.email,
                "full_name": u.full_name,
                "phone": u.phone or "",
                "member_code": u.member_code,
                "role": u.role,
                "status": u.status,
                "gym_id": u.gym_id,
                "gym_name": g.name if g else None,
                "mfa_enabled": u.mfa_enabled,
                "created_at": u.created_at.isoformat(),
            }
            for u, g in rows[start : start + page_size]
        ],
    }


@router.post("/users", status_code=201, dependencies=[Depends(require_csrf)])
def create_platform_user(
    payload: CreatePlatformUserPayload,
    request: Request,
    principal: tuple[User, UserSession] = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    sa_user, _ = principal
    settings = get_settings()
    email = payload.email.strip().lower()
    if db.execute(select(User.id).where(User.email == email)).scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Email already exists.")
    gym = db.execute(select(Gym).where(Gym.id == payload.gym_id)).scalar_one_or_none()
    if not gym:
        raise HTTPException(status_code=404, detail="Gym not found.")

    phone = normalize_phone(payload.phone.strip()) if payload.phone.strip() else None
    code = payload.member_code.strip().upper() or (
        f"TMF-{secrets.randbelow(90000) + 10000}" if payload.role == "USER" else None
    )

    user = User(
        email=email,
        phone=phone,
        full_name=payload.full_name.strip()[:120],
        member_code=code,
        role=payload.role,
        status="ACTIVE",
        gym_id=gym.id,
        password_hash=None,
    )
    db.add(user)
    db.flush()

    setup_token = secrets.token_urlsafe(32)
    db.add(
        OneTimeToken(
            user_id=user.id,
            purpose="INVITATION",
            token_hash=sha256_hex(setup_token),
            expires_at=utcnow() + timedelta(hours=24),
            created_at=utcnow(),
        )
    )
    log_audit(
        db,
        "ADMIN_CREATED" if payload.role == "ADMIN" else "ACCOUNT_CREATED",
        actor_user_id=sa_user.id,
        target_user_id=user.id,
        gym_id=gym.id,
        resource_type="user",
        resource_id=user.id,
        request=request,
        metadata={"role": payload.role},
    )
    db.commit()

    if payload.send_invite_email:
        send_templated_email(
            user.email,
            "invitation",
            {
                "app_name": gym.name,
                "full_name": user.full_name,
                "role": user.role,
                "gym_name": gym.name,
                "action_url": f"{settings.app_base_url}/set-password?token={setup_token}",
            },
            gym=gym,
        )
    return {
        "id": user.id,
        "email": user.email,
        "role": user.role,
        "gym_id": gym.id,
        "setup_path": f"/set-password?token={setup_token}",
    }


@router.post("/users/{user_id}/status", dependencies=[Depends(require_csrf)])
def change_user_status(
    user_id: int,
    payload: UpdateUserStatusPayload,
    request: Request,
    principal: tuple[User, UserSession] = Depends(require_super_admin_reauth),
    db: Session = Depends(get_db),
):
    sa_user, _ = principal
    settings = get_settings()
    if user_id == sa_user.id and payload.status != "ACTIVE":
        raise HTTPException(status_code=400, detail="Cannot suspend or deactivate your own active Super Admin account.")
    user = db.execute(select(User).where(User.id == user_id)).scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")

    user.status = payload.status
    if payload.status in {"SUSPENDED", "DEACTIVATED"}:
        revoke_all_user_sessions(db, user.id, f"super_admin_{payload.status.lower()}")
    action = f"ACCOUNT_{payload.status if payload.status != 'ACTIVE' else 'REACTIVATED'}"
    log_audit(
        db,
        action,
        actor_user_id=sa_user.id,
        target_user_id=user.id,
        gym_id=user.gym_id,
        request=request,
        metadata={"reason": payload.reason},
    )
    db.commit()

    target_gym = db.execute(select(Gym).where(Gym.id == user.gym_id)).scalar_one_or_none() if user.gym_id else None
    tpl = {"SUSPENDED": "account_suspended", "DEACTIVATED": "account_deactivated", "ACTIVE": "account_reactivated"}[
        payload.status
    ]
    send_templated_email(
        user.email,
        tpl,
        {
            "app_name": target_gym.name if target_gym else settings.gym_name,
            "full_name": user.full_name,
            "reason": payload.reason or "Platform moderation",
            "action_url": f"{settings.app_base_url}/login",
        },
        gym=target_gym,
        reply_to=settings.initial_super_admin_email if user.gym_id is None else None,
    )
    return {"ok": True, "status": user.status}


@router.post("/users/{user_id}/role", dependencies=[Depends(require_csrf)])
def change_user_role(
    user_id: int,
    payload: ChangeUserRolePayload,
    request: Request,
    principal: tuple[User, UserSession] = Depends(require_super_admin_reauth),
    db: Session = Depends(get_db),
):
    sa_user, _ = principal
    user = db.execute(select(User).where(User.id == user_id)).scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")
    if payload.role == "SUPER_ADMIN":
        user.gym_id = None
    else:
        target_gym_id = payload.gym_id or user.gym_id
        if not target_gym_id:
            raise HTTPException(status_code=422, detail="gym_id is required for USER or ADMIN roles.")
        user.gym_id = target_gym_id
    prev_role = user.role
    user.role = payload.role
    revoke_all_user_sessions(db, user.id, "role_changed")
    log_audit(
        db,
        "ROLE_CHANGED",
        actor_user_id=sa_user.id,
        target_user_id=user.id,
        gym_id=user.gym_id,
        request=request,
        metadata={"from_role": prev_role, "to_role": payload.role},
    )
    db.commit()
    return {"ok": True, "role": user.role}


@router.post("/users/{user_id}/reset-password", dependencies=[Depends(require_csrf)])
def trigger_user_password_reset(
    user_id: int,
    request: Request,
    principal: tuple[User, UserSession] = Depends(require_super_admin_reauth),
    db: Session = Depends(get_db),
):
    sa_user, _ = principal
    settings = get_settings()
    user = db.execute(select(User).where(User.id == user_id)).scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")

    raw = secrets.token_urlsafe(32)
    db.add(
        OneTimeToken(
            user_id=user.id,
            purpose="PASSWORD_RESET",
            token_hash=sha256_hex(raw),
            expires_at=utcnow() + timedelta(minutes=30),
            created_at=utcnow(),
        )
    )
    revoke_all_user_sessions(db, user.id, "super_admin_password_reset")
    log_audit(
        db,
        "PASSWORD_RESET",
        actor_user_id=sa_user.id,
        target_user_id=user.id,
        gym_id=user.gym_id,
        request=request,
    )
    db.commit()

    target_gym = db.execute(select(Gym).where(Gym.id == user.gym_id)).scalar_one_or_none() if user.gym_id else None
    send_templated_email(
        user.email,
        "password_reset",
        {
            "app_name": target_gym.name if target_gym else settings.gym_name,
            "full_name": user.full_name,
            "expiry_minutes": "30",
            "action_url": f"{settings.app_base_url}/reset-password?token={raw}",
        },
        gym=target_gym,
        reply_to=settings.initial_super_admin_email if user.gym_id is None else None,
    )
    return {"message": "Password reset link issued and active sessions revoked.", "reset_path": f"/reset-password?token={raw}"}


@router.get("/memberships")
def list_all_memberships(
    gym_id: int | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    _principal: tuple[User, UserSession] = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    stmt = (
        select(Membership, User, Gym)
        .join(User, User.id == Membership.user_id)
        .join(Gym, Gym.id == Membership.gym_id)
        .order_by(Membership.id.desc())
    )
    if gym_id is not None:
        stmt = stmt.where(Membership.gym_id == gym_id)
    rows = db.execute(stmt).all()
    total = len(rows)
    start = (page - 1) * page_size
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [
            {
                "id": m.id,
                "user_id": u.id,
                "full_name": u.full_name,
                "email": u.email,
                "gym_name": g.name,
                "plan_name": m.plan_name,
                "purchased_price": float(m.purchased_price),
                "expires_at": m.expires_at.isoformat(),
                "status": compute_effective_membership_status(m),
            }
            for m, u, g in rows[start : start + page_size]
        ],
    }


@router.get("/payments")
def list_all_payments(
    gym_id: int | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    _principal: tuple[User, UserSession] = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    stmt = (
        select(Payment, User, Gym)
        .join(User, User.id == Payment.user_id)
        .join(Gym, Gym.id == Payment.gym_id)
        .order_by(Payment.id.desc())
    )
    if gym_id is not None:
        stmt = stmt.where(Payment.gym_id == gym_id)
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
                "gym_name": g.name,
                "full_name": u.full_name,
                "amount": float(p.amount),
                "refunded_amount": float(p.refunded_amount),
                "method": p.method,
                "status": p.status,
                "reference": p.reference,
                "plan_name": p.plan_name,
                "paid_at": f"{p.paid_at:%Y-%m-%d %H:%M}",
            }
            for p, u, g in rows[start : start + page_size]
        ],
    }


@router.post("/payments/{payment_id}/refund", dependencies=[Depends(require_csrf)])
def refund_payment(
    payment_id: int,
    payload: RefundPayload,
    request: Request,
    principal: tuple[User, UserSession] = Depends(require_super_admin_reauth),
    db: Session = Depends(get_db),
):
    sa_user, _ = principal
    p = db.execute(select(Payment).where(Payment.id == payment_id)).scalar_one_or_none()
    if not p:
        raise HTTPException(status_code=404, detail="Payment not found.")
    if p.status != "confirmed":
        raise HTTPException(status_code=409, detail="Only confirmed payments can be refunded.")
    amt = float(p.amount)
    ref_amt = amt if payload.refund_amount is None else float(payload.refund_amount)
    if not 0 < ref_amt <= amt:
        raise HTTPException(status_code=422, detail="Invalid refund amount.")

    p.status = "refunded"
    p.refunded_amount = Decimal(f"{ref_amt:.2f}")
    p.refund_reason = payload.reason.strip()[:200] or "Refund issued by Super Admin"
    p.refunded_at = utcnow()
    p.refunded_by_user_id = sa_user.id
    log_audit(
        db,
        "PAYMENT_REFUNDED",
        actor_user_id=sa_user.id,
        target_user_id=p.user_id,
        gym_id=p.gym_id,
        resource_type="payment",
        resource_id=p.id,
        request=request,
        metadata={"refund_amount": ref_amt},
    )
    db.commit()
    return {"message": f"Refunded ₹{ref_amt:,.0f} on payment #{p.id}."}


@router.get("/audit-logs")
def list_audit_logs(
    action: str = Query(default=""),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=30, ge=1, le=100),
    _principal: tuple[User, UserSession] = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    stmt = select(AuditLog).order_by(AuditLog.id.desc())
    if action:
        stmt = stmt.where(AuditLog.action == action.upper())
    rows = db.execute(stmt).scalars().all()
    total = len(rows)
    start = (page - 1) * page_size
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [
            {
                "id": a.id,
                "actor_user_id": a.actor_user_id,
                "target_user_id": a.target_user_id,
                "gym_id": a.gym_id,
                "action": a.action,
                "resource_type": a.resource_type,
                "resource_id": a.resource_id,
                "ip_address": a.ip_address,
                "metadata": json.loads(a.metadata_json or "{}"),
                "created_at": a.created_at.isoformat(),
            }
            for a in rows[start : start + page_size]
        ],
    }


@router.get("/security-events")
def list_security_events(
    severity: str = Query(default=""),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=30, ge=1, le=100),
    _principal: tuple[User, UserSession] = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    stmt = select(SecurityEvent).order_by(SecurityEvent.id.desc())
    if severity:
        stmt = stmt.where(SecurityEvent.severity == severity.upper())
    rows = db.execute(stmt).scalars().all()
    total = len(rows)
    start = (page - 1) * page_size
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [
            {
                "id": s.id,
                "user_id": s.user_id,
                "gym_id": s.gym_id,
                "event_type": s.event_type,
                "severity": s.severity,
                "ip_address": s.ip_address,
                "details": json.loads(s.details_json or "{}"),
                "created_at": s.created_at.isoformat(),
            }
            for s in rows[start : start + page_size]
        ],
    }


@router.get("/sessions")
def list_platform_sessions(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=30, ge=1, le=100),
    _principal: tuple[User, UserSession] = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    rows = (
        db.execute(
            select(UserSession, User)
            .join(User, User.id == UserSession.user_id)
            .order_by(UserSession.created_at.desc())
        )
        .all()
    )
    total = len(rows)
    start = (page - 1) * page_size
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [
            {
                "id": s.id,
                "user_id": u.id,
                "email": u.email,
                "role": u.role,
                "device_name": s.device_name,
                "ip_address": s.ip_address,
                "mfa_verified": s.mfa_verified,
                "created_at": s.created_at.isoformat(),
                "last_activity_at": s.last_activity_at.isoformat(),
                "expires_at": s.expires_at.isoformat(),
                "revoked_at": s.revoked_at.isoformat() if s.revoked_at else None,
                "revoke_reason": s.revoke_reason,
            }
            for s, u in rows[start : start + page_size]
        ],
    }


@router.delete("/sessions/{session_id}", dependencies=[Depends(require_csrf)])
def revoke_any_session(
    session_id: str,
    request: Request,
    principal: tuple[User, UserSession] = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    sa_user, _ = principal
    sess = db.execute(select(UserSession).where(UserSession.id == session_id)).scalar_one_or_none()
    if not sess:
        raise HTTPException(status_code=404, detail="Session not found.")
    sess.revoked_at = utcnow()
    sess.revoke_reason = "revoked_by_super_admin"
    log_audit(
        db,
        "SESSION_REVOKED",
        actor_user_id=sa_user.id,
        target_user_id=sess.user_id,
        resource_type="session",
        resource_id=session_id,
        request=request,
    )
    db.commit()
    return {"ok": True}


@router.get("/settings")
def get_platform_settings(
    _principal: tuple[User, UserSession] = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    row = db.execute(select(PortalSetting).where(PortalSetting.key == "platform_config")).scalar_one_or_none()
    return {"settings": json.loads(row.value_json) if row else {"require_email_verification": False, "auto_approve_users": False}}


@router.put("/settings", dependencies=[Depends(require_csrf)])
def update_platform_settings(
    payload: PlatformSettingsPayload,
    request: Request,
    principal: tuple[User, UserSession] = Depends(require_super_admin_reauth),
    db: Session = Depends(get_db),
):
    sa_user, _ = principal
    row = db.execute(select(PortalSetting).where(PortalSetting.key == "platform_config")).scalar_one_or_none()
    val = json.dumps(payload.settings)
    if row:
        row.value_json = val
    else:
        db.add(PortalSetting(key="platform_config", value_json=val))
    log_audit(db, "PLATFORM_SETTINGS_UPDATED", actor_user_id=sa_user.id, request=request)
    db.commit()
    return {"ok": True}
