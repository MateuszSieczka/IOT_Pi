"""Queries about plays; the caller owns the session and its transaction."""

from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from pi_device.storage.orm import SpotifyPlayORM
from pi_device.time_utils import ensure_utc
from shared.protocol import EnvironmentPayload


@dataclass(frozen=True, slots=True)
class SpotifyPlay:
    """Playlist that was listened to, with the surroundings at that time."""

    played_at: datetime
    playlist_uri: str
    playlist_name: str
    environment: EnvironmentPayload


def record_spotify_play(
    session: Session,
    *,
    user_id: str,
    playlist_uri: str,
    playlist_name: str,
    environment: EnvironmentPayload,
    played_at: datetime | None = None,
) -> None:
    session.add(
        SpotifyPlayORM(
            played_at=ensure_utc(played_at) if played_at is not None else datetime.now(UTC),
            spotify_user_id=user_id,
            playlist_uri=playlist_uri,
            playlist_name=playlist_name,
            temperature_c=environment.temperature_c,
            pressure_hpa=environment.pressure_hpa,
            humidity_pct=environment.humidity_pct,
        )
    )


def list_spotify_plays(
    session: Session, *, user_id: str, limit: int = 200
) -> tuple[SpotifyPlay, ...]:
    """Return recent plays of one account, newest first."""
    query = (
        select(SpotifyPlayORM)
        .where(SpotifyPlayORM.spotify_user_id == user_id)
        .order_by(SpotifyPlayORM.played_at.desc(), SpotifyPlayORM.id.desc())
        .limit(limit)
    )
    return tuple(_to_play(row) for row in session.scalars(query))


def delete_spotify_plays(session: Session, *, user_id: str) -> int:
    """Delete all plays of one account and return their number."""
    owned = SpotifyPlayORM.spotify_user_id == user_id
    count = session.scalar(select(func.count()).select_from(SpotifyPlayORM).where(owned))
    session.execute(delete(SpotifyPlayORM).where(owned))
    return count or 0


def _to_play(row: SpotifyPlayORM) -> SpotifyPlay:
    return SpotifyPlay(
        played_at=ensure_utc(row.played_at),
        playlist_uri=row.playlist_uri,
        playlist_name=row.playlist_name,
        environment=EnvironmentPayload(
            temperature_c=row.temperature_c,
            pressure_hpa=row.pressure_hpa,
            humidity_pct=row.humidity_pct,
        ),
    )
