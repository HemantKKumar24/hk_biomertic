import hashlib
import hmac
import json
import re
import secrets
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from config import get_settings
from models import Gym, MemberQrPass, Membership, PortalSetting, User


def _get_qr_secret(db: Session) -> str:
    settings = get_settings()
    if settings.qr_signing_secret:
        return settings.qr_signing_secret
    row = db.execute(select(PortalSetting).where(PortalSetting.key == "qr_signing_secret")).scalar_one_or_none()
    if row and row.value_json:
        val = json.loads(row.value_json).get("secret", "")
        if val:
            return str(val)
    generated = secrets.token_urlsafe(32)
    db.add(PortalSetting(key="qr_signing_secret", value_json=json.dumps({"secret": generated})))
    db.flush()
    return generated


def _canonical_qr_message(data: dict) -> str:
    return "|".join(
        [
            str(data.get("v", 2)),
            str(data.get("ver", 1)),
            str(data.get("qid", "")),
            str(data.get("gid", "")),
            str(data.get("code", "")).upper(),
            str(data.get("name", "")),
            str(data.get("plan", "")),
            str(data.get("status", "")),
            str(data.get("start", "")),
            str(data.get("exp", "")),
            str(data.get("due", "")),
            f"{float(data.get('price', 0) or 0):.2f}",
            str(data.get("iat", "")),
        ]
    )


def get_persisted_member_qr(db: Session, user_id: int) -> MemberQrPass | None:
    return db.execute(select(MemberQrPass).where(MemberQrPass.user_id == user_id)).scalar_one_or_none()


def issue_member_qr_pass(
    db: Session,
    user: User,
    membership: Membership | None,
    gym: Gym | None,
    *,
    force_new: bool = False,
) -> MemberQrPass:
    existing = get_persisted_member_qr(db, user.id)
    if existing and not force_new:
        return existing

    settings = get_settings()
    now = datetime.now(timezone.utc)
    next_version = (existing.version + 1) if existing else 1
    next_qr_id = secrets.token_urlsafe(12)
    code = user.member_code or f"USR-{user.id}"
    payload = {
        "v": 2,
        "ver": next_version,
        "qid": next_qr_id,
        "gid": user.gym_id or 0,
        "club": gym.name if gym else settings.gym_name,
        "code": code,
        "name": user.full_name,
        "plan": membership.plan_name if membership else "General membership",
        "status": membership.status if membership else "PENDING",
        "start": membership.start_date.isoformat() if membership else "",
        "exp": membership.expires_at.isoformat() if membership else "",
        "due": membership.payment_due_at.isoformat() if membership else "",
        "price": round(float(membership.purchased_price), 2) if membership else 0.0,
        "url": f"{settings.app_base_url}/user?code={code}",
        "iat": now.isoformat(timespec="seconds"),
    }
    secret = _get_qr_secret(db)
    sig = hmac.new(
        secret.encode("utf-8"),
        _canonical_qr_message(payload).encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()[:24]
    payload["sig"] = sig
    payload_str = json.dumps(payload, separators=(",", ":"), ensure_ascii=False)

    if existing:
        existing.qr_id = next_qr_id
        existing.qr_payload = payload_str
        existing.version = next_version
        existing.updated_at = now
        db.flush()
        return existing

    qr_pass = MemberQrPass(
        user_id=user.id,
        gym_id=user.gym_id or 0,
        qr_id=next_qr_id,
        qr_payload=payload_str,
        version=next_version,
        created_at=now,
        updated_at=now,
    )
    db.add(qr_pass)
    db.flush()
    return qr_pass


def sync_persisted_member_qr(db: Session, user_id: int) -> MemberQrPass | None:
    existing = get_persisted_member_qr(db, user_id)
    if not existing:
        return None
    user = db.execute(select(User).where(User.id == user_id)).scalar_one_or_none()
    if not user or user.gym_id is None:
        return None
    membership = db.execute(select(Membership).where(Membership.user_id == user_id)).scalar_one_or_none()
    gym = db.execute(select(Gym).where(Gym.id == user.gym_id)).scalar_one_or_none()
    return issue_member_qr_pass(db, user, membership, gym, force_new=True)


def verify_qr_credential(
    db: Session,
    raw_input: str,
    *,
    expected_gym_id: int | None = None,
) -> tuple[str, bool | None, dict | None, str, str]:
    """
    Validate QR cryptographic integrity, gym binding, and active pass currency.
    Returns (member_code, signature_valid, decoded_payload, result_code, reason).
    Does NOT evaluate membership entitlement (handled by centralized checkin_service).
    """
    text = (raw_input or "").strip()
    if not text:
        return "", None, None, "QR_MALFORMED", "Empty QR credential."

    if text.startswith("{"):
        try:
            decoded = json.loads(text)
        except json.JSONDecodeError:
            return "", False, None, "QR_MALFORMED", "Malformed QR payload JSON."
        if not isinstance(decoded, dict):
            return "", False, None, "QR_MALFORMED", "Malformed QR payload structure."

        code = str(decoded.get("code", "")).strip().upper()
        sig = str(decoded.get("sig", "")).strip()
        if not code or not sig:
            return code, False, decoded, "QR_MALFORMED", "QR payload is missing member code or signature."

        secret = _get_qr_secret(db)
        expected = hmac.new(
            secret.encode("utf-8"),
            _canonical_qr_message(decoded).encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()[:24]
        if not hmac.compare_digest(sig, expected):
            return code, False, decoded, "INVALID_QR", "Invalid HMAC signature in scanned QR payload."

        try:
            payload_gym_id = int(decoded.get("gid", 0) or 0)
        except (TypeError, ValueError):
            payload_gym_id = 0
        if expected_gym_id is not None and payload_gym_id and payload_gym_id != expected_gym_id:
            return code, False, decoded, "QR_WRONG_GYM", "Cross-tenant access denied: QR belongs to another gym."

        user = db.execute(select(User).where(User.member_code == code)).scalar_one_or_none()
        if not user:
            return code, False, decoded, "MEMBER_NOT_FOUND", "Member not found for scanned QR pass."
        if expected_gym_id is not None and user.gym_id != expected_gym_id:
            return code, False, decoded, "QR_WRONG_GYM", "Cross-tenant access denied: member belongs to another gym."

        stored = get_persisted_member_qr(db, user.id)
        if stored:
            scanned_qid = str(decoded.get("qid", "")).strip()
            if not scanned_qid:
                return code, False, decoded, "QR_MALFORMED", "QR pass ID is missing."
            if not hmac.compare_digest(scanned_qid, stored.qr_id):
                return (
                    code,
                    False,
                    decoded,
                    "QR_REVOKED",
                    "This QR pass was revoked or superseded by a newer pass. Use the latest pass from the User Portal.",
                )
        else:
            return code, False, decoded, "QR_REVOKED", "No active QR pass issued for this member."

        if stored.user_id != user.id:
            return code, False, decoded, "QR_WRONG_MEMBER", "QR credential does not match member record."

        return code, True, decoded, "OK", ""

    if "code=" in text.lower():
        match = re.search(r"[?&]code=([A-Za-z0-9-]{2,32})", text, flags=re.IGNORECASE)
        if match:
            return match.group(1).upper(), None, None, "MEMBER_CODE", ""

    return text.upper(), None, None, "MEMBER_CODE", ""


def verify_scanned_qr_input(
    db: Session,
    raw_input: str,
    *,
    expected_gym_id: int | None = None,
) -> tuple[str, bool | None, dict | None, str]:
    code, sig_valid, decoded, _result_code, reason = verify_qr_credential(
        db, raw_input, expected_gym_id=expected_gym_id
    )
    return code, sig_valid, decoded, reason
