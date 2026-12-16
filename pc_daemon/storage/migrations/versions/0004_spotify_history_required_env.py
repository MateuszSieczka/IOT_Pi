"""Make BME280 environment columns non-nullable in spotify_play_history.

Revision ID: 0004_spotify_history_required_env
Revises: 0003_spotify_play_history
Create Date: 2026-12-16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004_spotify_history_required_env"
down_revision: str | None = "0003_spotify_play_history"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        sa.text(
            "DELETE FROM spotify_play_history "
            "WHERE temperature_c IS NULL OR pressure_hpa IS NULL OR humidity_pct IS NULL"
        )
    )
    with op.batch_alter_table("spotify_play_history") as batch_op:
        batch_op.alter_column("temperature_c", existing_type=sa.Float(), nullable=False)
        batch_op.alter_column("pressure_hpa", existing_type=sa.Float(), nullable=False)
        batch_op.alter_column("humidity_pct", existing_type=sa.Float(), nullable=False)


def downgrade() -> None:
    with op.batch_alter_table("spotify_play_history") as batch_op:
        batch_op.alter_column("humidity_pct", existing_type=sa.Float(), nullable=True)
        batch_op.alter_column("pressure_hpa", existing_type=sa.Float(), nullable=True)
        batch_op.alter_column("temperature_c", existing_type=sa.Float(), nullable=True)
