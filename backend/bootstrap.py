import json
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from config import ConfigurationError, get_settings
from models import Gym, GymClass, MembershipPlan, User
from security import hash_password

DEFAULT_PLANS = (
    (
        "basic",
        "Basic",
        "Entry gym floor membership for regular strength and cardio training.",
        Decimal("1999.00"),
        "monthly",
        30,
        [
            "Gym floor access during club hours",
            "Strength & cardio equipment usage",
            "Locker facility",
            "Monthly fitness check-in",
        ],
        False,
        True,
        1,
    ),
    (
        "silver",
        "Silver",
        "Balanced membership with coached check-ins and nutrition guidance.",
        Decimal("2999.00"),
        "monthly",
        30,
        [
            "Everything in Basic",
            "2 Personal trainer check-ins / month",
            "Nutrition guidance",
            "Progress tracking & body check-ins",
            "Priority group class booking",
        ],
        True,
        True,
        2,
    ),
    (
        "gold",
        "Gold",
        "High-touch coaching plan with custom meal plans and recovery support.",
        Decimal("4999.00"),
        "monthly",
        30,
        [
            "Everything in Silver",
            "Expanded personal training support",
            "Custom meal planning",
            "Recovery & mobility sessions",
        ],
        False,
        True,
        3,
    ),
    (
        "platinum",
        "Platinum",
        "Full-commitment transformation coaching with dedicated trainer oversight.",
        Decimal("7999.00"),
        "monthly",
        30,
        [
            "Everything in Gold",
            "Dedicated personal trainer",
            "Nutritionist consultations",
            "Physiotherapy & movement screening",
        ],
        False,
        True,
        4,
    ),
)

DEFAULT_CLASSES = (
    ("Morning Cardio", "Coach Rahemathkhan", "Mon – Sat", "06:00", 60, 30, "All levels"),
    ("Strength Training", "Coach Rahemathkhan", "Mon – Sat", "07:00", 60, 20, "Intermediate"),
    ("Yoga & Flexibility", "Coach Surendar", "Mon – Sat", "18:00", 60, 25, "All levels"),
    ("HIIT Training", "Coach Rahemathkhan", "Mon – Sat", "19:00", 60, 25, "High intensity"),
)


def seed_gym_defaults(db: Session, gym: Gym) -> None:
    existing_plans = db.execute(select(MembershipPlan).where(MembershipPlan.gym_id == gym.id)).scalars().all()
    if not existing_plans:
        for slug, name, desc, price, period, days, benefits, popular, available, order in DEFAULT_PLANS:
            db.add(
                MembershipPlan(
                    gym_id=gym.id,
                    slug=slug,
                    name=name,
                    description=desc,
                    price=price,
                    billing_period=period,
                    duration_days=days,
                    benefits_json=json.dumps(benefits),
                    popular=popular,
                    available=available,
                    sort_order=order,
                )
            )
    existing_classes = db.execute(select(GymClass).where(GymClass.gym_id == gym.id)).scalars().all()
    if not existing_classes:
        for title, coach, dow, stime, dur, cap, lvl in DEFAULT_CLASSES:
            db.add(
                GymClass(
                    gym_id=gym.id,
                    title=title,
                    coach=coach,
                    day_of_week=dow,
                    start_time=stime,
                    duration_min=dur,
                    capacity=cap,
                    level=lvl,
                    active=True,
                )
            )


def bootstrap_platform(db: Session, *, super_admin_password: str | None = None) -> dict:
    settings = get_settings()
    if not settings.initial_super_admin_email:
        raise ConfigurationError("INITIAL_SUPER_ADMIN_EMAIL must be configured in environment.")

    default_contact = (settings.email_reply_to or "").strip().lower()
    default_website = "https://www.teammusclefitness.com/"
    gym = db.execute(select(Gym).where(Gym.slug == "team-muscle-fitness")).scalar_one_or_none()
    if not gym:
        gym = Gym(
            slug="team-muscle-fitness",
            name="Team Muscle Fitness" if settings.gym_name.strip().upper() == "TEAM MUSCLE FITNESS" else settings.gym_name,
            city="Hyderabad",
            address="Bowenpally, Hyderabad, Telangana 500009",
            phone=settings.gym_whatsapp or "",
            email=default_contact,
            contact_email=default_contact,
            website=default_website,
            status="ACTIVE",
        )
        db.add(gym)
        db.flush()
    else:
        if not gym.contact_email and (gym.email or default_contact):
            gym.contact_email = gym.email or default_contact
        if not gym.email and gym.contact_email:
            gym.email = gym.contact_email
        if not gym.website:
            gym.website = default_website
    seed_gym_defaults(db, gym)

    super_admin = db.execute(
        select(User).where(User.email == settings.initial_super_admin_email)
    ).scalar_one_or_none()
    created_super_admin = False
    if not super_admin:
        super_admin = User(
            email=settings.initial_super_admin_email,
            full_name="Platform Super Admin",
            role="SUPER_ADMIN",
            status="ACTIVE",
            gym_id=None,
            password_hash=hash_password(super_admin_password) if super_admin_password else None,
            email_verified_at=datetime.now(timezone.utc),
        )
        db.add(super_admin)
        created_super_admin = True
    elif super_admin_password:
        super_admin.password_hash = hash_password(super_admin_password)
        super_admin.role = "SUPER_ADMIN"
        super_admin.status = "ACTIVE"
        super_admin.gym_id = None

    db.commit()
    return {
        "gym_id": gym.id,
        "gym_slug": gym.slug,
        "super_admin_email": super_admin.email,
        "super_admin_created": created_super_admin,
        "password_configured": bool(super_admin.password_hash),
    }
