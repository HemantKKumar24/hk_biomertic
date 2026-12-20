import hmac
from datetime import timedelta

from fastapi import Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from audit import log_security_event
from config import get_settings
from database import get_db
from models import Gym, ScannerDevice, User, UserSession
from security import ACCESS_COOKIE, sha256_hex, utcnow, validate_active_session_for_access, verify_csrf

SCANNER_COOKIE = "tmf_scanner"


def get_current_principal(
    request: Request,
    db: Session = Depends(get_db),
) -> tuple[User, UserSession]:
    token = request.cookies.get(ACCESS_COOKIE)
    if not token:
        raise HTTPException(status_code=401, detail="Authentication required.")
    return validate_active_session_for_access(db, token)


def require_csrf(request: Request) -> None:
    verify_csrf(request)


def require_user(
    request: Request,
    principal: tuple[User, UserSession] = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> tuple[User, UserSession]:
    user, sess = principal
    if user.role != "USER":
        log_security_event(
            db,
            "UNAUTHORIZED_ROLE_ACCESS",
            severity="MEDIUM",
            user_id=user.id,
            gym_id=user.gym_id,
            request=request,
            details={"expected_role": "USER", "actual_role": user.role, "path": request.url.path},
        )
        db.commit()
        raise HTTPException(status_code=403, detail="Member access required.")
    return user, sess


def require_admin(
    request: Request,
    principal: tuple[User, UserSession] = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> tuple[User, UserSession]:
    user, sess = principal
    if user.role != "ADMIN" or user.gym_id is None:
        log_security_event(
            db,
            "UNAUTHORIZED_ROLE_ACCESS",
            severity="HIGH",
            user_id=user.id,
            gym_id=user.gym_id,
            request=request,
            details={"expected_role": "ADMIN", "actual_role": user.role, "path": request.url.path},
        )
        db.commit()
        raise HTTPException(status_code=403, detail="Gym Admin access required.")
    return user, sess


def require_super_admin(
    request: Request,
    principal: tuple[User, UserSession] = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> tuple[User, UserSession]:
    user, sess = principal
    if user.role != "SUPER_ADMIN":
        log_security_event(
            db,
            "PRIVILEGE_ESCALATION_ATTEMPT",
            severity="CRITICAL",
            user_id=user.id,
            gym_id=user.gym_id,
            request=request,
            details={"expected_role": "SUPER_ADMIN", "actual_role": user.role, "path": request.url.path},
        )
        db.commit()
        raise HTTPException(status_code=403, detail="Super Admin authorization required.")
    return user, sess


def require_super_admin_reauth(
    principal: tuple[User, UserSession] = Depends(require_super_admin),
) -> tuple[User, UserSession]:
    user, sess = principal
    settings = get_settings()
    if not sess.last_reauth_at or (sess.last_reauth_at + timedelta(minutes=settings.super_admin_reauth_minutes)) < utcnow():
        raise HTTPException(
            status_code=403,
            detail="Recent MFA re-authentication required for this sensitive operation.",
        )
    return user, sess


def _reject_scanner(db: Session, request: Request, code: str, detail: str, *, status_code: int = 401, gym_id: int | None = None):
    log_security_event(
        db,
        "SCANNER_AUTH_FAILED",
        severity="MEDIUM",
        gym_id=gym_id,
        request=request,
        details={"result": code, "path": request.url.path},
    )
    db.commit()
    raise HTTPException(status_code=status_code, detail={"result": code, "message": detail})


def require_scanner_device(
    request: Request,
    db: Session = Depends(get_db),
) -> tuple[ScannerDevice, Gym]:
    cookie_token = request.cookies.get(SCANNER_COOKIE, "")
    header_token = request.headers.get("x-scanner-token", "").strip()
    using_cookie = bool(cookie_token and not header_token)
    raw_token = header_token or cookie_token
    if not raw_token or "." not in raw_token:
        _reject_scanner(db, request, "SCANNER_UNAUTHENTICATED", "Scanner device authentication required.", status_code=401)

    if using_cookie and request.method not in {"GET", "HEAD", "OPTIONS"}:
        verify_csrf(request)

    device_id_part, secret_part = raw_token.split(".", 1)
    device = db.execute(
        select(ScannerDevice).where(ScannerDevice.device_identifier == device_id_part.strip().upper())
    ).scalar_one_or_none()
    if not device:
        _reject_scanner(db, request, "SCANNER_UNAUTHENTICATED", "Scanner credential is invalid or unpaired.", status_code=401)

    if device.revoked_at is not None or device.status == "REVOKED":
        _reject_scanner(db, request, "SCANNER_REVOKED", "Scanner device has been revoked.", status_code=403, gym_id=device.gym_id)
    if device.status != "ACTIVE":
        _reject_scanner(db, request, "SCANNER_INACTIVE", "Scanner device is suspended or inactive.", status_code=403, gym_id=device.gym_id)

    if not device.credential_hash or not hmac.compare_digest(sha256_hex(secret_part), device.credential_hash):
        _reject_scanner(db, request, "SCANNER_UNAUTHENTICATED", "Invalid scanner credential.", status_code=401, gym_id=device.gym_id)

    gym = db.execute(select(Gym).where(Gym.id == device.gym_id)).scalar_one_or_none()
    if not gym:
        _reject_scanner(db, request, "GYM_NOT_FOUND", "Scanner gym not found.", status_code=404, gym_id=device.gym_id)
    if gym.status != "ACTIVE":
        _reject_scanner(db, request, "GYM_INACTIVE", "Gym workspace is inactive.", status_code=403, gym_id=device.gym_id)

    device.last_seen_at = utcnow()
    db.commit()
    return device, gym


def assert_same_gym(
    db: Session,
    admin_user: User,
    target_gym_id: int | None,
    *,
    request: Request | None = None,
    resource_type: str = "",
    resource_id: str | int = "",
) -> None:
    if admin_user.gym_id is None or target_gym_id != admin_user.gym_id:
        log_security_event(
            db,
            "CROSS_TENANT_ACCESS_ATTEMPT",
            severity="HIGH",
            user_id=admin_user.id,
            gym_id=admin_user.gym_id,
            request=request,
            details={
                "target_gym_id": target_gym_id,
                "resource_type": resource_type,
                "resource_id": str(resource_id),
            },
        )
        db.commit()
        raise HTTPException(status_code=403, detail="Cross-tenant access is forbidden.")
