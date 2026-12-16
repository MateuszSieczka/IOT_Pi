"""Add spotify_user_id column to spotify_play_history for per-account learning isolation.

Revision ID: 0005_spotify_history_user_id
Revises: 0004_spotify_history_required_env
Create Date: 2026-12-16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005_spotify_history_user_id"
down_revision: str | None = "0004_spotify_history_required_env"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("spotify_play_history") as batch_op:
        batch_op.add_column(
            sa.Column(
                "spotify_user_id",
                sa.String(length=128),
                nullable=False,
                server_default="legacy",
            )
        )
    with op.batch_alter_table("spotify_play_history") as batch_op:
        batch_op.alter_column(
            "spotify_user_id",
            existing_type=sa.String(length=128),
            nullable=False,
            server_default=None,
        )
    op.create_index(
        "ix_spotify_play_history_spotify_user_id",
        "spotify_play_history",
        ["spotify_user_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_spotify_play_history_spotify_user_id", table_name="spotify_play_history")
    with op.batch_alter_table("spotify_play_history") as batch_op:
        batch_op.drop_column("spotify_user_id")
