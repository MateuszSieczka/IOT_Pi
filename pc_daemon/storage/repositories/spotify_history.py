from datetime import UTC, datetime

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from pc_daemon.models import SpotifyPlayEvent
from pc_daemon.storage.orm import SpotifyPlayHistoryORM
from pc_daemon.time_utils import ensure_utc


def _to_spotify_play_event(row: SpotifyPlayHistoryORM) -> SpotifyPlayEvent:
    return SpotifyPlayEvent(
        id=row.id,
        played_at=ensure_utc(row.played_at),
        profile_id=row.profile_id,
        spotify_user_id=row.spotify_user_id,
        playlist_uri=row.playlist_uri,
        playlist_name=row.playlist_name,
        temperature_c=row.temperature_c,
        pressure_hpa=row.pressure_hpa,
        humidity_pct=row.humidity_pct,
    )


def record_spotify_play(
    session: Session,
    *,
    spotify_user_id: str,
    playlist_uri: str,
    playlist_name: str,
    temperature_c: float,
    pressure_hpa: float,
    humidity_pct: float,
    profile_id: int | None = None,
    played_at: datetime | None = None,
) -> SpotifyPlayEvent:
    """Add one Spotify playlist playback sample with current ambient sensor readings."""
    timestamp = ensure_utc(played_at) if played_at is not None else datetime.now(UTC)
    row = SpotifyPlayHistoryORM(
        played_at=timestamp,
        profile_id=profile_id,
        spotify_user_id=spotify_user_id,
        playlist_uri=playlist_uri,
        playlist_name=playlist_name,
        temperature_c=temperature_c,
        pressure_hpa=pressure_hpa,
        humidity_pct=humidity_pct,
    )
    session.add(row)
    session.flush()
    return _to_spotify_play_event(row)


def delete_spotify_play_history(session: Session, *, spotify_user_id: str) -> int:
    """Delete all plays of one account and return their number."""
    owned = SpotifyPlayHistoryORM.spotify_user_id == spotify_user_id
    count = session.scalar(select(func.count()).select_from(SpotifyPlayHistoryORM).where(owned))
    session.execute(delete(SpotifyPlayHistoryORM).where(owned))
    return count or 0


def list_spotify_play_history(
    session: Session,
    *,
    spotify_user_id: str | None = None,
    profile_id: int | None = None,
    limit: int = 200,
) -> tuple[SpotifyPlayEvent, ...]:
    """Return recent Spotify playback history rows ordered newest-first."""
    stmt = select(SpotifyPlayHistoryORM).order_by(
        SpotifyPlayHistoryORM.played_at.desc(),
        SpotifyPlayHistoryORM.id.desc(),
    )
    if spotify_user_id is not None:
        stmt = stmt.where(SpotifyPlayHistoryORM.spotify_user_id == spotify_user_id)
    if profile_id is not None:
        stmt = stmt.where(SpotifyPlayHistoryORM.profile_id == profile_id)
    rows = session.scalars(stmt.limit(limit)).all()
    return tuple(_to_spotify_play_event(row) for row in rows)
