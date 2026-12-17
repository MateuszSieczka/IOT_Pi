"""Create spotify_plays, from which Gizmo learns what suits the surroundings.

Revision ID: 0001_spotify_plays
Revises:
Create Date: 2026-12-17
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001_spotify_plays"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "spotify_plays",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("played_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("spotify_user_id", sa.String(length=128), nullable=False, index=True),
        sa.Column("playlist_uri", sa.String(length=128), nullable=False),
        sa.Column("playlist_name", sa.String(length=128), nullable=False),
        sa.Column("temperature_c", sa.Float(), nullable=False),
        sa.Column("pressure_hpa", sa.Float(), nullable=False),
        sa.Column("humidity_pct", sa.Float(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("spotify_plays")
