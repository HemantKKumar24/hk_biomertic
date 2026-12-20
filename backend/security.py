import hashlib
import hmac
import secrets
import time
import uuid
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone

import jwt
import pyotp
from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from cryptography.fernet import Fernet, InvalidToken
from fastapi import HTTPException, Request, Response
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from audit import extract_client_meta, log_security_event
from config import ConfigurationError, get_settings
from models import Gym, User, UserSession

ACCESS_COOKIE = "tmf_access"
REFRESH_COOKIE = "tmf_refresh"
CSRF_COOKIE = "tmf_csrf"
MFA_CHALLENGE_COOKIE = "tmf_mfa_challenge"

_password_hasher = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=2, hash_len=32, salt_len=16, type=Type.ID)
_DUMMY_PASSWORD_HASH = _password_hasher.hash(secrets.token_urlsafe(32))


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def sha256_hex(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def hash_password(password: str) -> str:
    return _password_hasher.hash(password)


def verify_password(password: str, stored_hash: str | None) -> bool:
    if not stored_hash or len(password) > 128:
        try:
            _password_hasher.verify(_DUMMY_PASSWORD_HASH, password or "invalid")
        except Exception:
            pass
        return False
    try:
        return _password_hasher.verify(stored_hash, password)
    except (VerifyMismatchError, InvalidHashError):
        return False


def validate_password_strength(password: str) -> str | None:
    if not 12 <= len(password) <= 128:
        return "Password must be between 12 and 128 characters."
    has_upper = any(c.isupper() for c in password)
    has_lower = any(c.islower() for c in password)
    has_digit = any(c.isdigit() for c in password)
    if not (has_upper and has_lower and has_digit):
        return "Password must include uppercase, lowercase, and numeric characters."
    return None


def _get_fernet() -> Fernet:
    settings = get_settings()
    if not settings.mfa_encryption_key:
        raise ConfigurationError("MFA_ENCRYPTION_KEY is not configured.")
    try:
        return Fernet(settings.mfa_encryption_key.encode("utf-8"))
    except Exception as exc:
        raise ConfigurationError("MFA_ENCRYPTION_KEY must be a valid 32-byte URL-safe base64 Fernet key.") from exc


def encrypt_mfa_secret(secret: str) -> str:
    return _get_fernet().encrypt(secret.encode("utf-8")).decode("utf-8")


def decrypt_mfa_secret(token: str) -> str:
    try:
        return _get_fernet().decrypt(token.encode("utf-8")).decode("utf-8")
    except InvalidToken as exc:
        raise HTTPException(status_code=500, detail="Stored MFA configuration is unreadable.") from exc


def generate_totp_secret() -> str:
    return pyotp.random_base32()


def totp_provisioning_uri(secret: str, email: str, issuer: str) -> str:
    return pyotp.TOTP(secret).provisioning_uri(name=email, issuer_name=issuer)


def verify_totp_code(secret: str, code: str) -> bool:
    clean = "".join(ch for ch in (code or "") if ch.isdigit())
    if len(clean) != 6:
        return False
    return pyotp.TOTP(secret).verify(clean, valid_window=1)


def create_access_jwt(user_id: int, role: str, jti: str, expires_delta: timedelta | None = None) -> str:
    settings = get_settings()
    if not settings.jwt_private_key:
        raise ConfigurationError("JWT_PRIVATE_KEY is not configured.")
    now = utcnow()
    ttl = expires_delta or timedelta(minutes=settings.access_minutes_for_role(role))
    payload = {
        "sub": str(user_id),
        "jti": jti,
        "role": role,
        "iat": int(now.timestamp()),
        "exp": int((now + ttl).timestamp()),
        "iss": settings.jwt_issuer,
        "aud": settings.jwt_audience,
    }
    return jwt.encode(payload, settings.jwt_private_key, algorithm=settings.jwt_algorithm)


def decode_access_jwt(token: str) -> dict:
    settings = get_settings()
    if not settings.jwt_public_key:
        raise ConfigurationError("JWT_PUBLIC_KEY is not configured.")
    return jwt.decode(
        token,
        settings.jwt_public_key,
        algorithms=[settings.jwt_algorithm],
        issuer=settings.jwt_issuer,
        audience=settings.jwt_audience,
        options={"require": ["sub", "jti", "role", "iat", "exp", "iss", "aud"]},
    )


def create_mfa_challenge_jwt(user_id: int) -> str:
    settings = get_settings()
    if not settings.jwt_private_key:
        raise ConfigurationError("JWT_PRIVATE_KEY is not configured.")
    now = utcnow()
    payload = {
        "sub": str(user_id),
        "jti": secrets.token_urlsafe(16),
        "role": "MFA_CHALLENGE",
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=5)).timestamp()),
        "iss": settings.jwt_issuer,
        "aud": settings.jwt_audience,
    }
    return jwt.encode(payload, settings.jwt_private_key, algorithm=settings.jwt_algorithm)


def set_auth_cookies(
    response: Response,
    *,
    access_token: str,
    refresh_token: str,
    role: str,
    csrf_token: str | None = None,
) -> str:
    settings = get_settings()
    access_max_age = settings.access_minutes_for_role(role) * 60
    refresh_max_age = settings.refresh_seconds_for_role(role)
    csrf_val = csrf_token or secrets.token_urlsafe(32)

    response.set_cookie(
        key=ACCESS_COOKIE,
        value=access_token,
        max_age=access_max_age,
        path="/",
        domain=settings.cookie_domain,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
    )
    response.set_cookie(
        key=REFRESH_COOKIE,
        value=refresh_token,
        max_age=refresh_max_age,
        path="/",
        domain=settings.cookie_domain,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
    )
    response.set_cookie(
        key=CSRF_COOKIE,
        value=csrf_val,
        max_age=refresh_max_age,
        path="/",
        domain=settings.cookie_domain,
        httponly=False,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
    )
    return csrf_val


def clear_auth_cookies(response: Response) -> None:
    settings = get_settings()
    for name in (ACCESS_COOKIE, REFRESH_COOKIE, CSRF_COOKIE, MFA_CHALLENGE_COOKIE):
        response.delete_cookie(
            key=name,
            path="/",
            domain=settings.cookie_domain,
            httponly=(name != CSRF_COOKIE),
            secure=settings.cookie_secure,
            samesite=settings.cookie_samesite,
        )


def parse_device_name(user_agent: str) -> str:
    ua = (user_agent or "").lower()
    os_name = "Windows" if "windows" in ua else "macOS" if "mac os" in ua else "Android" if "android" in ua else "iOS" if "iphone" in ua or "ipad" in ua else "Linux" if "linux" in ua else "Unknown OS"
    browser = "Edge" if "edg/" in ua else "Chrome" if "chrome/" in ua else "Firefox" if "firefox/" in ua else "Safari" if "safari/" in ua else "API Client"
    return f"{browser} on {os_name}"[:120]


def create_user_session(
    db: Session,
    user: User,
    request: Request,
    *,
    mfa_verified: bool = False,
    token_family_id: str | None = None,
    absolute_expires_at: datetime | None = None,
) -> tuple[UserSession, str, str]:
    settings = get_settings()
    now = utcnow()
    jti = secrets.token_urlsafe(24)
    family = token_family_id or secrets.token_urlsafe(16)
    raw_refresh = secrets.token_urlsafe(48)
    refresh_cap = now + timedelta(seconds=settings.refresh_seconds_for_role(user.role))
    absolute_cap = absolute_expires_at or (now + timedelta(seconds=settings.absolute_seconds_for_role(user.role)))
    expires_at = min(refresh_cap, absolute_cap)

    ip, ua = extract_client_meta(request)
    sess = UserSession(
        id=str(uuid.uuid4()),
        user_id=user.id,
        jti=jti,
        token_family_id=family,
        refresh_token_hash=sha256_hex(raw_refresh),
        mfa_verified=mfa_verified,
        last_reauth_at=now if mfa_verified else None,
        created_at=now,
        last_activity_at=now,
        expires_at=expires_at,
        ip_address=ip,
        user_agent=ua,
        device_name=parse_device_name(ua),
    )
    db.add(sess)
    access_jwt = create_access_jwt(user.id, user.role, jti)
    return sess, access_jwt, raw_refresh


def revoke_all_user_sessions(db: Session, user_id: int, reason: str) -> int:
    now = utcnow()
    res = db.execute(
        update(UserSession)
        .where(UserSession.user_id == user_id, UserSession.revoked_at.is_(None))
        .values(revoked_at=now, revoke_reason=reason[:80])
    )
    return int(res.rowcount or 0)


def validate_active_session_for_access(db: Session, token: str) -> tuple[User, UserSession]:
    try:
        claims = decode_access_jwt(token)
    except jwt.PyJWTError as exc:
        raise HTTPException(status_code=401, detail="Invalid or expired access token.") from exc

    if claims.get("role") == "MFA_CHALLENGE":
        raise HTTPException(status_code=401, detail="MFA verification required.")

    user_id = int(claims["sub"])
    jti = str(claims["jti"])
    now = utcnow()
    settings = get_settings()

    sess = db.execute(select(UserSession).where(UserSession.jti == jti, UserSession.user_id == user_id)).scalar_one_or_none()
    if not sess or sess.revoked_at is not None:
        raise HTTPException(status_code=401, detail="Session has been revoked.")

    user = db.execute(select(User).where(User.id == user_id)).scalar_one_or_none()
    if not user or user.status != "ACTIVE" or user.role != claims.get("role"):
        sess.revoked_at = now
        sess.revoke_reason = "account_inactive_or_role_changed"
        db.commit()
        raise HTTPException(status_code=401, detail="Account is not active or role changed.")

    if user.role != "SUPER_ADMIN":
        gym = db.execute(select(Gym).where(Gym.id == user.gym_id)).scalar_one_or_none()
        if not gym or gym.status != "ACTIVE":
            raise HTTPException(status_code=403, detail="Gym account is suspended or deactivated.")

    if sess.expires_at <= now:
        sess.revoked_at = now
        sess.revoke_reason = "absolute_timeout"
        db.commit()
        raise HTTPException(status_code=401, detail="Session expired. Sign in again.")

    idle_limit = timedelta(seconds=settings.idle_seconds_for_role(user.role))
    if sess.last_activity_at + idle_limit <= now:
        sess.revoked_at = now
        sess.revoke_reason = "idle_timeout"
        db.commit()
        raise HTTPException(status_code=401, detail="Session timed out due to inactivity.")

    if user.role == "SUPER_ADMIN" and not sess.mfa_verified:
        raise HTTPException(status_code=401, detail="Super Admin MFA verification required.")

    sess.last_activity_at = now
    db.commit()
    return user, sess


def rotate_refresh_session(
    db: Session,
    raw_refresh: str,
    request: Request,
) -> tuple[str, User | None, UserSession | None, str | None, str | None]:
    if not raw_refresh:
        return "MISSING", None, None, None, None

    settings = get_settings()
    now = utcnow()
    token_hash = sha256_hex(raw_refresh)
    sess = db.execute(select(UserSession).where(UserSession.refresh_token_hash == token_hash)).scalar_one_or_none()
    if not sess:
        return "INVALID", None, None, None, None

    if sess.revoked_at is not None:
        db.execute(
            update(UserSession)
            .where(UserSession.token_family_id == sess.token_family_id, UserSession.revoked_at.is_(None))
            .values(revoked_at=now, revoke_reason="refresh_token_reuse_detected")
        )
        log_security_event(
            db,
            "REFRESH_TOKEN_REUSE",
            severity="HIGH",
            user_id=sess.user_id,
            request=request,
            details={"token_family_id": sess.token_family_id, "session_id": sess.id},
        )
        db.commit()
        return "REUSE_DETECTED", None, None, None, None

    user = db.execute(select(User).where(User.id == sess.user_id)).scalar_one_or_none()
    if not user or user.status != "ACTIVE":
        sess.revoked_at = now
        sess.revoke_reason = "account_inactive"
        db.commit()
        return "INACTIVE", None, None, None, None

    if sess.expires_at <= now:
        sess.revoked_at = now
        sess.revoke_reason = "absolute_timeout"
        db.commit()
        return "EXPIRED", None, None, None, None

    idle_limit = timedelta(seconds=settings.idle_seconds_for_role(user.role))
    if sess.last_activity_at + idle_limit <= now:
        sess.revoked_at = now
        sess.revoke_reason = "idle_timeout"
        db.commit()
        return "EXPIRED", None, None, None, None

    if user.role == "SUPER_ADMIN" and not sess.mfa_verified:
        return "MFA_REQUIRED", None, None, None, None

    # Revoke old token A and issue rotated token B in the same token family
    sess.revoked_at = now
    sess.revoke_reason = "rotated"
    new_sess, new_access, new_refresh = create_user_session(
        db,
        user,
        request,
        mfa_verified=sess.mfa_verified,
        token_family_id=sess.token_family_id,
        absolute_expires_at=sess.expires_at,
    )
    new_sess.last_reauth_at = sess.last_reauth_at
    db.commit()
    return "OK", user, new_sess, new_access, new_refresh


def verify_csrf(request: Request) -> None:
    if request.method in {"GET", "HEAD", "OPTIONS"}:
        return
    cookie_csrf = request.cookies.get(CSRF_COOKIE, "")
    header_csrf = request.headers.get("x-csrf-token", "")
    if not cookie_csrf or not header_csrf or not hmac.compare_digest(cookie_csrf, header_csrf):
        raise HTTPException(status_code=403, detail="CSRF verification failed.")


class SlidingWindowRateLimiter:
    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str, limit: int, window_seconds: int) -> bool:
        now = time.monotonic()
        q = self._hits[key]
        cutoff = now - window_seconds
        while q and q[0] < cutoff:
            q.popleft()
        if len(q) >= limit:
            return False
        q.append(now)
        return True

    def reset(self, key: str) -> None:
        self._hits.pop(key, None)


rate_limiter = SlidingWindowRateLimiter()
