import math
from collections.abc import Sequence
from datetime import datetime
from typing import Final

from pi_device.climate import Climate
from pi_device.spotify.models import SpotifyPlaylist, SpotifyPlaylists
from pi_device.storage import SpotifyPlay
from pi_device.time_utils import ensure_utc, to_local_time
from shared.protocol import EnvironmentPayload

RECOMMENDED_COUNT: Final[int] = 6
# New playlists always have a place, also when a lot has been learned.
MIN_DISCOVERED_COUNT: Final[int] = 2

# Similarity kernel widths and recency decay for learned playlist ranking.
_SIGMA_TEMP_C: Final[float] = 3.5
_SIGMA_PRESSURE_HPA: Final[float] = 10.0
_SIGMA_HUMIDITY_PCT: Final[float] = 18.0
_SIGMA_HOUR: Final[float] = 3.5
_RECENCY_HALF_LIFE_DAYS: Final[float] = 45.0
_MIN_LEARNED_SIMILARITY: Final[float] = 0.35


def _gaussian(delta: float, sigma: float) -> float:
    return math.exp(-0.5 * (delta / sigma) ** 2)


def _circular_hour_diff(h1: float, h2: float) -> float:
    diff = abs(h1 - h2)
    return min(diff, 24.0 - diff)


def _local_hour(dt: datetime) -> float:
    local = to_local_time(dt)
    return local.hour + local.minute / 60.0


def _similarity(play: SpotifyPlay, environment: EnvironmentPayload, now_hour: float) -> float:
    then = play.environment
    temp_sim = _gaussian(then.temperature_c - environment.temperature_c, _SIGMA_TEMP_C)
    press_sim = _gaussian(then.pressure_hpa - environment.pressure_hpa, _SIGMA_PRESSURE_HPA)
    hum_sim = _gaussian(then.humidity_pct - environment.humidity_pct, _SIGMA_HUMIDITY_PCT)
    hour_sim = _gaussian(_circular_hour_diff(_local_hour(play.played_at), now_hour), _SIGMA_HOUR)
    return 0.40 * temp_sim + 0.25 * press_sim + 0.15 * hum_sim + 0.20 * hour_sim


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
        age_days = max(0.0, (ref_utc - play.played_at).total_seconds() / 86400.0)
        recency = 0.5 ** (age_days / _RECENCY_HALF_LIFE_DAYS)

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
