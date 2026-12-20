import secrets
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from audit import extract_client_meta, log_audit, log_security_event
from checkin_service import IdentityInput, process_check_in
from config import get_settings
from database import get_db
from deps import SCANNER_COOKIE, require_scanner_device
from models import Gym, ScannerDevice
from security import CSRF_COOKIE, rate_limiter, sha256_hex, utcnow, verify_csrf

router = APIRouter(prefix="/api/entry", tags=["entry"])


class ScannerPairPayload(BaseModel):
    pairing_token: str


class EntryCheckInPayload(BaseModel):
    method: Literal["QR", "MEMBER_ID", "BIOMETRIC", "NFC"]
    credential: str
    scanner_device_id: str = ""


@router.post("/pair")
def pair_scanner_device(
    payload: ScannerPairPayload,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    settings = get_settings()
    ip, _ = extract_client_meta(request)
    if not rate_limiter.check(f"pair:ip:{ip}", 15, 600):
        log_security_event(db, "SCANNER_AUTH_FAILED", severity="HIGH", request=request, details={"reason": "pair_rate_limited"})
        db.commit()
        return JSONResponse(status_code=429, content={"result": "RATE_LIMITED", "message": "Too many pairing attempts. Try again later."})

    raw_token = payload.pairing_token.strip()
    if not raw_token:
        return JSONResponse(status_code=400, content={"result": "SCANNER_UNAUTHENTICATED", "message": "Pairing token is required."})

    now = utcnow()
    device = db.execute(
        select(ScannerDevice).where(ScannerDevice.pairing_token_hash == sha256_hex(raw_token))
    ).scalar_one_or_none()
    if not device or device.pairing_used_at is not None or not device.pairing_expires_at or device.pairing_expires_at <= now:
        log_security_event(
            db,
            "SCANNER_AUTH_FAILED",
            severity="MEDIUM",
            gym_id=device.gym_id if device else None,
            request=request,
            details={"reason": "invalid_or_expired_pairing_token"},
        )
        db.commit()
        return JSONResponse(
            status_code=401,
            content={"result": "SCANNER_UNAUTHENTICATED", "message": "Pairing token is invalid, already used, or expired."},
        )

    if device.revoked_at is not None or device.status == "REVOKED":
        return JSONResponse(status_code=403, content={"result": "SCANNER_REVOKED", "message": "Scanner device is revoked."})
    if device.status != "ACTIVE":
        return JSONResponse(status_code=403, content={"result": "SCANNER_INACTIVE", "message": "Scanner device is inactive."})

    gym = db.execute(select(Gym).where(Gym.id == device.gym_id)).scalar_one_or_none()
    if not gym or gym.status != "ACTIVE":
        return JSONResponse(status_code=403, content={"result": "GYM_INACTIVE", "message": "Gym workspace is not active."})

    # Invalidate single-use pairing token immediately and issue revocable device credential
    raw_secret = secrets.token_urlsafe(40)
    device.pairing_used_at = now
    device.pairing_token_hash = None
    device.credential_hash = sha256_hex(raw_secret)
    device.last_seen_at = now

    log_audit(
        db,
        "SCANNER_ACTIVATED",
        gym_id=gym.id,
        resource_type="scanner_device",
        resource_id=device.device_identifier,
        request=request,
        metadata={"device_type": device.device_type, "paired": True},
    )
    db.commit()

    device_credential = f"{device.device_identifier}.{raw_secret}"
    csrf_val = request.cookies.get(CSRF_COOKIE) or secrets.token_urlsafe(32)
    response.set_cookie(
        key=SCANNER_COOKIE,
        value=device_credential,
        max_age=30 * 86400,
        path="/",
        domain=settings.cookie_domain,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
    )
    response.set_cookie(
        key=CSRF_COOKIE,
        value=csrf_val,
        max_age=30 * 86400,
        path="/",
        domain=settings.cookie_domain,
        httponly=False,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
    )
    body: dict[str, object] = {
        "paired": True,
        "device_identifier": device.device_identifier,
        "device_name": device.device_name,
        "device_type": device.device_type,
        "gym_name": gym.name,
        "status": device.status,
        "csrf_token": csrf_val,
    }
    if device.device_type != "PHONE":
        body["device_token"] = device_credential
    return body


@router.get("/status")
def scanner_status(principal: tuple[ScannerDevice, Gym] = Depends(require_scanner_device)):
    device, gym = principal
    return {
        "paired": True,
        "device_identifier": device.device_identifier,
        "device_name": device.device_name,
        "device_type": device.device_type,
        "gym_name": gym.name,
        "status": device.status,
        "last_seen_at": device.last_seen_at.isoformat() if device.last_seen_at else "",
    }


@router.get("/health")
def scanner_health(principal: tuple[ScannerDevice, Gym] = Depends(require_scanner_device)):
    device, gym = principal
    return {
        "status": "ok",
        "device_identifier": device.device_identifier,
        "gym_slug": gym.slug,
    }


@router.post("/unpair")
def unpair_scanner(request: Request, response: Response):
    settings = get_settings()
    if request.cookies.get(SCANNER_COOKIE):
        verify_csrf(request)
    response.delete_cookie(
        key=SCANNER_COOKIE,
        path="/",
        domain=settings.cookie_domain,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
    )
    return {"paired": False}


@router.post("/check-in")
def entry_check_in(
    payload: EntryCheckInPayload,
    request: Request,
    principal: tuple[ScannerDevice, Gym] = Depends(require_scanner_device),
    db: Session = Depends(get_db),
):
    device, gym = principal

    # Per-device rate limit
    if not rate_limiter.check(f"checkin:dev:{device.device_identifier}", 120, 60):
        return JSONResponse(status_code=429, content={"result": "RATE_LIMITED", "message": "Scanner rate limit exceeded. Slow down."})

    outcome = process_check_in(
        db,
        IdentityInput(method=payload.method, credential=payload.credential),
        gym_id=gym.id,
        request=request,
        scanner=device,
        client_scanner_id=payload.scanner_device_id,
        source_type=device.device_type,
        record_visit=True,
    )
    db.commit()

    # Invalid QR flood protection per device
    if outcome.result_code in {"INVALID_QR", "QR_MALFORMED", "QR_REVOKED"}:
        if not rate_limiter.check(f"invalid_qr:dev:{device.device_identifier}", 20, 300):
            return JSONResponse(
                status_code=429,
                content={"result": "RATE_LIMITED", "message": "Too many invalid QR attempts on this scanner."},
            )

    if outcome.granted and outcome.member:
        return {
            "result": outcome.result_code,
            "message": outcome.message,
            "member": {
                "full_name": outcome.member["full_name"],
                "member_code": outcome.member["member_code"],
                "plan": outcome.member["plan"],
                "valid_until": outcome.member["valid_until"],
            },
            "checked_in_at": outcome.checked_in_at,
        }

    resp_body: dict[str, object] = {
        "result": outcome.result_code,
        "message": outcome.message,
    }
    if outcome.checked_in_at:
        resp_body["checked_in_at"] = outcome.checked_in_at
    if outcome.result_code == "ALREADY_CHECKED_IN" and outcome.member:
        resp_body["member"] = {
            "full_name": outcome.member["full_name"],
            "member_code": outcome.member["member_code"],
            "plan": outcome.member["plan"],
            "valid_until": outcome.member["valid_until"],
        }
    return JSONResponse(status_code=outcome.http_status, content=resp_body)
