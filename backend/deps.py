from datetime import timedelta

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from audit import log_security_event
from database import get_db
from models import User, UserSession
from security import ACCESS_COOKIE, utcnow, validate_active_session_for_access, verify_csrf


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
    if not sess.last_reauth_at or (sess.last_reauth_at + timedelta(minutes=15)) < utcnow():
        raise HTTPException(
            status_code=403,
            detail="Recent MFA re-authentication required for this sensitive operation.",
        )
    return user, sess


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
