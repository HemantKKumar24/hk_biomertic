from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database import Base

USER_ROLES = ("USER", "ADMIN", "SUPER_ADMIN")
ACCOUNT_STATUSES = ("PENDING", "ACTIVE", "SUSPENDED", "DEACTIVATED")
MEMBERSHIP_STATUSES = ("ACTIVE", "EXPIRED", "OVERDUE", "PAUSED")
PAYMENT_METHODS = ("UPI", "Cash", "Card", "Bank transfer")
PAYMENT_STATUSES = ("confirmed", "pending", "refunded")
PAYMENT_KINDS = ("membership", "renewal", "other")
BILLING_PERIODS = ("monthly", "quarterly", "yearly", "custom")
WORKOUT_FEELINGS = ("Strong", "Steady", "Tough", "PR Day")
REQUEST_TYPES = ("USER_SIGNUP", "DEMO_TRIAL", "ADMIN_GYM_REQUEST")
REQUEST_STATUSES = ("PENDING", "APPROVED", "REJECTED", "CONVERTED", "ARCHIVED")
TOKEN_PURPOSES = ("PASSWORD_SETUP", "PASSWORD_RESET", "EMAIL_VERIFY", "INVITATION")
SCANNER_DEVICE_TYPES = ("PHONE", "QR_HARDWARE", "BIOMETRIC_HARDWARE", "NFC_HARDWARE")
SCANNER_DEVICE_STATUSES = ("ACTIVE", "SUSPENDED", "REVOKED")
CHECKIN_METHODS = ("QR", "MEMBER_ID", "BIOMETRIC", "NFC", "ADMIN_MANUAL")
CHECKIN_SOURCE_TYPES = ("PHONE", "QR_HARDWARE", "BIOMETRIC_HARDWARE", "NFC_HARDWARE", "ADMIN_PORTAL")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Gym(Base):
    __tablename__ = "gyms"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    slug: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    city: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    address: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    phone: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    email: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    contact_email: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    website: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ACTIVE", index=True)
    settings_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    users: Mapped[list["User"]] = relationship(back_populates="gym")
    plans: Mapped[list["MembershipPlan"]] = relationship(back_populates="gym")

    __table_args__ = (
        CheckConstraint("status IN ('ACTIVE', 'SUSPENDED', 'DEACTIVATED')", name="ck_gyms_status"),
    )


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(160), unique=True, nullable=False, index=True)
    phone: Mapped[Optional[str]] = mapped_column(String(32), unique=True, nullable=True, index=True)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    member_code: Mapped[Optional[str]] = mapped_column(String(32), unique=True, nullable=True, index=True)
    role: Mapped[str] = mapped_column(String(20), nullable=False, default="USER", index=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="PENDING", index=True)
    gym_id: Mapped[Optional[int]] = mapped_column(ForeignKey("gyms.id", ondelete="RESTRICT"), nullable=True, index=True)
    password_hash: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    email_verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    mfa_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    mfa_secret_encrypted: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    login_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    fitness_goal: Mapped[str] = mapped_column(String(180), nullable=False, default="")
    weekly_target: Mapped[int] = mapped_column(Integer, nullable=False, default=4)
    training_focus: Mapped[str] = mapped_column(String(80), nullable=False, default="Strength & Conditioning")
    emergency_contact: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    gym: Mapped[Optional["Gym"]] = relationship(back_populates="users")
    memberships: Mapped[list["Membership"]] = relationship(back_populates="user")
    sessions: Mapped[list["UserSession"]] = relationship(back_populates="user")
    qr_pass: Mapped[Optional["MemberQrPass"]] = relationship(back_populates="user", uselist=False)

    __table_args__ = (
        CheckConstraint("role IN ('USER', 'ADMIN', 'SUPER_ADMIN')", name="ck_users_role"),
        CheckConstraint("status IN ('PENDING', 'ACTIVE', 'SUSPENDED', 'DEACTIVATED')", name="ck_users_status"),
        CheckConstraint("weekly_target BETWEEN 1 AND 7", name="ck_users_weekly_target"),
        CheckConstraint(
            "(role = 'SUPER_ADMIN' AND gym_id IS NULL) OR (role IN ('ADMIN', 'USER') AND gym_id IS NOT NULL)",
            name="ck_users_tenant_scope",
        ),
        Index("ix_users_gym_role_status", "gym_id", "role", "status"),
    )


class MembershipPlan(Base):
    __tablename__ = "membership_plans"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    gym_id: Mapped[int] = mapped_column(ForeignKey("gyms.id", ondelete="CASCADE"), nullable=False, index=True)
    slug: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    description: Mapped[str] = mapped_column(String(240), nullable=False, default="")
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    billing_period: Mapped[str] = mapped_column(String(24), nullable=False, default="monthly")
    duration_days: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    benefits_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    popular: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    available: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=10)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    gym: Mapped["Gym"] = relationship(back_populates="plans")

    __table_args__ = (
        UniqueConstraint("gym_id", "slug", name="uq_membership_plans_gym_slug"),
        CheckConstraint("price >= 0", name="ck_plans_price"),
        CheckConstraint("duration_days BETWEEN 1 AND 3650", name="ck_plans_duration"),
        CheckConstraint("billing_period IN ('monthly', 'quarterly', 'yearly', 'custom')", name="ck_plans_period"),
    )


class Membership(Base):
    __tablename__ = "memberships"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    gym_id: Mapped[int] = mapped_column(ForeignKey("gyms.id", ondelete="RESTRICT"), nullable=False, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True)
    plan_id: Mapped[Optional[int]] = mapped_column(ForeignKey("membership_plans.id", ondelete="SET NULL"), nullable=True)
    plan_name: Mapped[str] = mapped_column(String(80), nullable=False, default="General membership")
    purchased_price: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=0)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    expires_at: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    payment_due_at: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ACTIVE", index=True)
    paused: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    user: Mapped["User"] = relationship(back_populates="memberships")
    plan: Mapped[Optional["MembershipPlan"]] = relationship()

    __table_args__ = (
        UniqueConstraint("user_id", name="uq_memberships_user"),
        CheckConstraint("status IN ('ACTIVE', 'EXPIRED', 'OVERDUE', 'PAUSED')", name="ck_memberships_status"),
        Index("ix_memberships_gym_status_expires", "gym_id", "status", "expires_at"),
    )


class MemberQrPass(Base):
    __tablename__ = "member_qr_passes"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    gym_id: Mapped[int] = mapped_column(ForeignKey("gyms.id", ondelete="CASCADE"), nullable=False, index=True)
    qr_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    qr_payload: Mapped[str] = mapped_column(Text, nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    user: Mapped["User"] = relationship(back_populates="qr_pass")


class Payment(Base):
    __tablename__ = "payments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    gym_id: Mapped[int] = mapped_column(ForeignKey("gyms.id", ondelete="RESTRICT"), nullable=False, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True)
    membership_id: Mapped[Optional[int]] = mapped_column(ForeignKey("memberships.id", ondelete="SET NULL"), nullable=True)
    recorded_by_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    method: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="confirmed", index=True)
    reference: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    idempotency_key: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    kind: Mapped[str] = mapped_column(String(24), nullable=False, default="membership")
    plan_name: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    plan_price_snapshot: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=0)
    note: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    refunded_amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=0)
    refund_reason: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    refunded_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    refunded_by_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    paid_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, index=True)

    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_payments_amount"),
        CheckConstraint("refunded_amount >= 0 AND refunded_amount <= amount", name="ck_payments_refund_bounds"),
        CheckConstraint("status IN ('confirmed', 'pending', 'refunded')", name="ck_payments_status"),
        Index(
            "uq_payments_gym_reference",
            "gym_id",
            "reference",
            unique=True,
            postgresql_where=text("reference <> ''"),
        ),
        Index(
            "uq_payments_gym_idempotency",
            "gym_id",
            "idempotency_key",
            unique=True,
            postgresql_where=text("idempotency_key <> ''"),
        ),
    )


class Visit(Base):
    __tablename__ = "visits"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    gym_id: Mapped[int] = mapped_column(ForeignKey("gyms.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    visit_day: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    method: Mapped[str] = mapped_column(String(24), nullable=False, default="QR")
    source_type: Mapped[str] = mapped_column(String(32), nullable=False, default="ADMIN_PORTAL")
    scanner_device_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("scanner_devices.id", ondelete="SET NULL"), nullable=True, index=True
    )

    __table_args__ = (
        UniqueConstraint("user_id", "visit_day", name="uq_visits_user_day"),
        Index("ix_visits_gym_day", "gym_id", "visit_day"),
    )


class ScannerDevice(Base):
    __tablename__ = "scanner_devices"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    device_identifier: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    gym_id: Mapped[int] = mapped_column(ForeignKey("gyms.id", ondelete="RESTRICT"), nullable=False, index=True)
    device_type: Mapped[str] = mapped_column(String(32), nullable=False, default="PHONE")
    device_name: Mapped[str] = mapped_column(String(120), nullable=False)
    credential_hash: Mapped[Optional[str]] = mapped_column(String(128), nullable=True, index=True)
    pairing_token_hash: Mapped[Optional[str]] = mapped_column(String(128), unique=True, nullable=True)
    pairing_expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    pairing_used_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ACTIVE", index=True)
    last_seen_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, index=True)
    revoked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_by_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)

    __table_args__ = (
        CheckConstraint(
            "device_type IN ('PHONE', 'QR_HARDWARE', 'BIOMETRIC_HARDWARE', 'NFC_HARDWARE')",
            name="ck_scanner_devices_type",
        ),
        CheckConstraint("status IN ('ACTIVE', 'SUSPENDED', 'REVOKED')", name="ck_scanner_devices_status"),
        Index("ix_scanner_devices_gym_status", "gym_id", "status"),
    )


class WorkoutLog(Base):
    __tablename__ = "workout_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    gym_id: Mapped[int] = mapped_column(ForeignKey("gyms.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    day: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(80), nullable=False)
    exercises: Mapped[str] = mapped_column(String(400), nullable=False)
    duration_min: Mapped[int] = mapped_column(Integer, nullable=False, default=45)
    feeling: Mapped[str] = mapped_column(String(24), nullable=False, default="Strong")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    __table_args__ = (
        CheckConstraint("duration_min BETWEEN 5 AND 300", name="ck_workouts_duration"),
    )


class GymClass(Base):
    __tablename__ = "gym_classes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    gym_id: Mapped[int] = mapped_column(ForeignKey("gyms.id", ondelete="CASCADE"), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(80), nullable=False)
    coach: Mapped[str] = mapped_column(String(80), nullable=False)
    day_of_week: Mapped[str] = mapped_column(String(40), nullable=False)
    start_time: Mapped[str] = mapped_column(String(20), nullable=False)
    duration_min: Mapped[int] = mapped_column(Integer, nullable=False, default=60)
    capacity: Mapped[int] = mapped_column(Integer, nullable=False, default=15)
    level: Mapped[str] = mapped_column(String(40), nullable=False, default="All levels")
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class ClassBooking(Base):
    __tablename__ = "class_bookings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    gym_id: Mapped[int] = mapped_column(ForeignKey("gyms.id", ondelete="CASCADE"), nullable=False, index=True)
    class_id: Mapped[int] = mapped_column(ForeignKey("gym_classes.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    session_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    booked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    __table_args__ = (
        UniqueConstraint("class_id", "user_id", "session_date", name="uq_class_bookings_unique_slot"),
    )


class Announcement(Base):
    __tablename__ = "announcements"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    gym_id: Mapped[int] = mapped_column(ForeignKey("gyms.id", ondelete="CASCADE"), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    body: Mapped[str] = mapped_column(String(600), nullable=False)
    audience: Mapped[str] = mapped_column(String(20), nullable=False, default="all")
    created_by_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, index=True)


class MemberMessage(Base):
    __tablename__ = "member_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    gym_id: Mapped[int] = mapped_column(ForeignKey("gyms.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    kind: Mapped[str] = mapped_column(String(24), nullable=False, default="reminder")
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    body: Mapped[str] = mapped_column(String(600), nullable=False)
    channel: Mapped[str] = mapped_column(String(24), nullable=False, default="in_app")
    read_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, index=True)


class AccountRequest(Base):
    __tablename__ = "account_requests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    request_type: Mapped[str] = mapped_column(String(32), nullable=False, default="USER_SIGNUP", index=True)
    gym_id: Mapped[Optional[int]] = mapped_column(ForeignKey("gyms.id", ondelete="SET NULL"), nullable=True, index=True)
    requested_gym_name: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    phone: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    city: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    goal: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    requested_role: Mapped[str] = mapped_column(String(20), nullable=False, default="USER")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="PENDING", index=True)
    stage: Mapped[str] = mapped_column(String(24), nullable=False, default="new")
    trial_date: Mapped[str] = mapped_column(String(24), nullable=False, default="")
    notes: Mapped[str] = mapped_column(String(400), nullable=False, default="")
    reviewed_by_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, index=True)

    __table_args__ = (
        CheckConstraint("requested_role IN ('USER', 'ADMIN')", name="ck_account_requests_role"),
        CheckConstraint("status IN ('PENDING', 'APPROVED', 'REJECTED', 'CONVERTED', 'ARCHIVED')", name="ck_account_requests_status"),
    )


class UserSession(Base):
    __tablename__ = "sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    jti: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    token_family_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    refresh_token_hash: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)
    mfa_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    last_reauth_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    last_activity_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    revoked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    revoke_reason: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    ip_address: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    user_agent: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    device_name: Mapped[str] = mapped_column(String(120), nullable=False, default="")

    user: Mapped["User"] = relationship(back_populates="sessions")


class OneTimeToken(Base):
    __tablename__ = "one_time_tokens"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    purpose: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    token_hash: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    used_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    __table_args__ = (
        CheckConstraint(
            "purpose IN ('PASSWORD_SETUP', 'PASSWORD_RESET', 'EMAIL_VERIFY', 'INVITATION')",
            name="ck_one_time_tokens_purpose",
        ),
    )


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    actor_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    target_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    gym_id: Mapped[Optional[int]] = mapped_column(ForeignKey("gyms.id", ondelete="SET NULL"), nullable=True, index=True)
    action: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    resource_type: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    resource_id: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    ip_address: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    user_agent: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    metadata_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, index=True)


class SecurityEvent(Base):
    __tablename__ = "security_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    gym_id: Mapped[Optional[int]] = mapped_column(ForeignKey("gyms.id", ondelete="SET NULL"), nullable=True, index=True)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    severity: Mapped[str] = mapped_column(String(16), nullable=False, default="MEDIUM", index=True)
    ip_address: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    user_agent: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    details_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, index=True)


class PortalSetting(Base):
    __tablename__ = "portal_settings"

    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)
