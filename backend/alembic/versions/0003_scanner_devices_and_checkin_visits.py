"""Add scanner_devices table and check-in method/source/scanner metadata to visits

Revision ID: 0003_scanner_devices
Revises: 0002_gym_contact_email
Create Date: 2026-12-18 12:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0003_scanner_devices"
down_revision: Union[str, Sequence[str], None] = "0002_gym_contact_email"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "scanner_devices",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("device_identifier", sa.String(length=40), nullable=False),
        sa.Column("gym_id", sa.Integer(), sa.ForeignKey("gyms.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("device_type", sa.String(length=32), nullable=False, server_default="PHONE"),
        sa.Column("device_name", sa.String(length=120), nullable=False),
        sa.Column("credential_hash", sa.String(length=128), nullable=True),
        sa.Column("pairing_token_hash", sa.String(length=128), nullable=True),
        sa.Column("pairing_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("pairing_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="ACTIVE"),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_by_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.CheckConstraint(
            "device_type IN ('PHONE', 'QR_HARDWARE', 'BIOMETRIC_HARDWARE', 'NFC_HARDWARE')",
            name="ck_scanner_devices_type",
        ),
        sa.CheckConstraint("status IN ('ACTIVE', 'SUSPENDED', 'REVOKED')", name="ck_scanner_devices_status"),
        sa.UniqueConstraint("device_identifier", name="uq_scanner_devices_identifier"),
        sa.UniqueConstraint("pairing_token_hash", name="uq_scanner_devices_pairing_hash"),
    )
    op.create_index("ix_scanner_devices_identifier", "scanner_devices", ["device_identifier"])
    op.create_index("ix_scanner_devices_gym_id", "scanner_devices", ["gym_id"])
    op.create_index("ix_scanner_devices_credential_hash", "scanner_devices", ["credential_hash"])
    op.create_index("ix_scanner_devices_status", "scanner_devices", ["status"])
    op.create_index("ix_scanner_devices_created_at", "scanner_devices", ["created_at"])
    op.create_index("ix_scanner_devices_gym_status", "scanner_devices", ["gym_id", "status"])

    op.add_column("visits", sa.Column("method", sa.String(length=24), nullable=False, server_default="QR"))
    op.add_column("visits", sa.Column("source_type", sa.String(length=32), nullable=False, server_default="ADMIN_PORTAL"))
    op.add_column(
        "visits",
        sa.Column("scanner_device_id", sa.Integer(), sa.ForeignKey("scanner_devices.id", ondelete="SET NULL"), nullable=True),
    )
    op.create_index("ix_visits_scanner_device_id", "visits", ["scanner_device_id"])


def downgrade() -> None:
    op.drop_index("ix_visits_scanner_device_id", table_name="visits")
    op.drop_column("visits", "scanner_device_id")
    op.drop_column("visits", "source_type")
    op.drop_column("visits", "method")

    op.drop_index("ix_scanner_devices_gym_status", table_name="scanner_devices")
    op.drop_index("ix_scanner_devices_created_at", table_name="scanner_devices")
    op.drop_index("ix_scanner_devices_status", table_name="scanner_devices")
    op.drop_index("ix_scanner_devices_credential_hash", table_name="scanner_devices")
    op.drop_index("ix_scanner_devices_gym_id", table_name="scanner_devices")
    op.drop_index("ix_scanner_devices_identifier", table_name="scanner_devices")
    op.drop_table("scanner_devices")
