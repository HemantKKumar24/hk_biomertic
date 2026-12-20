"""Add persistent login_count column to users table

Revision ID: 0004_user_login_count
Revises: 0003_scanner_devices
Create Date: 2026-12-18 14:45:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0004_user_login_count"
down_revision: Union[str, Sequence[str], None] = "0003_scanner_devices"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("login_count", sa.Integer(), nullable=False, server_default="0"))


def downgrade() -> None:
    op.drop_column("users", "login_count")
