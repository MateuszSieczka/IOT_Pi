from typing import Any, Final
from uuid import UUID

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    ForeignKey,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from pc_daemon.models import (
    LABEL_MAX_LENGTH,
    NAME_MAX_LENGTH,
    PROCESS_NAME_MAX_LENGTH,
)
from shared.controls import MappingSlot

_VALID_MAPPING_SLOTS_SQL: Final[str] = ", ".join(f"'{slot.value}'" for slot in MappingSlot)


class Base(DeclarativeBase):
    pass


class AppORM(Base):
    __tablename__ = "apps"

    id: Mapped[int] = mapped_column(primary_key=True)
    process_name: Mapped[str] = mapped_column(
        String(PROCESS_NAME_MAX_LENGTH), unique=True, nullable=False
    )
    display_name: Mapped[str] = mapped_column(String(NAME_MAX_LENGTH), nullable=False)


class MappingORM(Base):
    __tablename__ = "mappings"
    __table_args__ = (
        UniqueConstraint("profile_id", "app_id", "slot", name="uq_mapping_slot"),
        CheckConstraint(f"slot IN ({_VALID_MAPPING_SLOTS_SQL})", name="ck_mapping_slot"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    profile_id: Mapped[UUID] = mapped_column(nullable=False)
    app_id: Mapped[int] = mapped_column(ForeignKey("apps.id", ondelete="CASCADE"), nullable=False)
    slot: Mapped[str] = mapped_column(String(32), nullable=False)
    label: Mapped[str] = mapped_column(String(LABEL_MAX_LENGTH), default="", nullable=False)
    steps: Mapped[list[dict[str, Any]]] = mapped_column("steps_json", JSON, nullable=False)


class AutomationORM(Base):
    __tablename__ = "automations"

    id: Mapped[int] = mapped_column(primary_key=True)
    profile_id: Mapped[UUID | None] = mapped_column(nullable=True)
    trigger: Mapped[str] = mapped_column(String(64), nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    steps: Mapped[list[dict[str, Any]]] = mapped_column("steps_json", JSON, nullable=False)
