from datetime import datetime
from typing import Any, Final

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from pc_daemon.models import MappingSlot

_VALID_MAPPING_SLOTS_SQL: Final[str] = ", ".join(f"'{slot.value}'" for slot in MappingSlot)


class Base(DeclarativeBase):
    pass


class ProfileORM(Base):
    __tablename__ = "profiles"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    rfid_uid: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class AppORM(Base):
    __tablename__ = "apps"

    id: Mapped[int] = mapped_column(primary_key=True)
    process_name: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    display_name: Mapped[str] = mapped_column(String(64), nullable=False)


class MappingORM(Base):
    __tablename__ = "mappings"
    __table_args__ = (
        UniqueConstraint("profile_id", "app_id", "slot", name="uq_mapping_slot"),
        CheckConstraint(f"slot IN ({_VALID_MAPPING_SLOTS_SQL})", name="ck_mapping_slot"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    profile_id: Mapped[int] = mapped_column(
        ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False
    )
    app_id: Mapped[int] = mapped_column(ForeignKey("apps.id", ondelete="CASCADE"), nullable=False)
    slot: Mapped[str] = mapped_column(String(32), nullable=False)
    label: Mapped[str] = mapped_column(String(32), default="", nullable=False)
    steps: Mapped[list[dict[str, Any]]] = mapped_column("steps_json", JSON, nullable=False)


class AutomationORM(Base):
    __tablename__ = "automations"

    id: Mapped[int] = mapped_column(primary_key=True)
    profile_id: Mapped[int | None] = mapped_column(
        ForeignKey("profiles.id", ondelete="CASCADE"), nullable=True
    )
    trigger: Mapped[str] = mapped_column(String(64), nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    steps: Mapped[list[dict[str, Any]]] = mapped_column("steps_json", JSON, nullable=False)


class SpotifyPlayHistoryORM(Base):
    __tablename__ = "spotify_play_history"

    id: Mapped[int] = mapped_column(primary_key=True)
    played_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    profile_id: Mapped[int | None] = mapped_column(
        ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True, index=True
    )
    spotify_user_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    playlist_uri: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    playlist_name: Mapped[str] = mapped_column(String(128), nullable=False)
    temperature_c: Mapped[float] = mapped_column(Float, nullable=False)
    pressure_hpa: Mapped[float] = mapped_column(Float, nullable=False)
    humidity_pct: Mapped[float] = mapped_column(Float, nullable=False)
