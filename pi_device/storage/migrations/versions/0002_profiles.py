"""Create profiles with the two that a new Gizmo starts with.

Revision ID: 0002_profiles
Revises: 0001_spotify_plays
Create Date: 2026-12-17
"""

from collections.abc import Sequence
from uuid import UUID

import sqlalchemy as sa
from alembic import op

revision: str = "0002_profiles"
down_revision: str | None = "0001_spotify_plays"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    profiles = op.create_table(
        "profiles",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("rfid_uid", sa.String(length=64), nullable=True, unique=True),
    )
    # The cards are those of the simulator.
    op.bulk_insert(
        profiles,
        [
            {
                "id": UUID("97794510-20a5-4d6d-af43-f883a6479073"),
                "name": "Default",
                "rfid_uid": "SIM-DEFAULT",
            },
            {
                "id": UUID("4410cee1-2b4a-4dab-bfee-75b0cd385af7"),
                "name": "Work",
                "rfid_uid": "SIM-WORK",
            },
        ],
    )


def downgrade() -> None:
    op.drop_table("profiles")
