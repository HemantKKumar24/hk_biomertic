from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from audit import log_audit
from database import get_db
from deps import require_csrf, require_user
from helpers import (
    EMAIL_PATTERN,
    attendance_series,
    compute_effective_membership_status,
    compute_membership_payment_summary,
    compute_user_streak,
    enforce_pending_payment_suspension,
    format_gym_time,
    gym_today,
    normalize_phone,
)
from models import (
    Announcement,
    ClassBooking,
    Gym,
    GymClass,
    MemberMessage,
    Membership,
    Payment,
    User,
    UserSession,
    Visit,
    WORKOUT_FEELINGS,
    WorkoutLog,
)
from qr_service import get_persisted_member_qr, issue_member_qr_pass

router = APIRouter(prefix="/api/user", tags=["user"])


class UserProfileUpdatePayload(BaseModel):
    full_name: str
    phone: str = ""
    weekly_target: int = 4
    training_focus: str = "Strength & Conditioning"
    fitness_goal: str = ""
    emergency_contact: str = ""


class UserGoalPayload(BaseModel):
    weekly_target: int = 4
    training_focus: str = "Strength & Conditioning"


class WorkoutLogPayload(BaseModel):
    day: str = ""
    title: str
    exercises: str
    duration_min: int = 45
    feeling: str = "Strong"


class ClassBookingPayload(BaseModel):
    class_id: int
    session_date: str = ""


@router.get("/me")
def get_user_dashboard(
    principal: tuple[User, UserSession] = Depends(require_user),
    db: Session = Depends(get_db),
):
    user, _sess = principal
    today = gym_today()
    gym = db.execute(select(Gym).where(Gym.id == user.gym_id)).scalar_one_or_none()
    membership = db.execute(select(Membership).where(Membership.user_id == user.id)).scalar_one_or_none()

    payment_summary = compute_membership_payment_summary(db, user_id=user.id, membership=membership, today=today)
    if enforce_pending_payment_suspension(db, user=user, membership=membership, summary=payment_summary, today=today):
        raise HTTPException(
            status_code=403,
            detail=(
                "Your account has been suspended because your pending balance was not cleared "
                "within 7 days of the original payment. Please pay the full remaining balance so "
                "an administrator can restore your access."
            ),
        )

    qr_pass = get_persisted_member_qr(db, user.id)
    if not qr_pass:
        qr_pass = issue_member_qr_pass(db, user, membership, gym, force_new=False)
        db.commit()

    visits = (
        db.execute(
            select(Visit).where(Visit.user_id == user.id).order_by(Visit.visit_day.desc()).limit(100)
        )
        .scalars()
        .all()
    )
    total_visits = int(db.execute(select(func.count(Visit.id)).where(Visit.user_id == user.id)).scalar_one())
    workouts = (
        db.execute(
            select(WorkoutLog)
            .where(WorkoutLog.user_id == user.id)
            .order_by(WorkoutLog.day.desc(), WorkoutLog.id.desc())
            .limit(20)
        )
        .scalars()
        .all()
    )
    booking_rows = db.execute(
        select(ClassBooking, GymClass)
        .join(GymClass, GymClass.id == ClassBooking.class_id)
        .where(ClassBooking.user_id == user.id, ClassBooking.session_date >= today)
        .order_by(ClassBooking.session_date.asc(), GymClass.start_time.asc())
    ).all()
    payments = (
        db.execute(
            select(Payment).where(Payment.user_id == user.id).order_by(Payment.id.desc()).limit(25)
        )
        .scalars()
        .all()
    )

    days_left = (membership.expires_at - today).days if membership else 0
    eff_status = compute_effective_membership_status(membership, today) if membership else "PENDING"
    allowed_audiences = ("all", "active", "expiring") if days_left <= 7 else ("all", "active")
    announcements = (
        db.execute(
            select(Announcement)
            .where(
                Announcement.gym_id == user.gym_id,
                Announcement.active.is_(True),
                Announcement.audience.in_(allowed_audiences),
            )
            .order_by(Announcement.id.desc())
            .limit(10)
        )
        .scalars()
        .all()
    )
    messages = (
        db.execute(
            select(MemberMessage)
            .where(MemberMessage.user_id == user.id)
            .order_by(MemberMessage.id.desc())
            .limit(25)
        )
        .scalars()
        .all()
    )
    unread_count = sum(1 for m in messages if m.read_at is None)
    streak = compute_user_streak(db, user)

    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "phone": user.phone or "",
        "code": user.member_code or f"USR-{user.id}",
        "role": user.role,
        "account_status": user.status,
        "login_count": int(user.login_count or 0),
        "gym_id": user.gym_id,
        "gym_name": gym.name if gym else "",
        "profile_complete": bool(user.email and user.phone and user.fitness_goal),
        "qr_payload": qr_pass.qr_payload if qr_pass else "",
        "qr_id": qr_pass.qr_id if qr_pass else "",
        "qr_version": qr_pass.version if qr_pass else 0,
        "qr_created_at": qr_pass.created_at.isoformat() if qr_pass else "",
        "qr_updated_at": qr_pass.updated_at.isoformat() if qr_pass else "",
        "payment_summary": payment_summary,
        "membership": {
            "plan": membership.plan_name if membership else "No active plan",
            "purchased_price": float(membership.purchased_price) if membership else 0.0,
            "start_date": membership.start_date.isoformat() if membership else "",
            "expires": membership.expires_at.isoformat() if membership else "",
            "payment_due": membership.payment_due_at.isoformat() if membership else "",
            "days_until_expiry": days_left,
            "status": eff_status,
        },
        "total_visits": total_visits,
        "last_visit": visits[0].visit_day.isoformat() if visits else None,
        "chart": attendance_series(db, user_id=user.id),
        "streak": streak,
        "visits": [
            {
                "day": v.visit_day.isoformat(),
                "time": format_gym_time(v.checked_at),
                "gym_name": gym.name if gym else "",
                "method": v.method,
                "source_type": v.source_type,
            }
            for v in visits
        ],
        "workouts": [
            {
                "id": w.id,
                "day": w.day.isoformat(),
                "title": w.title,
                "exercises": w.exercises,
                "duration_min": w.duration_min,
                "feeling": w.feeling,
            }
            for w in workouts
        ],
        "bookings": [
            {
                "id": b.id,
                "class_id": b.class_id,
                "title": cls.title,
                "coach": cls.coach,
                "start_time": cls.start_time,
                "session_date": b.session_date.isoformat(),
            }
            for b, cls in booking_rows
        ],
        "payments": [
            {
                "id": p.id,
                "amount": float(p.amount),
                "method": p.method,
                "note": p.note,
                "paid_at": p.paid_at.date().isoformat(),
                "status": p.status,
                "reference": p.reference,
                "plan_name": p.plan_name,
                "refunded_amount": float(p.refunded_amount),
            }
            for p in payments
        ],
        "announcements": [
            {
                "id": a.id,
                "title": a.title,
                "body": a.body,
                "audience": a.audience,
                "created_at": a.created_at.date().isoformat(),
            }
            for a in announcements
        ],
        "messages": [
            {
                "id": m.id,
                "kind": m.kind,
                "title": m.title,
                "body": m.body,
                "channel": m.channel,
                "read": m.read_at is not None,
                "created_at": f"{m.created_at:%Y-%m-%d %H:%M}",
            }
            for m in messages
        ],
        "unread_messages_count": unread_count,
    }


@router.put("/profile", dependencies=[Depends(require_csrf)])
def update_user_profile(
    payload: UserProfileUpdatePayload,
    request: Request,
    principal: tuple[User, UserSession] = Depends(require_user),
    db: Session = Depends(get_db),
):
    user, _ = principal
    name = payload.full_name.strip()
    if not 1 <= len(name) <= 120:
        raise HTTPException(status_code=422, detail="Enter your full name.")
    phone = normalize_phone(payload.phone.strip()) if payload.phone.strip() else None
    if payload.phone.strip() and not phone:
        raise HTTPException(status_code=422, detail="Enter a valid mobile number.")
    if not 1 <= payload.weekly_target <= 7:
        raise HTTPException(status_code=422, detail="Weekly target must be between 1 and 7.")

    if phone:
        conflict = db.execute(select(User.id).where(User.phone == phone, User.id != user.id)).scalar_one_or_none()
        if conflict:
            raise HTTPException(status_code=409, detail="That phone number is already linked to another account.")

    user.full_name = name
    user.phone = phone
    user.weekly_target = payload.weekly_target
    user.training_focus = payload.training_focus.strip()[:80] or "Strength & Conditioning"
    user.fitness_goal = payload.fitness_goal.strip()[:180]
    user.emergency_contact = payload.emergency_contact.strip()[:120]
    log_audit(db, "PROFILE_UPDATED", actor_user_id=user.id, target_user_id=user.id, gym_id=user.gym_id, request=request)
    db.commit()
    return {"message": "Profile updated."}


@router.put("/goal", dependencies=[Depends(require_csrf)])
def update_user_goal(
    payload: UserGoalPayload,
    principal: tuple[User, UserSession] = Depends(require_user),
    db: Session = Depends(get_db),
):
    user, _ = principal
    if not 1 <= payload.weekly_target <= 7:
        raise HTTPException(status_code=422, detail="Weekly target must be between 1 and 7.")
    user.weekly_target = payload.weekly_target
    user.training_focus = payload.training_focus.strip()[:80] or "Strength & Conditioning"
    db.commit()
    return {"ok": True}


@router.post("/qr/regenerate", dependencies=[Depends(require_csrf)])
def regenerate_user_qr(
    request: Request,
    principal: tuple[User, UserSession] = Depends(require_user),
    db: Session = Depends(get_db),
):
    user, _ = principal
    membership = db.execute(select(Membership).where(Membership.user_id == user.id)).scalar_one_or_none()
    gym = db.execute(select(Gym).where(Gym.id == user.gym_id)).scalar_one_or_none()
    qr_pass = issue_member_qr_pass(db, user, membership, gym, force_new=True)
    log_audit(
        db,
        "QR_PASS_REGENERATED",
        actor_user_id=user.id,
        target_user_id=user.id,
        gym_id=user.gym_id,
        resource_type="member_qr_pass",
        resource_id=qr_pass.qr_id,
        request=request,
    )
    db.commit()
    return {
        "message": f"New QR pass (v{qr_pass.version}) generated. Previous pass revoked.",
        "qr_payload": qr_pass.qr_payload,
        "qr_id": qr_pass.qr_id,
        "qr_version": qr_pass.version,
        "qr_created_at": qr_pass.created_at.isoformat(),
        "qr_updated_at": qr_pass.updated_at.isoformat(),
    }


@router.post("/workouts", status_code=201, dependencies=[Depends(require_csrf)])
def add_workout(
    payload: WorkoutLogPayload,
    principal: tuple[User, UserSession] = Depends(require_user),
    db: Session = Depends(get_db),
):
    user, _ = principal
    title = payload.title.strip()[:80]
    exercises = payload.exercises.strip()[:400]
    if not title or not exercises:
        raise HTTPException(status_code=422, detail="Enter workout title and exercises.")
    if not 5 <= payload.duration_min <= 300:
        raise HTTPException(status_code=422, detail="Duration must be between 5 and 300 minutes.")
    try:
        wday = date.fromisoformat(payload.day.strip() or gym_today().isoformat())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Invalid workout date.") from exc

    feeling = payload.feeling.strip() if payload.feeling.strip() in WORKOUT_FEELINGS else "Strong"
    db.add(
        WorkoutLog(
            gym_id=user.gym_id or 0,
            user_id=user.id,
            day=wday,
            title=title,
            exercises=exercises,
            duration_min=payload.duration_min,
            feeling=feeling,
        )
    )
    db.commit()
    return {"ok": True}


@router.delete("/workouts/{workout_id}", dependencies=[Depends(require_csrf)])
def delete_workout(
    workout_id: int,
    principal: tuple[User, UserSession] = Depends(require_user),
    db: Session = Depends(get_db),
):
    user, _ = principal
    row = db.execute(
        select(WorkoutLog).where(WorkoutLog.id == workout_id, WorkoutLog.user_id == user.id)
    ).scalar_one_or_none()
    if not row:
        raise HTTPException(status_code=404, detail="Workout log not found.")
    db.delete(row)
    db.commit()
    return {"ok": True}


@router.get("/classes")
def list_user_classes(
    session_date: str = Query(default=""),
    principal: tuple[User, UserSession] = Depends(require_user),
    db: Session = Depends(get_db),
):
    user, _ = principal
    try:
        target_d = date.fromisoformat(session_date) if session_date else gym_today()
    except ValueError:
        target_d = gym_today()

    classes = (
        db.execute(
            select(GymClass)
            .where(GymClass.gym_id == user.gym_id, GymClass.active.is_(True))
            .order_by(GymClass.id.asc())
        )
        .scalars()
        .all()
    )
    booking_rows = db.execute(
        select(ClassBooking.class_id, func.count(ClassBooking.id))
        .where(ClassBooking.gym_id == user.gym_id, ClassBooking.session_date == target_d)
        .group_by(ClassBooking.class_id)
    ).all()
    counts = {cid: int(cnt) for cid, cnt in booking_rows}

    return {
        "session_date": target_d.isoformat(),
        "classes": [
            {
                "id": c.id,
                "title": c.title,
                "coach": c.coach,
                "day_of_week": c.day_of_week,
                "start_time": c.start_time,
                "duration_min": c.duration_min,
                "capacity": c.capacity,
                "level": c.level,
                "booked_count": counts.get(c.id, 0),
                "spots_left": max(0, c.capacity - counts.get(c.id, 0)),
            }
            for c in classes
        ],
    }


@router.post("/bookings", status_code=201, dependencies=[Depends(require_csrf)])
def book_class(
    payload: ClassBookingPayload,
    principal: tuple[User, UserSession] = Depends(require_user),
    db: Session = Depends(get_db),
):
    user, _ = principal
    try:
        sdate = date.fromisoformat(payload.session_date.strip() or gym_today().isoformat())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Invalid session date.") from exc
    if sdate < gym_today():
        raise HTTPException(status_code=422, detail="Choose today or a future date.")

    cls = db.execute(
        select(GymClass).where(
            GymClass.id == payload.class_id,
            GymClass.gym_id == user.gym_id,
            GymClass.active.is_(True),
        )
    ).scalar_one_or_none()
    if not cls:
        raise HTTPException(status_code=404, detail="Class not found in your gym.")

    dup = db.execute(
        select(ClassBooking.id).where(
            ClassBooking.class_id == cls.id,
            ClassBooking.user_id == user.id,
            ClassBooking.session_date == sdate,
        )
    ).scalar_one_or_none()
    if dup:
        raise HTTPException(status_code=409, detail="You have already booked this session.")

    booked = int(
        db.execute(
            select(func.count(ClassBooking.id)).where(
                ClassBooking.class_id == cls.id, ClassBooking.session_date == sdate
            )
        ).scalar_one()
    )
    if booked >= cls.capacity:
        raise HTTPException(status_code=409, detail="This session is full.")

    db.add(ClassBooking(gym_id=user.gym_id or 0, class_id=cls.id, user_id=user.id, session_date=sdate))
    db.commit()
    return {"message": f"Booked {cls.title} on {sdate.isoformat()}."}


@router.delete("/bookings/{booking_id}", dependencies=[Depends(require_csrf)])
def cancel_booking(
    booking_id: int,
    principal: tuple[User, UserSession] = Depends(require_user),
    db: Session = Depends(get_db),
):
    user, _ = principal
    row = db.execute(
        select(ClassBooking).where(ClassBooking.id == booking_id, ClassBooking.user_id == user.id)
    ).scalar_one_or_none()
    if not row:
        raise HTTPException(status_code=404, detail="Booking not found.")
    db.delete(row)
    db.commit()
    return {"ok": True}


@router.post("/messages/{msg_id}/read", dependencies=[Depends(require_csrf)])
def mark_message_read(
    msg_id: int,
    principal: tuple[User, UserSession] = Depends(require_user),
    db: Session = Depends(get_db),
):
    user, _ = principal
    row = db.execute(
        select(MemberMessage).where(MemberMessage.id == msg_id, MemberMessage.user_id == user.id)
    ).scalar_one_or_none()
    if not row:
        raise HTTPException(status_code=404, detail="Message not found.")
    if row.read_at is None:
        row.read_at = datetime.now(timezone.utc)
        db.commit()
    return {"ok": True}
