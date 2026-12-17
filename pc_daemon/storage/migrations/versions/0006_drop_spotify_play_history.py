"""Drop spotify_play_history: Gizmo now keeps what it learned in its own database.

Revision ID: 0006_drop_spotify_play_history
Revises: 0005_spotify_history_user_id
Create Date: 2026-12-17
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006_drop_spotify_play_history"
down_revision: str | None = "0005_spotify_history_user_id"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_table("spotify_play_history")


def downgrade() -> None:
    op.create_table(
        "spotify_play_history",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("played_at", sa.DateTime(timezone=True), nullable=False, index=True),
        sa.Column(
            "profile_id",
            sa.Integer(),
            sa.ForeignKey("profiles.id", ondelete="SET NULL"),
            nullable=True,
            index=True,
        ),
        sa.Column("spotify_user_id", sa.String(length=128), nullable=False, index=True),
        sa.Column("playlist_uri", sa.String(length=128), nullable=False, index=True),
        sa.Column("playlist_name", sa.String(length=128), nullable=False),
        sa.Column("temperature_c", sa.Float(), nullable=False),
        sa.Column("pressure_hpa", sa.Float(), nullable=False),
        sa.Column("humidity_pct", sa.Float(), nullable=False),
    )
