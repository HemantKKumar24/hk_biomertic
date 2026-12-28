import re
import secrets
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Any

from fastapi import Request
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from audit import log_audit, log_security_event
from helpers import (
    compute_effective_membership_status,
    compute_membership_payment_summary,
    compute_user_streak,
    enforce_pending_payment_suspension,
    format_gym_time,
    gym_today,
)
from models import Gym, Membership, ScannerDevice, User, Visit
from qr_service import get_persisted_member_qr, verify_qr_credential
from security import sha256_hex, utcnow


@dataclass(frozen=True)
class IdentityInput:
    method: str
    credential: str


@dataclass(frozen=True)
class ResolvedIdentity:
    user_id: int | None
    member_code: str
    gym_id: int | None
    method: str
    qr_signature_valid: bool | None = None
    qr_decoded: dict | None = None
    error_code: str = ""
    error_message: str = ""


@dataclass(frozen=True)
class CheckInOutcome:
    granted: bool
    result_code: str
    message: str
    http_status: int
    member: dict[str, Any] | None = None
    checked_in_at: str = ""
    qr_payload: str = ""
    qr_version: int = 0
    qr_signature_valid: bool | None = None
    qr_decoded: dict | None = None
    streak: dict[str, Any] | None = None


_DENIAL_HTTP_STATUS = {
    "SCANNER_UNAUTHENTICATED": 401,
    "SCANNER_INACTIVE": 403,
    "SCANNER_REVOKED": 403,
    "SCANNER_WRONG_GYM": 403,
    "SCANNER_IDENTITY_MISMATCH": 403,
    "GYM_NOT_FOUND": 404,
    "GYM_INACTIVE": 403,
    "MEMBER_NOT_FOUND": 404,
    "MEMBER_WRONG_GYM": 403,
    "ACCOUNT_INACTIVE": 403,
    "ACCOUNT_SUSPENDED": 403,
    "ACCOUNT_DEACTIVATED": 403,
    "MEMBERSHIP_NOT_FOUND": 409,
    "MEMBERSHIP_NOT_STARTED": 409,
    "MEMBERSHIP_EXPIRED": 409,
    "MEMBERSHIP_PAUSED": 409,
    "PAYMENT_RESTRICTED": 409,
    "INVALID_QR": 403,
    "QR_REVOKED": 403,
    "QR_WRONG_MEMBER": 403,
    "QR_WRONG_GYM": 403,
    "QR_MALFORMED": 400,
    "ALREADY_CHECKED_IN": 409,
    "RATE_LIMITED": 429,
    "SERVICE_UNAVAILABLE": 503,
    "INTERNAL_ERROR": 400,
}


def _extract_member_code(raw: str) -> str:
    text = (raw or "").strip()
    if not text:
        return ""
    if "code=" in text.lower():
        match = re.search(r"[?&]code=([A-Za-z0-9-]{2,32})", text, flags=re.IGNORECASE)
        if match:
            return match.group(1).upper()
    return text.upper()


def resolve_identity(
    db: Session,
    identity: IdentityInput,
    *,
    expected_gym_id: int,
) -> ResolvedIdentity:
    method = (identity.method or "").strip().upper()
    raw = (identity.credential or "").strip()

    if method == "QR":
        if not raw.startswith("{"):
            return ResolvedIdentity(
                user_id=None,
                member_code="",
                gym_id=None,
                method=method,
                qr_signature_valid=False,
                error_code="QR_MALFORMED",
                error_message="QR check-in requires a signed QR pass payload.",
            )
        code, sig_valid, decoded, qr_code, reason = verify_qr_credential(
            db, raw, expected_gym_id=expected_gym_id
        )
        if qr_code != "OK" or sig_valid is not True:
            return ResolvedIdentity(
                user_id=None,
                member_code=code,
                gym_id=None,
                method=method,
                qr_signature_valid=sig_valid,
                qr_decoded=decoded,
                error_code=qr_code if qr_code != "OK" else "INVALID_QR",
                error_message=reason or "Invalid QR credential.",
            )
        user = db.execute(select(User).where(User.member_code == code, User.role == "USER")).scalar_one_or_none()
        if not user:
            return ResolvedIdentity(
                user_id=None,
                member_code=code,
                gym_id=None,
                method=method,
                qr_signature_valid=False,
                qr_decoded=decoded,
                error_code="MEMBER_NOT_FOUND",
                error_message="Member not found.",
            )
        return ResolvedIdentity(
            user_id=user.id,
            member_code=code,
            gym_id=user.gym_id,
            method=method,
            qr_signature_valid=True,
            qr_decoded=decoded,
        )

    if method == "MEMBER_ID":
        code = _extract_member_code(raw)
        if not code:
            return ResolvedIdentity(
                user_id=None,
                member_code="",
                gym_id=None,
                method=method,
                error_code="MEMBER_NOT_FOUND",
                error_message="Member ID is required.",
            )
        user = db.execute(select(User).where(User.member_code == code, User.role == "USER")).scalar_one_or_none()
        if not user:
            return ResolvedIdentity(
                user_id=None,
                member_code=code,
                gym_id=None,
                method=method,
                error_code="MEMBER_NOT_FOUND",
                error_message="Member not found.",
            )
        if user.gym_id != expected_gym_id:
            return ResolvedIdentity(
                user_id=user.id,
                member_code=code,
                gym_id=user.gym_id,
                method=method,
                error_code="MEMBER_WRONG_GYM",
                error_message="Member belongs to another gym.",
            )
        return ResolvedIdentity(
            user_id=user.id,
            member_code=code,
            gym_id=user.gym_id,
            method=method,
        )

    if method in {"BIOMETRIC", "NFC"}:
        return ResolvedIdentity(
            user_id=None,
            member_code="",
            gym_id=None,
            method=method,
            error_code="INTERNAL_ERROR",
            error_message=f"{method} hardware adapter is not connected on this server.",
        )

    return ResolvedIdentity(
        user_id=None,
        member_code="",
        gym_id=None,
        method=method or "UNKNOWN",
        error_code="INTERNAL_ERROR",
        error_message="Unsupported check-in method.",
    )


def _record_denial_audit(
    db: Session,
    *,
    result_code: str,
    gym_id: int | None,
    target_user_id: int | None,
    actor_user_id: int | None,
    scanner: ScannerDevice | None,
    method: str,
    source_type: str,
    request: Request | None,
) -> None:
    meta = {
        "result_code": result_code,
        "method": method,
        "source_type": source_type,
        "scanner_device": scanner.device_identifier if scanner else None,
    }
    if result_code in {"INVALID_QR", "QR_REVOKED", "QR_MALFORMED", "QR_WRONG_MEMBER"}:
        log_audit(
            db,
            "QR_VALIDATION_FAILED",
            actor_user_id=actor_user_id,
            target_user_id=target_user_id,
            gym_id=gym_id,
            resource_type="scanner_device" if scanner else "member_qr",
            resource_id=scanner.device_identifier if scanner else "",
            request=request,
            metadata=meta,
        )
    if result_code in {"SCANNER_WRONG_GYM", "QR_WRONG_GYM", "MEMBER_WRONG_GYM"}:
        log_security_event(
            db,
            "SCANNER_CROSS_TENANT_ATTEMPT",
            severity="HIGH",
            user_id=target_user_id or actor_user_id,
            gym_id=gym_id,
            request=request,
            details=meta,
        )
    if result_code == "SCANNER_IDENTITY_MISMATCH":
        log_security_event(
            db,
            "SCANNER_AUTH_FAILED",
            severity="HIGH",
            user_id=actor_user_id,
            gym_id=gym_id,
            request=request,
            details=meta,
        )
    action = "CHECK_IN_DUPLICATE" if result_code == "ALREADY_CHECKED_IN" else "CHECK_IN_DENIED"
    log_audit(
        db,
        action,
        actor_user_id=actor_user_id,
        target_user_id=target_user_id,
        gym_id=gym_id,
        resource_type="visit",
        resource_id=scanner.device_identifier if scanner else "",
        request=request,
        metadata=meta,
    )


def _deny(
    db: Session,
    result_code: str,
    message: str,
    *,
    gym_id: int | None,
    target_user_id: int | None = None,
    actor_user_id: int | None = None,
    scanner: ScannerDevice | None = None,
    method: str = "QR",
    source_type: str = "ADMIN_PORTAL",
    request: Request | None = None,
    member: dict[str, Any] | None = None,
    checked_in_at: str = "",
    qr_payload: str = "",
    qr_version: int = 0,
    qr_signature_valid: bool | None = None,
    qr_decoded: dict | None = None,
    streak: dict[str, Any] | None = None,
) -> CheckInOutcome:
    _record_denial_audit(
        db,
        result_code=result_code,
        gym_id=gym_id,
        target_user_id=target_user_id,
        actor_user_id=actor_user_id,
        scanner=scanner,
        method=method,
        source_type=source_type,
        request=request,
    )
    return CheckInOutcome(
        granted=False,
        result_code=result_code,
        message=message,
        http_status=_DENIAL_HTTP_STATUS.get(result_code, 400),
        member=member,
        checked_in_at=checked_in_at,
        qr_payload=qr_payload,
        qr_version=qr_version,
        qr_signature_valid=qr_signature_valid,
        qr_decoded=qr_decoded,
        streak=streak,
    )


def process_check_in(
    db: Session,
    identity: IdentityInput,
    *,
    gym_id: int,
    request: Request | None = None,
    scanner: ScannerDevice | None = None,
    client_scanner_id: str = "",
    source_type: str = "ADMIN_PORTAL",
    actor_user_id: int | None = None,
    record_visit: bool = True,
) -> CheckInOutcome:
    """
    Authoritative centralized check-in and access-validation engine.
    Invoked uniformly by /api/entry/check-in, /api/admin/check-in, /api/admin/qr/scan,
    and future QR / biometric hardware adapters.
    """
    method = (identity.method or "QR").strip().upper()
    now = utcnow()
    today = gym_today()

    # 1-6. Scanner device validation (when invoked via scanner device auth)
    if scanner is not None:
        if scanner.revoked_at is not None or scanner.status == "REVOKED":
            return _deny(
                db,
                "SCANNER_REVOKED",
                "Scanner device has been revoked.",
                gym_id=scanner.gym_id,
                actor_user_id=actor_user_id,
                scanner=scanner,
                method=method,
                source_type=source_type,
                request=request,
            )
        if scanner.status != "ACTIVE":
            return _deny(
                db,
                "SCANNER_INACTIVE",
                "Scanner device is suspended or inactive.",
                gym_id=scanner.gym_id,
                actor_user_id=actor_user_id,
                scanner=scanner,
                method=method,
                source_type=source_type,
                request=request,
            )
        if scanner.gym_id != gym_id:
            return _deny(
                db,
                "SCANNER_WRONG_GYM",
                "Scanner is not authorized for this gym.",
                gym_id=gym_id,
                actor_user_id=actor_user_id,
                scanner=scanner,
                method=method,
                source_type=source_type,
                request=request,
            )
        if client_scanner_id.strip() and client_scanner_id.strip().upper() != scanner.device_identifier.upper():
            return _deny(
                db,
                "SCANNER_IDENTITY_MISMATCH",
                "Client scanner ID does not match authenticated scanner device.",
                gym_id=gym_id,
                actor_user_id=actor_user_id,
                scanner=scanner,
                method=method,
                source_type=source_type,
                request=request,
            )

    # 7-8. Gym validation
    gym = db.execute(select(Gym).where(Gym.id == gym_id)).scalar_one_or_none()
    if not gym:
        return _deny(
            db,
            "GYM_NOT_FOUND",
            "Gym not found.",
            gym_id=None,
            actor_user_id=actor_user_id,
            scanner=scanner,
            method=method,
            source_type=source_type,
            request=request,
        )
    if gym.status != "ACTIVE":
        return _deny(
            db,
            "GYM_INACTIVE",
            "Gym workspace is suspended or deactivated.",
            gym_id=gym.id,
            actor_user_id=actor_user_id,
            scanner=scanner,
            method=method,
            source_type=source_type,
            request=request,
        )

    # 20-25. Identity resolution (QR signature/currency or Member ID)
    resolved = resolve_identity(db, identity, expected_gym_id=gym.id)
    if resolved.error_code:
        return _deny(
            db,
            resolved.error_code,
            resolved.error_message,
            gym_id=gym.id,
            target_user_id=resolved.user_id,
            actor_user_id=actor_user_id,
            scanner=scanner,
            method=method,
            source_type=source_type,
            request=request,
            qr_signature_valid=resolved.qr_signature_valid,
            qr_decoded=resolved.qr_decoded,
        )

    # 9-13. Member existence, tenant binding, and account status
    user = db.execute(select(User).where(User.id == resolved.user_id, User.role == "USER")).scalar_one_or_none()
    if not user:
        return _deny(
            db,
            "MEMBER_NOT_FOUND",
            "Member not found.",
            gym_id=gym.id,
            actor_user_id=actor_user_id,
            scanner=scanner,
            method=method,
            source_type=source_type,
            request=request,
            qr_signature_valid=resolved.qr_signature_valid,
            qr_decoded=resolved.qr_decoded,
        )
    if user.gym_id != gym.id:
        return _deny(
            db,
            "MEMBER_WRONG_GYM",
            "Member belongs to another gym.",
            gym_id=gym.id,
            target_user_id=user.id,
            actor_user_id=actor_user_id,
            scanner=scanner,
            method=method,
            source_type=source_type,
            request=request,
            qr_signature_valid=resolved.qr_signature_valid,
            qr_decoded=resolved.qr_decoded,
        )

    qr = get_persisted_member_qr(db, user.id)
    membership = db.execute(select(Membership).where(Membership.user_id == user.id)).scalar_one_or_none()
    if user.status == "ACTIVE" and membership is not None:
        ps = compute_membership_payment_summary(db, user_id=user.id, membership=membership, today=today)
        enforce_pending_payment_suspension(
            db, user=user, membership=membership, summary=ps, today=today, request=request
        )
    eff_status = compute_effective_membership_status(membership, today) if membership else "NONE"
    streak = compute_user_streak(db, user)
    safe_member = {
        "id": user.id,
        "full_name": user.full_name,
        "member_code": user.member_code or f"USR-{user.id}",
        "plan": membership.plan_name if membership else "None",
        "valid_until": membership.expires_at.isoformat() if membership else "",
        "days_left": (membership.expires_at - today).days if membership else 0,
        "account_status": user.status,
        "membership_status": eff_status,
    }

    if user.status == "SUSPENDED":
        return _deny(
            db,
            "ACCOUNT_SUSPENDED",
            "Member account is suspended.",
            gym_id=gym.id,
            target_user_id=user.id,
            actor_user_id=actor_user_id,
            scanner=scanner,
            method=method,
            source_type=source_type,
            request=request,
            member=safe_member,
            qr_payload=qr.qr_payload if qr else "",
            qr_version=qr.version if qr else 0,
            qr_signature_valid=resolved.qr_signature_valid,
            qr_decoded=resolved.qr_decoded,
            streak=streak,
        )
    if user.status == "DEACTIVATED":
        return _deny(
            db,
            "ACCOUNT_DEACTIVATED",
            "Member account is deactivated.",
            gym_id=gym.id,
            target_user_id=user.id,
            actor_user_id=actor_user_id,
            scanner=scanner,
            method=method,
            source_type=source_type,
            request=request,
            member=safe_member,
            qr_payload=qr.qr_payload if qr else "",
            qr_version=qr.version if qr else 0,
            qr_signature_valid=resolved.qr_signature_valid,
            qr_decoded=resolved.qr_decoded,
            streak=streak,
        )
    if user.status != "ACTIVE":
        return _deny(
            db,
            "ACCOUNT_INACTIVE",
            "Member account is not active.",
            gym_id=gym.id,
            target_user_id=user.id,
            actor_user_id=actor_user_id,
            scanner=scanner,
            method=method,
            source_type=source_type,
            request=request,
            member=safe_member,
            qr_payload=qr.qr_payload if qr else "",
            qr_version=qr.version if qr else 0,
            qr_signature_valid=resolved.qr_signature_valid,
            qr_decoded=resolved.qr_decoded,
            streak=streak,
        )

    # 14-19. Membership existence, start date, expiry, pause, payment status
    if not membership:
        return _deny(
            db,
            "MEMBERSHIP_NOT_FOUND",
            "No membership assigned to this member.",
            gym_id=gym.id,
            target_user_id=user.id,
            actor_user_id=actor_user_id,
            scanner=scanner,
            method=method,
            source_type=source_type,
            request=request,
            member=safe_member,
            qr_payload=qr.qr_payload if qr else "",
            qr_version=qr.version if qr else 0,
            qr_signature_valid=resolved.qr_signature_valid,
            qr_decoded=resolved.qr_decoded,
            streak=streak,
        )

    membership_map = {
        "PAUSED": ("MEMBERSHIP_PAUSED", "Membership is paused."),
        "NOT_STARTED": ("MEMBERSHIP_NOT_STARTED", f"Membership starts on {membership.start_date.isoformat()}."),
        "EXPIRED": ("MEMBERSHIP_EXPIRED", "Membership expired."),
        "OVERDUE": ("PAYMENT_RESTRICTED", "Membership payment is overdue."),
    }
    if eff_status != "ACTIVE":
        code, msg = membership_map.get(eff_status, ("MEMBERSHIP_EXPIRED", "Membership is not active."))
        return _deny(
            db,
            code,
            msg,
            gym_id=gym.id,
            target_user_id=user.id,
            actor_user_id=actor_user_id,
            scanner=scanner,
            method=method,
            source_type=source_type,
            request=request,
            member=safe_member,
            qr_payload=qr.qr_payload if qr else "",
            qr_version=qr.version if qr else 0,
            qr_signature_valid=resolved.qr_signature_valid,
            qr_decoded=resolved.qr_decoded,
            streak=streak,
        )

    # 26. Attendance duplicate rule + race-safe DB unique constraint (uq_visits_user_day)
    existing_visit = db.execute(
        select(Visit).where(Visit.user_id == user.id, Visit.visit_day == today)
    ).scalar_one_or_none()

    if not record_visit:
        return CheckInOutcome(
            granted=True,
            result_code="ACCESS_GRANTED",
            message="Active membership verified.",
            http_status=200,
            member=safe_member,
            checked_in_at=existing_visit.checked_at.isoformat() if existing_visit else "",
            qr_payload=qr.qr_payload if qr else "",
            qr_version=qr.version if qr else 0,
            qr_signature_valid=resolved.qr_signature_valid,
            qr_decoded=resolved.qr_decoded,
            streak=streak,
        )

    if existing_visit:
        return _deny(
            db,
            "ALREADY_CHECKED_IN",
            "Already checked in today.",
            gym_id=gym.id,
            target_user_id=user.id,
            actor_user_id=actor_user_id,
            scanner=scanner,
            method=method,
            source_type=source_type,
            request=request,
            member=safe_member,
            checked_in_at=existing_visit.checked_at.isoformat(),
            qr_payload=qr.qr_payload if qr else "",
            qr_version=qr.version if qr else 0,
            qr_signature_valid=resolved.qr_signature_valid,
            qr_decoded=resolved.qr_decoded,
            streak=streak,
        )

    visit = Visit(
        gym_id=gym.id,
        user_id=user.id,
        visit_day=today,
        checked_at=now,
        method=method[:24],
        source_type=source_type[:32],
        scanner_device_id=scanner.id if scanner else None,
    )
    try:
        with db.begin_nested():
            db.add(visit)
            db.flush()
    except IntegrityError:
        existing_visit = db.execute(
            select(Visit).where(Visit.user_id == user.id, Visit.visit_day == today)
        ).scalar_one_or_none()
        return _deny(
            db,
            "ALREADY_CHECKED_IN",
            "Already checked in today.",
            gym_id=gym.id,
            target_user_id=user.id,
            actor_user_id=actor_user_id,
            scanner=scanner,
            method=method,
            source_type=source_type,
            request=request,
            member=safe_member,
            checked_in_at=existing_visit.checked_at.isoformat() if existing_visit else "",
            qr_payload=qr.qr_payload if qr else "",
            qr_version=qr.version if qr else 0,
            qr_signature_valid=resolved.qr_signature_valid,
            qr_decoded=resolved.qr_decoded,
            streak=streak,
        )

    if scanner is not None:
        scanner.last_seen_at = now

    log_audit(
        db,
        "CHECK_IN_GRANTED",
        actor_user_id=actor_user_id,
        target_user_id=user.id,
        gym_id=gym.id,
        resource_type="visit",
        resource_id=visit.id,
        request=request,
        metadata={
            "method": method,
            "source_type": source_type,
            "scanner_device": scanner.device_identifier if scanner else None,
        },
    )
    streak = compute_user_streak(db, user)
    return CheckInOutcome(
        granted=True,
        result_code="ACCESS_GRANTED",
        message="Access granted.",
        http_status=200,
        member=safe_member,
        checked_in_at=visit.checked_at.isoformat(),
        qr_payload=qr.qr_payload if qr else "",
        qr_version=qr.version if qr else 0,
        qr_signature_valid=resolved.qr_signature_valid,
        qr_decoded=resolved.qr_decoded,
        streak=streak,
    )


def _next_scanner_identifier(db: Session, gym: Gym) -> str:
    prefix_chars = re.sub(r"[^A-Z0-9]", "", (gym.slug or "GYM").upper())
    tag = "TMF" if gym.slug == "team-muscle-fitness" else (prefix_chars[:4] or f"G{gym.id}")
    count = int(db.execute(select(func.count(ScannerDevice.id)).where(ScannerDevice.gym_id == gym.id)).scalar_one())
    seq = count + 1
    while True:
        candidate = f"SCN-{tag}-{seq:03d}"
        exists = db.execute(
            select(ScannerDevice.id).where(ScannerDevice.device_identifier == candidate)
        ).scalar_one_or_none()
        if not exists:
            return candidate
        seq += 1


def register_scanner_device(
    db: Session,
    *,
    gym: Gym,
    device_name: str,
    device_type: str,
    actor_user_id: int,
    request: Request | None = None,
    device_identifier: str = "",
) -> tuple[ScannerDevice, str, datetime]:
    clean_id = re.sub(r"[^A-Z0-9-]", "", device_identifier.strip().upper())[:40] if device_identifier else ""
    identifier = clean_id or _next_scanner_identifier(db, gym)
    raw_pairing = secrets.token_urlsafe(24)
    expires_at = utcnow() + timedelta(minutes=15)

    device = ScannerDevice(
        device_identifier=identifier,
        gym_id=gym.id,
        device_type=device_type,
        device_name=device_name.strip()[:120],
        credential_hash=None,
        pairing_token_hash=sha256_hex(raw_pairing),
        pairing_expires_at=expires_at,
        pairing_used_at=None,
        status="ACTIVE",
        created_by_user_id=actor_user_id,
    )
    db.add(device)
    db.flush()
    log_audit(
        db,
        "SCANNER_REGISTERED",
        actor_user_id=actor_user_id,
        gym_id=gym.id,
        resource_type="scanner_device",
        resource_id=device.device_identifier,
        request=request,
        metadata={"device_type": device_type, "device_name": device.device_name},
    )
    return device, raw_pairing, expires_at


def issue_scanner_pairing_token(
    db: Session,
    *,
    device: ScannerDevice,
    actor_user_id: int,
    request: Request | None = None,
) -> tuple[str, datetime]:
    raw_pairing = secrets.token_urlsafe(24)
    expires_at = utcnow() + timedelta(minutes=15)
    device.pairing_token_hash = sha256_hex(raw_pairing)
    device.pairing_expires_at = expires_at
    device.pairing_used_at = None
    if device.status == "REVOKED":
        device.status = "ACTIVE"
        device.revoked_at = None
        device.revoked_by_user_id = None
    db.flush()
    log_audit(
        db,
        "SCANNER_REPAIRED",
        actor_user_id=actor_user_id,
        gym_id=device.gym_id,
        resource_type="scanner_device",
        resource_id=device.device_identifier,
        request=request,
        metadata={"action": "pairing_token_issued"},
    )
    return raw_pairing, expires_at


def update_scanner_status(
    db: Session,
    *,
    device: ScannerDevice,
    status: str,
    actor_user_id: int,
    request: Request | None = None,
) -> None:
    now = utcnow()
    device.status = status
    if status == "REVOKED":
        device.revoked_at = now
        device.revoked_by_user_id = actor_user_id
        device.credential_hash = None
        device.pairing_token_hash = None
        action = "SCANNER_REVOKED"
    elif status == "SUSPENDED":
        action = "SCANNER_SUSPENDED"
    else:
        device.revoked_at = None
        device.revoked_by_user_id = None
        action = "SCANNER_ACTIVATED"

    db.flush()
    log_audit(
        db,
        action,
        actor_user_id=actor_user_id,
        gym_id=device.gym_id,
        resource_type="scanner_device",
        resource_id=device.device_identifier,
        request=request,
        metadata={"status": status},
    )


def serialize_scanner_device(d: ScannerDevice, gym_name: str = "") -> dict[str, Any]:
    return {
        "id": d.id,
        "device_identifier": d.device_identifier,
        "gym_id": d.gym_id,
        "gym_name": gym_name,
        "device_type": d.device_type,
        "device_name": d.device_name,
        "paired": bool(d.credential_hash),
        "status": d.status,
        "last_seen_at": d.last_seen_at.isoformat() if d.last_seen_at else "",
        "created_at": d.created_at.isoformat(),
        "revoked_at": d.revoked_at.isoformat() if d.revoked_at else "",
    }


def query_attendance_page(
    db: Session,
    *,
    gym_id: int | None = None,
    user_id: int | None = None,
    search: str = "",
    from_date: str = "",
    to_date: str = "",
    method: str = "",
    scanner_device_id: str = "",
    page: int = 1,
    page_size: int = 25,
) -> dict[str, Any]:
    from sqlalchemy import or_

    stmt = (
        select(Visit, User, Gym, ScannerDevice)
        .join(User, User.id == Visit.user_id)
        .join(Gym, Gym.id == Visit.gym_id)
        .outerjoin(ScannerDevice, ScannerDevice.id == Visit.scanner_device_id)
        .order_by(Visit.checked_at.desc())
    )
    if gym_id is not None:
        stmt = stmt.where(Visit.gym_id == gym_id)
    if user_id is not None:
        stmt = stmt.where(Visit.user_id == user_id)
    if method.strip():
        stmt = stmt.where(Visit.method == method.strip().upper())
    if scanner_device_id.strip():
        stmt = stmt.where(ScannerDevice.device_identifier == scanner_device_id.strip().upper())
    if from_date.strip():
        try:
            stmt = stmt.where(Visit.visit_day >= date.fromisoformat(from_date.strip()))
        except ValueError:
            pass
    if to_date.strip():
        try:
            stmt = stmt.where(Visit.visit_day <= date.fromisoformat(to_date.strip()))
        except ValueError:
            pass
    if search.strip():
        like = f"%{search.strip()}%"
        stmt = stmt.where(or_(User.full_name.ilike(like), User.member_code.ilike(like)))

    rows = db.execute(stmt).all()
    total = len(rows)
    start = (page - 1) * page_size
    items = [
        {
            "id": v.id,
            "gym_id": g.id,
            "gym_name": g.name,
            "user_id": u.id,
            "member_name": u.full_name,
            "member_code": u.member_code or f"USR-{u.id}",
            "visit_day": v.visit_day.isoformat(),
            "checked_in_at": v.checked_at.isoformat(),
            "time_label": format_gym_time(v.checked_at),
            "method": v.method,
            "source_type": v.source_type,
            "scanner_device": sd.device_identifier if sd else "ADMIN_PORTAL",
        }
        for v, u, g, sd in rows[start : start + page_size]
    ]
    return {"total": total, "page": page, "page_size": page_size, "items": items}
