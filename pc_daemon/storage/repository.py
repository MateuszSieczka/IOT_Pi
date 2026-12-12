from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from pc_daemon.models import (
    GLOBAL_APP_PROCESS,
    AppConfig,
    Automation,
    ConfigSnapshot,
    Mapping,
    MappingSlot,
    Profile,
    TriggerType,
)
from pc_daemon.steps import ActionStep, parse_action_step
from pc_daemon.storage.orm import (
    AppORM,
    AutomationORM,
    MappingORM,
    ProfileORM,
    SpotifyPlayHistoryORM,
)


@dataclass(frozen=True, slots=True)
class SpotifyPlayEvent:
    """Detached record of a playlist play captured with ambient sensor context."""

    id: int
    played_at: datetime
    profile_id: int | None
    playlist_uri: str
    playlist_name: str
    temperature_c: float | None = None
    pressure_hpa: float | None = None
    humidity_pct: float | None = None


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _to_spotify_play_event(row: SpotifyPlayHistoryORM) -> SpotifyPlayEvent:
    return SpotifyPlayEvent(
        id=row.id,
        played_at=_ensure_utc(row.played_at),
        profile_id=row.profile_id,
        playlist_uri=row.playlist_uri,
        playlist_name=row.playlist_name,
        temperature_c=row.temperature_c,
        pressure_hpa=row.pressure_hpa,
        humidity_pct=row.humidity_pct,
    )


def record_spotify_play(
    session: Session,
    *,
    playlist_uri: str,
    playlist_name: str,
    profile_id: int | None = None,
    temperature_c: float | None = None,
    pressure_hpa: float | None = None,
    humidity_pct: float | None = None,
    played_at: datetime | None = None,
) -> SpotifyPlayEvent:
    """Persist one Spotify playlist playback sample with current sensor readings."""
    timestamp = _ensure_utc(played_at) if played_at is not None else datetime.now(UTC)
    row = SpotifyPlayHistoryORM(
        played_at=timestamp,
        profile_id=profile_id,
        playlist_uri=playlist_uri,
        playlist_name=playlist_name,
        temperature_c=temperature_c,
        pressure_hpa=pressure_hpa,
        humidity_pct=humidity_pct,
    )
    session.add(row)
    session.commit()
    session.refresh(row)
    return _to_spotify_play_event(row)


def list_spotify_play_history(
    session: Session,
    *,
    profile_id: int | None = None,
    limit: int = 200,
) -> tuple[SpotifyPlayEvent, ...]:
    """Return recent Spotify playback history rows ordered newest-first."""
    stmt = select(SpotifyPlayHistoryORM).order_by(
        SpotifyPlayHistoryORM.played_at.desc(),
        SpotifyPlayHistoryORM.id.desc(),
    )
    if profile_id is not None:
        stmt = stmt.where(SpotifyPlayHistoryORM.profile_id == profile_id)
    rows = session.scalars(stmt.limit(limit)).all()
    return tuple(_to_spotify_play_event(row) for row in rows)


def _parse_steps(raw_steps: list[dict[str, Any]]) -> tuple[ActionStep, ...]:
    return tuple(parse_action_step(step) for step in raw_steps)


def load_snapshot(session: Session) -> ConfigSnapshot:
    """Read all ORM tables and return a detached, immutable ConfigSnapshot."""
    profile_rows = session.scalars(select(ProfileORM)).all()
    if not profile_rows:
        raise RuntimeError("Database contains no profiles")

    profiles_by_id: dict[int, Profile] = {}
    profiles_by_uid: dict[str, Profile] = {}
    default_profile: Profile | None = None

    for profile_row in profile_rows:
        profile = Profile(
            id=profile_row.id,
            name=profile_row.name,
            rfid_uid=profile_row.rfid_uid,
            is_default=profile_row.is_default,
        )
        profiles_by_id[profile.id] = profile
        if profile.rfid_uid:
            profiles_by_uid[profile.rfid_uid] = profile
        if profile.is_default:
            default_profile = profile

    if default_profile is None:
        default_profile = next(iter(profiles_by_id.values()))

    app_rows = session.scalars(select(AppORM)).all()
    apps_by_process = {
        app_row.process_name.lower(): AppConfig(
            id=app_row.id,
            process_name=app_row.process_name.lower(),
            display_name=app_row.display_name,
        )
        for app_row in app_rows
    }
    if GLOBAL_APP_PROCESS not in apps_by_process:
        raise RuntimeError("Database missing global '*' app entry")

    mapping_rows = session.scalars(select(MappingORM)).all()
    mappings: dict[tuple[int, int, MappingSlot], Mapping] = {}
    for mapping_row in mapping_rows:
        slot = MappingSlot(mapping_row.slot)
        mapping = Mapping(
            id=mapping_row.id,
            profile_id=mapping_row.profile_id,
            app_id=mapping_row.app_id,
            slot=slot,
            label=mapping_row.label,
            steps=_parse_steps(mapping_row.steps),
        )
        mappings[(mapping.profile_id, mapping.app_id, slot)] = mapping

    automation_rows = session.scalars(select(AutomationORM)).all()
    automations = tuple(
        Automation(
            id=auto_row.id,
            profile_id=auto_row.profile_id,
            trigger=TriggerType(auto_row.trigger),
            enabled=auto_row.enabled,
            steps=_parse_steps(auto_row.steps),
        )
        for auto_row in automation_rows
    )

    return ConfigSnapshot(
        profiles_by_id=profiles_by_id,
        profiles_by_uid=profiles_by_uid,
        default_profile=default_profile,
        apps_by_process=apps_by_process,
        mappings=mappings,
        automations=automations,
    )
