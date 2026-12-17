"""Start the configuration afresh, because profiles have moved to Gizmo.

Macros refer to profiles by the ids given by Gizmo, which the old ones do not have.

Revision ID: 0003_profiles_on_gizmo
Revises: 0002_mapping_slot
Create Date: 2026-12-17
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003_profiles_on_gizmo"
down_revision: str | None = "0002_mapping_slot"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_VALID_SLOTS: tuple[str, ...] = (
    "green:short",
    "green:long",
    "green:double",
    "red:short",
    "red:long",
    "red:double",
    "encoder:rotate",
    "encoder:rotate_cw",
    "encoder:rotate_ccw",
)
_VALID_SLOTS_SQL = ", ".join(f"'{slot}'" for slot in _VALID_SLOTS)


def upgrade() -> None:
    for table in ("mappings", "automations", "apps", "profiles"):
        op.drop_table(table)

    op.create_table(
        "apps",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("process_name", sa.String(length=128), nullable=False, unique=True),
        sa.Column("display_name", sa.String(length=64), nullable=False),
    )
    op.create_table(
        "mappings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("profile_id", sa.Uuid(), nullable=False),
        sa.Column(
            "app_id", sa.Integer(), sa.ForeignKey("apps.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("slot", sa.String(length=32), nullable=False),
        sa.Column("label", sa.String(length=32), nullable=False),
        sa.Column("steps_json", sa.JSON(), nullable=False),
        sa.UniqueConstraint("profile_id", "app_id", "slot", name="uq_mapping_slot"),
        sa.CheckConstraint(f"slot IN ({_VALID_SLOTS_SQL})", name="ck_mapping_slot"),
    )
    op.create_table(
        "automations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("profile_id", sa.Uuid(), nullable=True),
        sa.Column("trigger", sa.String(length=64), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("steps_json", sa.JSON(), nullable=False),
    )


def downgrade() -> None:
    raise NotImplementedError("The profiles are no longer on this computer")
