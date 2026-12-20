import secrets
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, EmailStr
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from audit import extract_client_meta, log_audit, log_security_event
from config import get_settings
from database import get_db
from deps import get_current_principal, require_csrf
from email_service import send_templated_email
from helpers import compute_membership_payment_summary, enforce_pending_payment_suspension
from models import Gym, Membership, OneTimeToken, User, UserSession
from qr_service import issue_member_qr_pass
from security import (
    CSRF_COOKIE,
    MFA_CHALLENGE_COOKIE,
    REFRESH_COOKIE,
    clear_auth_cookies,
    create_mfa_challenge_jwt,
    create_user_session,
    decode_access_jwt,
    decrypt_mfa_secret,
    encrypt_mfa_secret,
    generate_totp_secret,
    hash_password,
    rate_limiter,
    revoke_all_user_sessions,
    rotate_refresh_session,
    set_auth_cookies,
    sha256_hex,
    totp_provisioning_uri,
    utcnow,
    validate_password_strength,
    verify_password,
    verify_totp_code,
)

router = APIRouter(tags=["auth"])


class LoginPayload(BaseModel):
    email: EmailStr
    password: str


class MfaVerifyPayload(BaseModel):
    code: str


class ReauthPayload(BaseModel):
    password: str
    totp_code: str


class ForgotPasswordPayload(BaseModel):
    email: EmailStr


class TokenPasswordPayload(BaseModel):
    token: str
    new_password: str


class VerifyEmailPayload(BaseModel):
    token: str


class ChangePasswordPayload(BaseModel):
    current_password: str
    new_password: str


def _resolve_challenge_user(request: Request, db: Session) -> User:
    token = request.cookies.get(MFA_CHALLENGE_COOKIE)
    if not token:
        raise HTTPException(status_code=401, detail="MFA challenge missing or expired. Sign in again.")
    try:
        claims = decode_access_jwt(token)
    except jwt.PyJWTError as exc:
        raise HTTPException(status_code=401, detail="MFA challenge expired. Sign in again.") from exc
    if claims.get("role") != "MFA_CHALLENGE":
        raise HTTPException(status_code=401, detail="Invalid MFA challenge.")
    user = db.execute(select(User).where(User.id == int(claims["sub"]))).scalar_one_or_none()
    if not user or user.role != "SUPER_ADMIN" or user.status != "ACTIVE":
        raise HTTPException(status_code=403, detail="Super Admin account unavailable.")
    return user


def _issue_one_time_token(db: Session, user_id: int, purpose: str, minutes: int = 30) -> str:
    now = utcnow()
    db.execute(
        update(OneTimeToken)
        .where(OneTimeToken.user_id == user_id, OneTimeToken.purpose == purpose, OneTimeToken.used_at.is_(None))
        .values(used_at=now)
    )
    raw = secrets.token_urlsafe(32)
    db.add(
        OneTimeToken(
            user_id=user_id,
            purpose=purpose,
            token_hash=sha256_hex(raw),
            expires_at=now + timedelta(minutes=minutes),
            created_at=now,
        )
    )
    db.flush()
    return raw


@router.get("/csrf")
def get_csrf_token(request: Request, response: Response):
    settings = get_settings()
    token = request.cookies.get(CSRF_COOKIE) or secrets.token_urlsafe(32)
    response.set_cookie(
        key=CSRF_COOKIE,
        value=token,
        max_age=86400,
        path="/",
        domain=settings.cookie_domain,
        httponly=False,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
    )
    return {"csrf_token": token}


@router.post("/login")
def login(payload: LoginPayload, request: Request, response: Response, db: Session = Depends(get_db)):
    settings = get_settings()
    email = payload.email.strip().lower()
    ip, _ = extract_client_meta(request)

    if not rate_limiter.check(f"login:ip:{ip}", 20, 300) or not rate_limiter.check(f"login:acct:{email}", 6, 900):
        log_security_event(db, "LOGIN_RATE_LIMITED", severity="HIGH", request=request, details={"email": email})
        db.commit()
        raise HTTPException(status_code=429, detail="Too many login attempts. Please wait and try again.")

    user = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
    valid = verify_password(payload.password, user.password_hash if user else None) and user is not None

    if not valid or user is None:
        log_audit(db, "LOGIN_FAILED", target_user_id=user.id if user else None, request=request, metadata={"email": email})
        log_security_event(
            db,
            "LOGIN_FAILED",
            severity="MEDIUM",
            user_id=user.id if user else None,
            gym_id=user.gym_id if user else None,
            request=request,
            details={"email": email},
        )
        db.commit()
        raise HTTPException(status_code=401, detail="Invalid email or password.")

    if user.status == "PENDING":
        raise HTTPException(status_code=403, detail="Your account is pending administrator approval.")
    if user.role == "USER" and user.status == "ACTIVE":
        membership = db.execute(select(Membership).where(Membership.user_id == user.id)).scalar_one_or_none()
        ps = compute_membership_payment_summary(db, user_id=user.id, membership=membership)
        if enforce_pending_payment_suspension(db, user=user, membership=membership, summary=ps, request=request):
            raise HTTPException(
                status_code=403,
                detail=(
                    "Your account has been suspended due to an unpaid pending balance past the "
                    "7-day grace period. Please pay the full remaining balance so an admin can restore your access."
                ),
            )
    if user.status == "SUSPENDED":
        membership = db.execute(select(Membership).where(Membership.user_id == user.id)).scalar_one_or_none()
        if user.role == "USER" and membership is not None:
            ps = compute_membership_payment_summary(db, user_id=user.id, membership=membership)
            if ps.get("payment_status") == "PARTIAL" and ps.get("grace_expired"):
                raise HTTPException(
                    status_code=403,
                    detail=(
                        f"Your account is suspended due to an unpaid balance of ₹{float(ps['pending_amount']):,.0f} "
                        f"past the 7-day grace period ({ps['grace_deadline']}). Pay the full amount so an admin can restore access."
                    ),
                )
        raise HTTPException(status_code=403, detail="Your account is suspended. Contact your administrator.")
    if user.status == "DEACTIVATED":
        raise HTTPException(status_code=403, detail="Your account has been deactivated.")

    if user.role != "SUPER_ADMIN":
        gym = db.execute(select(Gym).where(Gym.id == user.gym_id)).scalar_one_or_none()
        if not gym or gym.status != "ACTIVE":
            raise HTTPException(status_code=403, detail="Your gym workspace is currently suspended or inactive.")

    rate_limiter.reset(f"login:acct:{email}")

    if user.role == "SUPER_ADMIN":
        challenge = create_mfa_challenge_jwt(user.id)
        response.set_cookie(
            key=MFA_CHALLENGE_COOKIE,
            value=challenge,
            max_age=300,
            path="/",
            domain=settings.cookie_domain,
            httponly=True,
            secure=settings.cookie_secure,
            samesite=settings.cookie_samesite,
        )
        return {
            "mfa_required": True,
            "mfa_setup_required": not user.mfa_enabled,
            "role": "SUPER_ADMIN",
        }

    _, access_jwt, raw_refresh = create_user_session(db, user, request, mfa_verified=False)

    if user.role == "USER":
        membership = db.execute(select(Membership).where(Membership.user_id == user.id)).scalar_one_or_none()
        gym = db.execute(select(Gym).where(Gym.id == user.gym_id)).scalar_one_or_none()
        issue_member_qr_pass(db, user, membership, gym, force_new=False)

    user.login_count = int(user.login_count or 0) + 1
    log_audit(db, "LOGIN", actor_user_id=user.id, target_user_id=user.id, gym_id=user.gym_id, request=request)
    db.commit()

    csrf_token = set_auth_cookies(response, access_token=access_jwt, refresh_token=raw_refresh, role=user.role)
    return {
        "mfa_required": False,
        "role": user.role,
        "email": user.email,
        "full_name": user.full_name,
        "gym_id": user.gym_id,
        "login_count": user.login_count,
        "csrf_token": csrf_token,
    }


@router.post("/mfa/setup")
def mfa_setup(request: Request, db: Session = Depends(get_db)):
    settings = get_settings()
    user = _resolve_challenge_user(request, db)
    if user.mfa_enabled and user.mfa_secret_encrypted:
        raise HTTPException(status_code=409, detail="MFA is already configured for this Super Admin account.")
    secret = generate_totp_secret()
    user.mfa_secret_encrypted = encrypt_mfa_secret(secret)
    db.commit()
    return {
        "secret": secret,
        "provisioning_uri": totp_provisioning_uri(secret, user.email, settings.gym_name),
    }


@router.post("/mfa/enable")
def mfa_enable(payload: MfaVerifyPayload, request: Request, response: Response, db: Session = Depends(get_db)):
    settings = get_settings()
    user = _resolve_challenge_user(request, db)
    if not user.mfa_secret_encrypted:
        raise HTTPException(status_code=400, detail="Initiate MFA setup first.")
    secret = decrypt_mfa_secret(user.mfa_secret_encrypted)
    if not verify_totp_code(secret, payload.code):
        log_security_event(db, "MFA_ENABLE_FAILED", severity="HIGH", user_id=user.id, request=request)
        db.commit()
        raise HTTPException(status_code=401, detail="Invalid 6-digit authenticator code.")

    user.mfa_enabled = True
    user.login_count = int(user.login_count or 0) + 1
    _, access_jwt, raw_refresh = create_user_session(db, user, request, mfa_verified=True)
    log_audit(db, "MFA_ENABLED", actor_user_id=user.id, target_user_id=user.id, request=request)
    log_audit(db, "LOGIN", actor_user_id=user.id, target_user_id=user.id, request=request, metadata={"mfa": True})
    db.commit()

    response.delete_cookie(key=MFA_CHALLENGE_COOKIE, path="/", domain=settings.cookie_domain)
    csrf_token = set_auth_cookies(response, access_token=access_jwt, refresh_token=raw_refresh, role=user.role)
    return {"ok": True, "role": user.role, "email": user.email, "login_count": user.login_count, "csrf_token": csrf_token}


@router.post("/mfa/verify")
def mfa_verify(payload: MfaVerifyPayload, request: Request, response: Response, db: Session = Depends(get_db)):
    settings = get_settings()
    user = _resolve_challenge_user(request, db)
    if not user.mfa_enabled or not user.mfa_secret_encrypted:
        raise HTTPException(status_code=400, detail="MFA setup required.")
    secret = decrypt_mfa_secret(user.mfa_secret_encrypted)
    if not verify_totp_code(secret, payload.code):
        log_security_event(db, "MFA_VERIFY_FAILED", severity="HIGH", user_id=user.id, request=request)
        db.commit()
        raise HTTPException(status_code=401, detail="Invalid 6-digit authenticator code.")

    user.login_count = int(user.login_count or 0) + 1
    _, access_jwt, raw_refresh = create_user_session(db, user, request, mfa_verified=True)
    log_audit(db, "LOGIN", actor_user_id=user.id, target_user_id=user.id, request=request, metadata={"mfa": True})
    db.commit()

    response.delete_cookie(key=MFA_CHALLENGE_COOKIE, path="/", domain=settings.cookie_domain)
    csrf_token = set_auth_cookies(response, access_token=access_jwt, refresh_token=raw_refresh, role=user.role)
    return {"ok": True, "role": user.role, "email": user.email, "login_count": user.login_count, "csrf_token": csrf_token}


@router.post("/reauth", dependencies=[Depends(require_csrf)])
def super_admin_reauth(
    payload: ReauthPayload,
    request: Request,
    principal: tuple[User, UserSession] = Depends(get_current_principal),
    db: Session = Depends(get_db),
):
    user, sess = principal
    if user.role != "SUPER_ADMIN":
        raise HTTPException(status_code=403, detail="Super Admin authorization required.")
    if not verify_password(payload.password, user.password_hash):
        log_security_event(db, "REAUTH_FAILED", severity="HIGH", user_id=user.id, request=request)
        db.commit()
        raise HTTPException(status_code=401, detail="Invalid credentials.")
    if not user.mfa_secret_encrypted or not verify_totp_code(decrypt_mfa_secret(user.mfa_secret_encrypted), payload.totp_code):
        log_security_event(db, "REAUTH_MFA_FAILED", severity="HIGH", user_id=user.id, request=request)
        db.commit()
        raise HTTPException(status_code=401, detail="Invalid authenticator code.")
    settings = get_settings()
    sess.last_reauth_at = utcnow()
    db.commit()
    return {
        "ok": True,
        "reauthenticated_until": (sess.last_reauth_at + timedelta(minutes=settings.super_admin_reauth_minutes)).isoformat(),
        "reauth_minutes": settings.super_admin_reauth_minutes,
    }


@router.post("/refresh")
def refresh_tokens(request: Request, response: Response, db: Session = Depends(get_db)):
    raw_refresh = request.cookies.get(REFRESH_COOKIE, "")
    status, user, _sess, new_access, new_refresh = rotate_refresh_session(db, raw_refresh, request)
    if status != "OK" or user is None or new_access is None or new_refresh is None:
        clear_auth_cookies(response)
        detail = (
            "Suspicious refresh token reuse detected. Session family revoked."
            if status == "REUSE_DETECTED"
            else "Refresh session invalid or expired."
        )
        raise HTTPException(status_code=401, detail=detail)

    csrf_token = set_auth_cookies(response, access_token=new_access, refresh_token=new_refresh, role=user.role)
    return {"ok": True, "role": user.role, "csrf_token": csrf_token}


@router.post("/logout", dependencies=[Depends(require_csrf)])
def logout(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    raw_refresh = request.cookies.get(REFRESH_COOKIE, "")
    if raw_refresh:
        sess = db.execute(
            select(UserSession).where(UserSession.refresh_token_hash == sha256_hex(raw_refresh), UserSession.revoked_at.is_(None))
        ).scalar_one_or_none()
        if sess:
            sess.revoked_at = utcnow()
            sess.revoke_reason = "user_logout"
            log_audit(db, "LOGOUT", actor_user_id=sess.user_id, target_user_id=sess.user_id, request=request)
            db.commit()
    clear_auth_cookies(response)
    return {"ok": True}


@router.post("/logout-all", dependencies=[Depends(require_csrf)])
def logout_all(
    request: Request,
    response: Response,
    principal: tuple[User, UserSession] = Depends(get_current_principal),
    db: Session = Depends(get_db),
):
    user, _ = principal
    count = revoke_all_user_sessions(db, user.id, "logout_all")
    log_audit(
        db,
        "SESSION_REVOKED",
        actor_user_id=user.id,
        target_user_id=user.id,
        gym_id=user.gym_id,
        request=request,
        metadata={"scope": "all", "count": count},
    )
    db.commit()
    clear_auth_cookies(response)
    return {"ok": True, "revoked_count": count}


@router.post("/forgot-password")
def forgot_password(payload: ForgotPasswordPayload, request: Request, db: Session = Depends(get_db)):
    settings = get_settings()
    ip, _ = extract_client_meta(request)
    email = payload.email.strip().lower()
    if not rate_limiter.check(f"forgot:{ip}", 10, 600):
        raise HTTPException(status_code=429, detail="Too many requests. Try again later.")

    user = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
    if user and user.status == "ACTIVE":
        raw_token = _issue_one_time_token(db, user.id, "PASSWORD_RESET", minutes=30)
        db.commit()
        user_gym = db.execute(select(Gym).where(Gym.id == user.gym_id)).scalar_one_or_none() if user.gym_id else None
        send_templated_email(
            user.email,
            "password_reset",
            {
                "app_name": user_gym.name if user_gym else settings.gym_name,
                "full_name": user.full_name,
                "expiry_minutes": "30",
                "action_url": f"{settings.app_base_url}/reset-password?token={raw_token}",
            },
            gym=user_gym,
            reply_to=settings.initial_super_admin_email if user.gym_id is None else None,
        )
    return {"message": "If an active account matches that email, a reset link has been sent."}


def _redeem_password_token(db: Session, raw_token: str, new_password: str, allowed_purposes: tuple[str, ...], request: Request) -> User:
    strength_err = validate_password_strength(new_password)
    if strength_err:
        raise HTTPException(status_code=422, detail=strength_err)

    now = utcnow()
    token_row = db.execute(
        select(OneTimeToken).where(
            OneTimeToken.token_hash == sha256_hex(raw_token.strip()),
            OneTimeToken.purpose.in_(allowed_purposes),
        )
    ).scalar_one_or_none()
    if not token_row or token_row.used_at is not None or token_row.expires_at <= now:
        raise HTTPException(status_code=410, detail="This token is invalid or has expired.")

    user = db.execute(select(User).where(User.id == token_row.user_id)).scalar_one_or_none()
    if not user or user.status != "ACTIVE":
        raise HTTPException(status_code=403, detail="Account must be ACTIVE before setting or resetting a password.")

    user.password_hash = hash_password(new_password)
    if user.email_verified_at is None:
        user.email_verified_at = now
    token_row.used_at = now

    db.execute(
        update(OneTimeToken)
        .where(
            OneTimeToken.user_id == user.id,
            OneTimeToken.purpose.in_(("PASSWORD_SETUP", "PASSWORD_RESET", "INVITATION")),
            OneTimeToken.used_at.is_(None),
        )
        .values(used_at=now)
    )
    revoke_all_user_sessions(db, user.id, "password_updated")
    log_audit(
        db,
        "PASSWORD_RESET" if token_row.purpose == "PASSWORD_RESET" else "PASSWORD_CHANGED",
        actor_user_id=user.id,
        target_user_id=user.id,
        gym_id=user.gym_id,
        request=request,
    )
    db.commit()
    return user


@router.post("/set-password")
def set_password(payload: TokenPasswordPayload, request: Request, response: Response, db: Session = Depends(get_db)):
    _redeem_password_token(db, payload.token, payload.new_password, ("PASSWORD_SETUP", "INVITATION"), request)
    clear_auth_cookies(response)
    return {"message": "Password set successfully. You can now sign in."}


@router.post("/reset-password")
def reset_password(payload: TokenPasswordPayload, request: Request, response: Response, db: Session = Depends(get_db)):
    _redeem_password_token(db, payload.token, payload.new_password, ("PASSWORD_RESET",), request)
    clear_auth_cookies(response)
    return {"message": "Password reset successfully. Please sign in with your new password."}


@router.post("/change-password", dependencies=[Depends(require_csrf)])
def change_password(
    payload: ChangePasswordPayload,
    request: Request,
    response: Response,
    principal: tuple[User, UserSession] = Depends(get_current_principal),
    db: Session = Depends(get_db),
):
    user, _ = principal
    if not verify_password(payload.current_password, user.password_hash):
        raise HTTPException(status_code=401, detail="Current password is incorrect.")
    strength_err = validate_password_strength(payload.new_password)
    if strength_err:
        raise HTTPException(status_code=422, detail=strength_err)

    now = utcnow()
    user.password_hash = hash_password(payload.new_password)
    db.execute(
        update(OneTimeToken)
        .where(
            OneTimeToken.user_id == user.id,
            OneTimeToken.purpose.in_(("PASSWORD_SETUP", "PASSWORD_RESET", "INVITATION")),
            OneTimeToken.used_at.is_(None),
        )
        .values(used_at=now)
    )
    revoke_all_user_sessions(db, user.id, "password_changed")
    log_audit(db, "PASSWORD_CHANGED", actor_user_id=user.id, target_user_id=user.id, gym_id=user.gym_id, request=request)
    db.commit()
    clear_auth_cookies(response)
    return {"message": "Password changed. Please sign in again."}


@router.post("/verify-email")
def verify_email(payload: VerifyEmailPayload, request: Request, db: Session = Depends(get_db)):
    now = utcnow()
    row = db.execute(
        select(OneTimeToken).where(
            OneTimeToken.token_hash == sha256_hex(payload.token.strip()),
            OneTimeToken.purpose == "EMAIL_VERIFY",
        )
    ).scalar_one_or_none()
    if not row or row.used_at is not None or row.expires_at <= now:
        raise HTTPException(status_code=410, detail="Verification link is invalid or expired.")
    user = db.execute(select(User).where(User.id == row.user_id)).scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="Account not found.")
    user.email_verified_at = now
    row.used_at = now
    log_audit(db, "EMAIL_VERIFIED", actor_user_id=user.id, target_user_id=user.id, gym_id=user.gym_id, request=request)
    db.commit()
    return {"message": "Email verified."}


@router.get("/me")
def auth_me(principal: tuple[User, UserSession] = Depends(get_current_principal), db: Session = Depends(get_db)):
    user, sess = principal
    settings = get_settings()
    gym = db.execute(select(Gym).where(Gym.id == user.gym_id)).scalar_one_or_none() if user.gym_id else None
    reauth_expires_at = None
    if user.role == "SUPER_ADMIN" and sess.last_reauth_at:
        reauth_expires_at = (
            sess.last_reauth_at + timedelta(minutes=settings.super_admin_reauth_minutes)
        ).isoformat()
    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "phone": user.phone or "",
        "member_code": user.member_code,
        "role": user.role,
        "status": user.status,
        "gym_id": user.gym_id,
        "gym_name": gym.name if gym else None,
        "mfa_enabled": user.mfa_enabled,
        "email_verified": bool(user.email_verified_at),
        "login_count": int(user.login_count or 0),
        "session_id": sess.id,
        "session_expires_at": sess.expires_at.isoformat(),
        "reauth_expires_at": reauth_expires_at,
        "mfa_reauth_minutes": settings.super_admin_reauth_minutes if user.role == "SUPER_ADMIN" else None,
    }


@router.get("/sessions")
def list_my_sessions(principal: tuple[User, UserSession] = Depends(get_current_principal), db: Session = Depends(get_db)):
    user, current_sess = principal
    rows = (
        db.execute(
            select(UserSession)
            .where(UserSession.user_id == user.id)
            .order_by(UserSession.created_at.desc())
            .limit(25)
        )
        .scalars()
        .all()
    )
    return {
        "sessions": [
            {
                "id": s.id,
                "current": s.id == current_sess.id,
                "device_name": s.device_name,
                "ip_address": s.ip_address,
                "created_at": s.created_at.isoformat(),
                "last_activity_at": s.last_activity_at.isoformat(),
                "expires_at": s.expires_at.isoformat(),
                "revoked_at": s.revoked_at.isoformat() if s.revoked_at else None,
                "revoke_reason": s.revoke_reason,
            }
            for s in rows
        ]
    }


@router.delete("/sessions/{session_id}", dependencies=[Depends(require_csrf)])
def revoke_my_session(
    session_id: str,
    request: Request,
    principal: tuple[User, UserSession] = Depends(get_current_principal),
    db: Session = Depends(get_db),
):
    user, _ = principal
    sess = db.execute(
        select(UserSession).where(UserSession.id == session_id, UserSession.user_id == user.id)
    ).scalar_one_or_none()
    if not sess:
        raise HTTPException(status_code=404, detail="Session not found.")
    if sess.revoked_at is None:
        sess.revoked_at = utcnow()
        sess.revoke_reason = "revoked_by_user"
        log_audit(
            db,
            "SESSION_REVOKED",
            actor_user_id=user.id,
            target_user_id=user.id,
            gym_id=user.gym_id,
            resource_type="session",
            resource_id=session_id,
            request=request,
        )
        db.commit()
    return {"ok": True}
