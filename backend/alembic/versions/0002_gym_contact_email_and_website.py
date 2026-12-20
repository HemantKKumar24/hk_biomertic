"""Add contact_email and website columns to gyms table

Revision ID: 0002_gym_contact_email
Revises: 0001_initial
Create Date: 2026-12-13 21:35:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0002_gym_contact_email"
down_revision: Union[str, Sequence[str], None] = "0001_initial"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("gyms", sa.Column("contact_email", sa.String(length=160), nullable=False, server_default=""))
    op.add_column("gyms", sa.Column("website", sa.String(length=255), nullable=False, server_default=""))

    # Preserve existing non-empty legacy gym emails into contact_email
    op.execute(
        sa.text(
            "UPDATE gyms SET contact_email = email "
            "WHERE contact_email = '' AND email <> ''"
        )
    )
    # Seed initial Team Muscle Fitness tenant contact/website fields without creating duplicates
    op.execute(
        sa.text(
            "UPDATE gyms "
            "SET name = 'Team Muscle Fitness', "
            "    contact_email = 'interviewacc2400@gmail.com', "
            "    email = 'interviewacc2400@gmail.com', "
            "    website = 'https://www.teammusclefitness.com/' "
            "WHERE slug = 'team-muscle-fitness'"
        )
    )


def downgrade() -> None:
    op.drop_column("gyms", "website")
    op.drop_column("gyms", "contact_email")
