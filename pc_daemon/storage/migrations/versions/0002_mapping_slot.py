"""Replace mapping (control, gesture) pair with single validated slot column.

Revision ID: 0002_mapping_slot
Revises: 0001_initial
Create Date: 2026-12-11
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002_mapping_slot"
down_revision: str | None = "0001_initial"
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
    op.add_column("mappings", sa.Column("slot", sa.String(length=32), nullable=True))
    op.execute(sa.text("UPDATE mappings SET slot = control || ':' || gesture"))
    with op.batch_alter_table("mappings") as batch_op:
        batch_op.alter_column("slot", nullable=False)
        batch_op.drop_constraint("uq_mapping_slot", type_="unique")
        batch_op.drop_column("control")
        batch_op.drop_column("gesture")
        batch_op.create_unique_constraint("uq_mapping_slot", ["profile_id", "app_id", "slot"])
        batch_op.create_check_constraint("ck_mapping_slot", f"slot IN ({_VALID_SLOTS_SQL})")


def downgrade() -> None:
    op.add_column("mappings", sa.Column("control", sa.String(length=16), nullable=True))
    op.add_column("mappings", sa.Column("gesture", sa.String(length=16), nullable=True))
    op.execute(
        sa.text(
            "UPDATE mappings SET "
            "control = substr(slot, 1, instr(slot, ':') - 1), "
            "gesture = substr(slot, instr(slot, ':') + 1)"
        )
    )
    with op.batch_alter_table("mappings") as batch_op:
        batch_op.alter_column("control", nullable=False)
        batch_op.alter_column("gesture", nullable=False)
        batch_op.drop_constraint("ck_mapping_slot", type_="check")
        batch_op.drop_constraint("uq_mapping_slot", type_="unique")
        batch_op.drop_column("slot")
        batch_op.create_unique_constraint(
            "uq_mapping_slot", ["profile_id", "app_id", "control", "gesture"]
        )
