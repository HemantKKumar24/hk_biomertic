import json
from typing import Any

from fastapi import Request
from sqlalchemy.orm import Session

from models import AuditLog, SecurityEvent

SENSITIVE_KEYS = ("password", "token", "secret", "private_key", "api_key", "hash", "authorization", "cookie")


def _sanitize_dict(data: dict[str, Any] | None) -> str:
    if not data:
        return "{}"
    cleaned: dict[str, Any] = {}
    for k, v in data.items():
        lower_k = str(k).lower()
        if any(s in lower_k for s in SENSITIVE_KEYS):
            cleaned[k] = "[REDACTED]"
        else:
            cleaned[k] = v
    return json.dumps(cleaned, default=str, ensure_ascii=False)


def extract_client_meta(request: Request | None) -> tuple[str, str]:
    if request is None:
        return "", ""
    forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    ip = forwarded or (request.client.host if request.client else "")
    ua = request.headers.get("user-agent", "")[:290]
    return ip[:64], ua


def log_audit(
    db: Session,
    action: str,
    *,
    actor_user_id: int | None = None,
    target_user_id: int | None = None,
    gym_id: int | None = None,
    resource_type: str = "",
    resource_id: str | int = "",
    request: Request | None = None,
    metadata: dict[str, Any] | None = None,
) -> AuditLog:
    ip, ua = extract_client_meta(request)
    entry = AuditLog(
        actor_user_id=actor_user_id,
        target_user_id=target_user_id,
        gym_id=gym_id,
        action=action[:64],
        resource_type=resource_type[:64],
        resource_id=str(resource_id)[:64],
        ip_address=ip,
        user_agent=ua,
        metadata_json=_sanitize_dict(metadata),
    )
    db.add(entry)
    return entry


def log_security_event(
    db: Session,
    event_type: str,
    *,
    severity: str = "MEDIUM",
    user_id: int | None = None,
    gym_id: int | None = None,
    request: Request | None = None,
    details: dict[str, Any] | None = None,
) -> SecurityEvent:
    ip, ua = extract_client_meta(request)
    entry = SecurityEvent(
        user_id=user_id,
        gym_id=gym_id,
        event_type=event_type[:64],
        severity=severity[:16],
        ip_address=ip,
        user_agent=ua,
        details_json=_sanitize_dict(details),
    )
    db.add(entry)
    return entry
