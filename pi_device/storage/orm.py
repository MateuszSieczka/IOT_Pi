from datetime import datetime
from uuid import UUID

from sqlalchemy import Boolean, DateTime, Float, Index, String, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from shared.profile_protocol import PROFILE_NAME_MAX_LENGTH, RFID_UID_MAX_LENGTH


class Base(DeclarativeBase):
    pass


class ProfileORM(Base):
    __tablename__ = "profiles"
    __table_args__ = (
        Index(
            "ix_profiles_single_default",
            "is_default",
            unique=True,
            sqlite_where=text("is_default = 1"),
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(PROFILE_NAME_MAX_LENGTH), nullable=False)
    rfid_uid: Mapped[str | None] = mapped_column(
        String(RFID_UID_MAX_LENGTH), unique=True, nullable=True
    )
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class SpotifyPlayORM(Base):
    __tablename__ = "spotify_plays"

    id: Mapped[int] = mapped_column(primary_key=True)
    played_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    spotify_user_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    playlist_uri: Mapped[str] = mapped_column(String(128), nullable=False)
    playlist_name: Mapped[str] = mapped_column(String(128), nullable=False)
    temperature_c: Mapped[float] = mapped_column(Float, nullable=False)
    pressure_hpa: Mapped[float] = mapped_column(Float, nullable=False)
    humidity_pct: Mapped[float] = mapped_column(Float, nullable=False)
