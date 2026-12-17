from datetime import datetime

from sqlalchemy import DateTime, Float, String
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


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
