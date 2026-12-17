"""Create profiles with the two that a new Gizmo starts with.

Revision ID: 0002_profiles
Revises: 0001_spotify_plays
Create Date: 2026-12-17
"""

from collections.abc import Sequence
from uuid import NAMESPACE_URL, uuid5

import sqlalchemy as sa
from alembic import op

revision: str = "0002_profiles"
down_revision: str | None = "0001_spotify_plays"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_SEED_NAMESPACE = uuid5(NAMESPACE_URL, "https://gizmo.local/profiles")


def upgrade() -> None:
    profiles = op.create_table(
        "profiles",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("rfid_uid", sa.String(length=64), nullable=True, unique=True),
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_index(
        "ix_profiles_single_default",
        "profiles",
        ["is_default"],
        unique=True,
        sqlite_where=sa.text("is_default = 1"),
    )
    # The cards are those of the simulator.
    op.bulk_insert(
        profiles,
        [
            {
                "id": uuid5(_SEED_NAMESPACE, "default"),
                "name": "Default",
                "rfid_uid": "SIM-DEFAULT",
                "is_default": True,
            },
            {
                "id": uuid5(_SEED_NAMESPACE, "work"),
                "name": "Work",
                "rfid_uid": "SIM-WORK",
                "is_default": False,
            },
        ],
    )


def downgrade() -> None:
    op.drop_table("profiles")
