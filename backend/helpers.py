import json
import re
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from models import Membership, MembershipPlan, User, Visit

EMAIL_PATTERN = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
CODE_PATTERN = re.compile(r"[A-Z0-9-]{2,20}")
SLUG_PATTERN = re.compile(r"[a-z0-9][a-z0-9-]{1,60}")


def normalize_phone(value: str) -> str:
    digits = re.sub(r"[ ()+-]", "", value or "")
    if re.fullmatch(r"[6-9][0-9]{9}", digits):
        return "+91" + digits
    if re.fullmatch(r"91[6-9][0-9]{9}", digits):
        return "+" + digits
    if re.fullmatch(r"[1-9][0-9]{7,14}", digits):
        return "+" + digits
    return ""


def compute_effective_membership_status(m: Membership, today: date | None = None) -> str:
    d = today or date.today()
    if m.paused or m.status == "PAUSED":
        return "PAUSED"
    if m.expires_at < d:
        return "EXPIRED"
    if m.payment_due_at < d:
        return "OVERDUE"
    return "ACTIVE"


def serialize_plan(plan: MembershipPlan) -> dict:
    try:
        benefits = json.loads(plan.benefits_json) if plan.benefits_json else []
    except json.JSONDecodeError:
        benefits = []
    return {
        "id": plan.id,
        "gym_id": plan.gym_id,
        "slug": plan.slug,
        "name": plan.name,
        "description": plan.description,
        "price": float(plan.price),
        "billing_period": plan.billing_period,
        "duration_days": plan.duration_days,
        "benefits": benefits if isinstance(benefits, list) else [],
        "popular": bool(plan.popular),
        "available": bool(plan.available),
        "sort_order": plan.sort_order,
        "updated_at": plan.updated_at.isoformat() if plan.updated_at else "",
    }


def attendance_series(db: Session, *, gym_id: int | None = None, user_id: int | None = None) -> list[dict]:
    today = date.today()
    days = [today - timedelta(days=offset) for offset in range(6, -1, -1)]
    stmt = select(Visit.visit_day, func.count(Visit.id)).where(Visit.visit_day.between(days[0], today))
    if gym_id is not None:
        stmt = stmt.where(Visit.gym_id == gym_id)
    if user_id is not None:
        stmt = stmt.where(Visit.user_id == user_id)
    rows = db.execute(stmt.group_by(Visit.visit_day)).all()
    counts = {d: int(c) for d, c in rows}
    return [
        {
            "day": day.isoformat(),
            "weekday": f"{day:%a}",
            "date_label": f"{day:%d %b}",
            "count": counts.get(day, 0),
        }
        for day in days
    ]


def peak_hours_series(db: Session, *, gym_id: int | None = None) -> list[dict]:
    stmt = select(Visit.checked_at)
    if gym_id is not None:
        stmt = stmt.where(Visit.gym_id == gym_id)
    rows = db.execute(stmt).scalars().all()
    counts: dict[str, int] = {}
    for dt in rows:
        hr = f"{dt.astimezone(timezone.utc):%H}" if dt.tzinfo else f"{dt:%H}"
        counts[hr] = counts.get(hr, 0) + 1
    buckets = [
        ("05-08", "5–8 AM", ("05", "06", "07", "08")),
        ("09-12", "9–12 PM", ("09", "10", "11", "12")),
        ("13-16", "1–4 PM", ("13", "14", "15", "16")),
        ("17-20", "5–8 PM", ("17", "18", "19", "20")),
        ("21-23", "9–11 PM", ("21", "22", "23")),
    ]
    return [{"slot": s, "label": lbl, "count": sum(counts.get(h, 0) for h in hrs)} for s, lbl, hrs in buckets]


def compute_user_streak(db: Session, user: User) -> dict:
    today = date.today()
    week_start = today - timedelta(days=today.weekday())
    month_start = today.replace(day=1)

    visits_week = int(
        db.execute(
            select(func.count(Visit.id)).where(Visit.user_id == user.id, Visit.visit_day >= week_start)
        ).scalar_one()
    )
    visits_month = int(
        db.execute(
            select(func.count(Visit.id)).where(Visit.user_id == user.id, Visit.visit_day >= month_start)
        ).scalar_one()
    )
    visit_days = db.execute(
        select(Visit.visit_day).where(Visit.user_id == user.id).order_by(Visit.visit_day.desc())
    ).scalars().all()

    week_counts: dict[date, int] = {}
    for d in visit_days:
        wk = d - timedelta(days=d.weekday())
        week_counts[wk] = week_counts.get(wk, 0) + 1

    week_streak = 0
    cursor = week_start
    if week_counts.get(cursor, 0) == 0:
        cursor = week_start - timedelta(days=7)
    while week_counts.get(cursor, 0) > 0:
        week_streak += 1
        cursor -= timedelta(days=7)

    return {
        "visits_this_week": visits_week,
        "visits_this_month": visits_month,
        "weekly_target": user.weekly_target,
        "focus": user.training_focus,
        "fitness_goal": user.fitness_goal,
        "emergency_contact": user.emergency_contact,
        "week_streak": week_streak,
    }


def record_member_checkin(db: Session, user: User, membership: Membership | None) -> tuple[int, str]:
    if not membership:
        return 409, "No membership assigned to this member."
    effective = compute_effective_membership_status(membership)
    if effective != "ACTIVE":
        reasons = {
            "PAUSED": "Membership is paused/deactivated. Contact the front desk.",
            "EXPIRED": "Membership has expired. Renew at the front desk.",
            "OVERDUE": "Membership payment is overdue.",
        }
        return 409, reasons.get(effective, "Membership is not active.")
    if user.status != "ACTIVE":
        return 409, f"Member account status is {user.status}."

    today = date.today()
    existing = db.execute(
        select(Visit).where(Visit.user_id == user.id, Visit.visit_day == today)
    ).scalar_one_or_none()
    if existing:
        return 409, f"{user.full_name} already checked in today."

    db.add(Visit(gym_id=user.gym_id or 0, user_id=user.id, visit_day=today, checked_at=datetime.now(timezone.utc)))
    db.flush()
    return 200, f"Checked in {user.full_name}."
