"""Add spotify_play_history table for sensor-aware playlist learning.

Revision ID: 0003_spotify_play_history
Revises: 0002_mapping_slot
Create Date: 2026-12-12
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003_spotify_play_history"
down_revision: str | None = "0002_mapping_slot"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "spotify_play_history",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("played_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "profile_id",
            sa.Integer(),
            sa.ForeignKey("profiles.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("playlist_uri", sa.String(length=128), nullable=False),
        sa.Column("playlist_name", sa.String(length=128), nullable=False),
        sa.Column("temperature_c", sa.Float(), nullable=True),
        sa.Column("pressure_hpa", sa.Float(), nullable=True),
        sa.Column("humidity_pct", sa.Float(), nullable=True),
    )
    op.create_index("ix_spotify_play_history_played_at", "spotify_play_history", ["played_at"])
    op.create_index("ix_spotify_play_history_profile_id", "spotify_play_history", ["profile_id"])
    op.create_index(
        "ix_spotify_play_history_playlist_uri", "spotify_play_history", ["playlist_uri"]
    )


def downgrade() -> None:
    op.drop_index("ix_spotify_play_history_playlist_uri", table_name="spotify_play_history")
    op.drop_index("ix_spotify_play_history_profile_id", table_name="spotify_play_history")
    op.drop_index("ix_spotify_play_history_played_at", table_name="spotify_play_history")
    op.drop_table("spotify_play_history")
