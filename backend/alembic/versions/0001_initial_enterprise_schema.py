"""Initial enterprise PostgreSQL schema

Revision ID: 0001_initial
Revises: 
Create Date: 2026-12-12 21:20:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0001_initial"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "gyms",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("slug", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("city", sa.String(length=80), nullable=False, server_default=""),
        sa.Column("address", sa.String(length=300), nullable=False, server_default=""),
        sa.Column("phone", sa.String(length=32), nullable=False, server_default=""),
        sa.Column("email", sa.String(length=120), nullable=False, server_default=""),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="ACTIVE"),
        sa.Column("settings_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("status IN ('ACTIVE', 'SUSPENDED', 'DEACTIVATED')", name="ck_gyms_status"),
        sa.UniqueConstraint("slug", name="uq_gyms_slug"),
    )
    op.create_index("ix_gyms_slug", "gyms", ["slug"])
    op.create_index("ix_gyms_status", "gyms", ["status"])
    op.create_index("ix_gyms_created_at", "gyms", ["created_at"])

    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("email", sa.String(length=160), nullable=False),
        sa.Column("phone", sa.String(length=32), nullable=True),
        sa.Column("full_name", sa.String(length=120), nullable=False),
        sa.Column("member_code", sa.String(length=32), nullable=True),
        sa.Column("role", sa.String(length=20), nullable=False, server_default="USER"),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="PENDING"),
        sa.Column("gym_id", sa.Integer(), sa.ForeignKey("gyms.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("password_hash", sa.String(length=255), nullable=True),
        sa.Column("email_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("mfa_enabled", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("mfa_secret_encrypted", sa.Text(), nullable=True),
        sa.Column("fitness_goal", sa.String(length=180), nullable=False, server_default=""),
        sa.Column("weekly_target", sa.Integer(), nullable=False, server_default="4"),
        sa.Column("training_focus", sa.String(length=80), nullable=False, server_default="Strength & Conditioning"),
        sa.Column("emergency_contact", sa.String(length=120), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("role IN ('USER', 'ADMIN', 'SUPER_ADMIN')", name="ck_users_role"),
        sa.CheckConstraint("status IN ('PENDING', 'ACTIVE', 'SUSPENDED', 'DEACTIVATED')", name="ck_users_status"),
        sa.CheckConstraint("weekly_target BETWEEN 1 AND 7", name="ck_users_weekly_target"),
        sa.CheckConstraint(
            "(role = 'SUPER_ADMIN' AND gym_id IS NULL) OR (role IN ('ADMIN', 'USER') AND gym_id IS NOT NULL)",
            name="ck_users_tenant_scope",
        ),
        sa.UniqueConstraint("email", name="uq_users_email"),
        sa.UniqueConstraint("phone", name="uq_users_phone"),
        sa.UniqueConstraint("member_code", name="uq_users_member_code"),
    )
    op.create_index("ix_users_email", "users", ["email"])
    op.create_index("ix_users_phone", "users", ["phone"])
    op.create_index("ix_users_member_code", "users", ["member_code"])
    op.create_index("ix_users_role", "users", ["role"])
    op.create_index("ix_users_status", "users", ["status"])
    op.create_index("ix_users_gym_id", "users", ["gym_id"])
    op.create_index("ix_users_created_at", "users", ["created_at"])
    op.create_index("ix_users_gym_role_status", "users", ["gym_id", "role", "status"])

    op.create_table(
        "membership_plans",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("gym_id", sa.Integer(), sa.ForeignKey("gyms.id", ondelete="CASCADE"), nullable=False),
        sa.Column("slug", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("description", sa.String(length=240), nullable=False, server_default=""),
        sa.Column("price", sa.Numeric(10, 2), nullable=False),
        sa.Column("billing_period", sa.String(length=24), nullable=False, server_default="monthly"),
        sa.Column("duration_days", sa.Integer(), nullable=False, server_default="30"),
        sa.Column("benefits_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("popular", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("available", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="10"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("gym_id", "slug", name="uq_membership_plans_gym_slug"),
        sa.CheckConstraint("price >= 0", name="ck_plans_price"),
        sa.CheckConstraint("duration_days BETWEEN 1 AND 3650", name="ck_plans_duration"),
        sa.CheckConstraint("billing_period IN ('monthly', 'quarterly', 'yearly', 'custom')", name="ck_plans_period"),
    )
    op.create_index("ix_membership_plans_gym_id", "membership_plans", ["gym_id"])

    op.create_table(
        "memberships",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("gym_id", sa.Integer(), sa.ForeignKey("gyms.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("plan_id", sa.Integer(), sa.ForeignKey("membership_plans.id", ondelete="SET NULL"), nullable=True),
        sa.Column("plan_name", sa.String(length=80), nullable=False, server_default="General membership"),
        sa.Column("purchased_price", sa.Numeric(10, 2), nullable=False, server_default="0"),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("expires_at", sa.Date(), nullable=False),
        sa.Column("payment_due_at", sa.Date(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="ACTIVE"),
        sa.Column("paused", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", name="uq_memberships_user"),
        sa.CheckConstraint("status IN ('ACTIVE', 'EXPIRED', 'OVERDUE', 'PAUSED')", name="ck_memberships_status"),
    )
    op.create_index("ix_memberships_gym_id", "memberships", ["gym_id"])
    op.create_index("ix_memberships_user_id", "memberships", ["user_id"])
    op.create_index("ix_memberships_expires_at", "memberships", ["expires_at"])
    op.create_index("ix_memberships_status", "memberships", ["status"])
    op.create_index("ix_memberships_created_at", "memberships", ["created_at"])
    op.create_index("ix_memberships_gym_status_expires", "memberships", ["gym_id", "status", "expires_at"])

    op.create_table(
        "member_qr_passes",
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("gym_id", sa.Integer(), sa.ForeignKey("gyms.id", ondelete="CASCADE"), nullable=False),
        sa.Column("qr_id", sa.String(length=64), nullable=False, unique=True),
        sa.Column("qr_payload", sa.Text(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_member_qr_passes_gym_id", "member_qr_passes", ["gym_id"])

    op.create_table(
        "payments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("gym_id", sa.Integer(), sa.ForeignKey("gyms.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("membership_id", sa.Integer(), sa.ForeignKey("memberships.id", ondelete="SET NULL"), nullable=True),
        sa.Column("recorded_by_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("amount", sa.Numeric(10, 2), nullable=False),
        sa.Column("method", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="confirmed"),
        sa.Column("reference", sa.String(length=80), nullable=False, server_default=""),
        sa.Column("idempotency_key", sa.String(length=80), nullable=False, server_default=""),
        sa.Column("kind", sa.String(length=24), nullable=False, server_default="membership"),
        sa.Column("plan_name", sa.String(length=80), nullable=False, server_default=""),
        sa.Column("plan_price_snapshot", sa.Numeric(10, 2), nullable=False, server_default="0"),
        sa.Column("note", sa.String(length=200), nullable=False, server_default=""),
        sa.Column("refunded_amount", sa.Numeric(10, 2), nullable=False, server_default="0"),
        sa.Column("refund_reason", sa.String(length=200), nullable=False, server_default=""),
        sa.Column("refunded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("refunded_by_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("amount > 0", name="ck_payments_amount"),
        sa.CheckConstraint("refunded_amount >= 0 AND refunded_amount <= amount", name="ck_payments_refund_bounds"),
        sa.CheckConstraint("status IN ('confirmed', 'pending', 'refunded')", name="ck_payments_status"),
    )
    op.create_index("ix_payments_gym_id", "payments", ["gym_id"])
    op.create_index("ix_payments_user_id", "payments", ["user_id"])
    op.create_index("ix_payments_status", "payments", ["status"])
    op.create_index("ix_payments_paid_at", "payments", ["paid_at"])
    op.create_index(
        "uq_payments_gym_reference",
        "payments",
        ["gym_id", "reference"],
        unique=True,
        postgresql_where=sa.text("reference <> ''"),
    )
    op.create_index(
        "uq_payments_gym_idempotency",
        "payments",
        ["gym_id", "idempotency_key"],
        unique=True,
        postgresql_where=sa.text("idempotency_key <> ''"),
    )

    op.create_table(
        "visits",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("gym_id", sa.Integer(), sa.ForeignKey("gyms.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("visit_day", sa.Date(), nullable=False),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "visit_day", name="uq_visits_user_day"),
    )
    op.create_index("ix_visits_gym_id", "visits", ["gym_id"])
    op.create_index("ix_visits_user_id", "visits", ["user_id"])
    op.create_index("ix_visits_visit_day", "visits", ["visit_day"])
    op.create_index("ix_visits_gym_day", "visits", ["gym_id", "visit_day"])

    op.create_table(
        "workout_logs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("gym_id", sa.Integer(), sa.ForeignKey("gyms.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("title", sa.String(length=80), nullable=False),
        sa.Column("exercises", sa.String(length=400), nullable=False),
        sa.Column("duration_min", sa.Integer(), nullable=False, server_default="45"),
        sa.Column("feeling", sa.String(length=24), nullable=False, server_default="Strong"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("duration_min BETWEEN 5 AND 300", name="ck_workouts_duration"),
    )
    op.create_index("ix_workout_logs_gym_id", "workout_logs", ["gym_id"])
    op.create_index("ix_workout_logs_user_id", "workout_logs", ["user_id"])
    op.create_index("ix_workout_logs_day", "workout_logs", ["day"])

    op.create_table(
        "gym_classes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("gym_id", sa.Integer(), sa.ForeignKey("gyms.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(length=80), nullable=False),
        sa.Column("coach", sa.String(length=80), nullable=False),
        sa.Column("day_of_week", sa.String(length=40), nullable=False),
        sa.Column("start_time", sa.String(length=20), nullable=False),
        sa.Column("duration_min", sa.Integer(), nullable=False, server_default="60"),
        sa.Column("capacity", sa.Integer(), nullable=False, server_default="15"),
        sa.Column("level", sa.String(length=40), nullable=False, server_default="All levels"),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_gym_classes_gym_id", "gym_classes", ["gym_id"])

    op.create_table(
        "class_bookings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("gym_id", sa.Integer(), sa.ForeignKey("gyms.id", ondelete="CASCADE"), nullable=False),
        sa.Column("class_id", sa.Integer(), sa.ForeignKey("gym_classes.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("session_date", sa.Date(), nullable=False),
        sa.Column("booked_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("class_id", "user_id", "session_date", name="uq_class_bookings_unique_slot"),
    )
    op.create_index("ix_class_bookings_gym_id", "class_bookings", ["gym_id"])
    op.create_index("ix_class_bookings_class_id", "class_bookings", ["class_id"])
    op.create_index("ix_class_bookings_user_id", "class_bookings", ["user_id"])
    op.create_index("ix_class_bookings_session_date", "class_bookings", ["session_date"])

    op.create_table(
        "announcements",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("gym_id", sa.Integer(), sa.ForeignKey("gyms.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column("body", sa.String(length=600), nullable=False),
        sa.Column("audience", sa.String(length=20), nullable=False, server_default="all"),
        sa.Column("created_by_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_announcements_gym_id", "announcements", ["gym_id"])
    op.create_index("ix_announcements_created_at", "announcements", ["created_at"])

    op.create_table(
        "member_messages",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("gym_id", sa.Integer(), sa.ForeignKey("gyms.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(length=24), nullable=False, server_default="reminder"),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column("body", sa.String(length=600), nullable=False),
        sa.Column("channel", sa.String(length=24), nullable=False, server_default="in_app"),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_member_messages_gym_id", "member_messages", ["gym_id"])
    op.create_index("ix_member_messages_user_id", "member_messages", ["user_id"])
    op.create_index("ix_member_messages_created_at", "member_messages", ["created_at"])

    op.create_table(
        "account_requests",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("request_type", sa.String(length=32), nullable=False, server_default="USER_SIGNUP"),
        sa.Column("gym_id", sa.Integer(), sa.ForeignKey("gyms.id", ondelete="SET NULL"), nullable=True),
        sa.Column("requested_gym_name", sa.String(length=120), nullable=False, server_default=""),
        sa.Column("full_name", sa.String(length=120), nullable=False),
        sa.Column("email", sa.String(length=160), nullable=False),
        sa.Column("phone", sa.String(length=32), nullable=False, server_default=""),
        sa.Column("city", sa.String(length=80), nullable=False, server_default=""),
        sa.Column("goal", sa.String(length=200), nullable=False, server_default=""),
        sa.Column("requested_role", sa.String(length=20), nullable=False, server_default="USER"),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="PENDING"),
        sa.Column("stage", sa.String(length=24), nullable=False, server_default="new"),
        sa.Column("trial_date", sa.String(length=24), nullable=False, server_default=""),
        sa.Column("notes", sa.String(length=400), nullable=False, server_default=""),
        sa.Column("reviewed_by_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("requested_role IN ('USER', 'ADMIN')", name="ck_account_requests_role"),
        sa.CheckConstraint(
            "status IN ('PENDING', 'APPROVED', 'REJECTED', 'CONVERTED', 'ARCHIVED')",
            name="ck_account_requests_status",
        ),
    )
    op.create_index("ix_account_requests_request_type", "account_requests", ["request_type"])
    op.create_index("ix_account_requests_gym_id", "account_requests", ["gym_id"])
    op.create_index("ix_account_requests_email", "account_requests", ["email"])
    op.create_index("ix_account_requests_status", "account_requests", ["status"])
    op.create_index("ix_account_requests_created_at", "account_requests", ["created_at"])

    op.create_table(
        "sessions",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("jti", sa.String(length=64), nullable=False, unique=True),
        sa.Column("token_family_id", sa.String(length=64), nullable=False),
        sa.Column("refresh_token_hash", sa.String(length=128), nullable=False, unique=True),
        sa.Column("mfa_verified", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("last_reauth_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_activity_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoke_reason", sa.String(length=80), nullable=False, server_default=""),
        sa.Column("ip_address", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("user_agent", sa.String(length=300), nullable=False, server_default=""),
        sa.Column("device_name", sa.String(length=120), nullable=False, server_default=""),
    )
    op.create_index("ix_sessions_user_id", "sessions", ["user_id"])
    op.create_index("ix_sessions_jti", "sessions", ["jti"])
    op.create_index("ix_sessions_token_family_id", "sessions", ["token_family_id"])
    op.create_index("ix_sessions_refresh_token_hash", "sessions", ["refresh_token_hash"])
    op.create_index("ix_sessions_expires_at", "sessions", ["expires_at"])
    op.create_index("ix_sessions_revoked_at", "sessions", ["revoked_at"])

    op.create_table(
        "one_time_tokens",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("purpose", sa.String(length=32), nullable=False),
        sa.Column("token_hash", sa.String(length=128), nullable=False, unique=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "purpose IN ('PASSWORD_SETUP', 'PASSWORD_RESET', 'EMAIL_VERIFY', 'INVITATION')",
            name="ck_one_time_tokens_purpose",
        ),
    )
    op.create_index("ix_one_time_tokens_user_id", "one_time_tokens", ["user_id"])
    op.create_index("ix_one_time_tokens_purpose", "one_time_tokens", ["purpose"])
    op.create_index("ix_one_time_tokens_expires_at", "one_time_tokens", ["expires_at"])

    op.create_table(
        "audit_logs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("actor_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("target_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("gym_id", sa.Integer(), sa.ForeignKey("gyms.id", ondelete="SET NULL"), nullable=True),
        sa.Column("action", sa.String(length=64), nullable=False),
        sa.Column("resource_type", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("resource_id", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("ip_address", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("user_agent", sa.String(length=300), nullable=False, server_default=""),
        sa.Column("metadata_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_audit_logs_actor_user_id", "audit_logs", ["actor_user_id"])
    op.create_index("ix_audit_logs_target_user_id", "audit_logs", ["target_user_id"])
    op.create_index("ix_audit_logs_gym_id", "audit_logs", ["gym_id"])
    op.create_index("ix_audit_logs_action", "audit_logs", ["action"])
    op.create_index("ix_audit_logs_created_at", "audit_logs", ["created_at"])

    op.create_table(
        "security_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("gym_id", sa.Integer(), sa.ForeignKey("gyms.id", ondelete="SET NULL"), nullable=True),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("severity", sa.String(length=16), nullable=False, server_default="MEDIUM"),
        sa.Column("ip_address", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("user_agent", sa.String(length=300), nullable=False, server_default=""),
        sa.Column("details_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_security_events_user_id", "security_events", ["user_id"])
    op.create_index("ix_security_events_gym_id", "security_events", ["gym_id"])
    op.create_index("ix_security_events_event_type", "security_events", ["event_type"])
    op.create_index("ix_security_events_severity", "security_events", ["severity"])
    op.create_index("ix_security_events_created_at", "security_events", ["created_at"])

    op.create_table(
        "portal_settings",
        sa.Column("key", sa.String(length=80), primary_key=True),
        sa.Column("value_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("portal_settings")
    op.drop_table("security_events")
    op.drop_table("audit_logs")
    op.drop_table("one_time_tokens")
    op.drop_table("sessions")
    op.drop_table("account_requests")
    op.drop_table("member_messages")
    op.drop_table("announcements")
    op.drop_table("class_bookings")
    op.drop_table("gym_classes")
    op.drop_table("workout_logs")
    op.drop_table("visits")
    op.drop_table("payments")
    op.drop_table("member_qr_passes")
    op.drop_table("memberships")
    op.drop_table("membership_plans")
    op.drop_table("users")
    op.drop_table("gyms")
