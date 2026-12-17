import math
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Final

from pi_device.climate import Climate
from pi_device.spotify.models import SpotifyPlaylist, SpotifyPlaylists
from pi_device.storage import SpotifyPlay
from pi_device.time_utils import ensure_utc, to_local_time
from shared.protocol import EnvironmentPayload

RECOMMENDED_COUNT: Final[int] = 6
# New playlists always have a place, also when a lot has been learned.
MIN_DISCOVERED_COUNT: Final[int] = 2

_RECENCY_HALF_LIFE: Final[timedelta] = timedelta(days=45)
_MIN_LEARNED_SIMILARITY: Final[float] = 0.35


@dataclass(frozen=True, slots=True)
class _Condition:
    """How much a condition matters and how big a difference already counts as a lot."""

    weight: float
    tolerance: float

    def similarity(self, difference: float) -> float:
        """Return the whole weight for no difference and ever less for a bigger one."""
        return self.weight * math.exp(-0.5 * (difference / self.tolerance) ** 2)


# The weights add up to 1, so identical conditions have a similarity of 1.
_TEMPERATURE_C: Final[_Condition] = _Condition(weight=0.40, tolerance=3.5)
_PRESSURE_HPA: Final[_Condition] = _Condition(weight=0.25, tolerance=10.0)
_HUMIDITY_PCT: Final[_Condition] = _Condition(weight=0.15, tolerance=18.0)
_HOUR: Final[_Condition] = _Condition(weight=0.20, tolerance=3.5)


def _circular_hour_diff(h1: float, h2: float) -> float:
    diff = abs(h1 - h2)
    return min(diff, 24.0 - diff)


def _local_hour(dt: datetime) -> float:
    local = to_local_time(dt)
    return local.hour + local.minute / 60.0


def _similarity(play: SpotifyPlay, environment: EnvironmentPayload, now_hour: float) -> float:
    then = play.environment
    return (
        _TEMPERATURE_C.similarity(then.temperature_c - environment.temperature_c)
        + _PRESSURE_HPA.similarity(then.pressure_hpa - environment.pressure_hpa)
        + _HUMIDITY_PCT.similarity(then.humidity_pct - environment.humidity_pct)
        + _HOUR.similarity(_circular_hour_diff(_local_hour(play.played_at), now_hour))
    )


def rank_learned_playlists(
    plays: Sequence[SpotifyPlay],
    environment: EnvironmentPayload,
    *,
    limit: int,
    now: datetime | None = None,
) -> tuple[SpotifyPlaylist, ...]:
    """Rank played playlists by similarity to the current (T, P, H, hour) and recency."""
    ref_time = now if now is not None else datetime.now().astimezone()
    ref_utc = ensure_utc(ref_time)
    ref_hour = _local_hour(ref_time)

    # Aggregate weighted score, best similarity, and latest name per playlist_uri.
    agg_score: dict[str, float] = {}
    best_sim: dict[str, float] = {}
    latest_meta: dict[str, tuple[datetime, str]] = {}

    for play in plays:
        sim = _similarity(play, environment, ref_hour)
        age = max(timedelta(0), ref_utc - play.played_at)
        recency = 0.5 ** (age / _RECENCY_HALF_LIFE)

        uri = play.playlist_uri
        agg_score[uri] = agg_score.get(uri, 0.0) + sim * recency
        if sim > best_sim.get(uri, 0.0):
            best_sim[uri] = sim
        prev = latest_meta.get(uri)
        if prev is None or play.played_at >= prev[0]:
            latest_meta[uri] = (play.played_at, play.playlist_name)

    eligible = [uri for uri, sim in best_sim.items() if sim >= _MIN_LEARNED_SIMILARITY]
    eligible.sort(key=lambda uri: (-agg_score[uri], -latest_meta[uri][0].timestamp(), uri))

    return tuple(SpotifyPlaylist(uri, latest_meta[uri][1]) for uri in eligible[:limit])


def recommend_playlists(
    climate: Climate,
    plays: Sequence[SpotifyPlay],
    found: Sequence[SpotifyPlaylist],
    *,
    now: datetime | None = None,
) -> SpotifyPlaylists:
    """Mix playlists that suited similar conditions with new ones found for the mood."""
    learned = rank_learned_playlists(
        plays, climate.environment, now=now, limit=RECOMMENDED_COUNT - MIN_DISCOVERED_COUNT
    )
    learned_uris = {playlist.uri for playlist in learned}
    discovered = [playlist for playlist in found if playlist.uri not in learned_uris]
    return SpotifyPlaylists(
        mood=climate.mood,
        learned=learned,
        discovered=tuple(discovered[: RECOMMENDED_COUNT - len(learned)]),
    )
