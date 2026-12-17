import math
import time
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Final, TypeAlias

from pc_daemon.models import SpotifyPlayEvent
from pc_daemon.time_utils import ensure_utc, to_local_time
from shared.protocol import (
    EnvironmentPayload,
    SpotifyMood,
    SpotifyPlaylistItem,
    SpotifyPlaylistSource,
    SpotifyPlaylistsPayload,
)

DEFAULT_MIN_PLAY_DURATION_S: Final[float] = 30.0
DEFAULT_DISCOVERY_TTL_S: Final[float] = 2700.0  # 45 min cache per mood
DEFAULT_SEARCH_LIMIT: Final[int] = 10
DEFAULT_RECOMMENDED_LIMIT: Final[int] = 6
DEFAULT_MIN_DISCOVERED_MIX: Final[int] = 2
DEFAULT_MAX_USER_PLAYLISTS: Final[int] = 20

# Similarity kernel widths and recency decay for learned playlist ranking.
_SIGMA_TEMP_C: Final[float] = 3.5
_SIGMA_PRESSURE_HPA: Final[float] = 10.0
_SIGMA_HUMIDITY_PCT: Final[float] = 18.0
_SIGMA_HOUR: Final[float] = 3.5
_RECENCY_HALF_LIFE_DAYS: Final[float] = 45.0
_PROFILE_MATCH_BOOST: Final[float] = 1.25
_MIN_LEARNED_SIMILARITY: Final[float] = 0.35

PlaylistSearchFn: TypeAlias = Callable[[str, int], Sequence[SpotifyPlaylistItem]]
QueryResolver: TypeAlias = Callable[[SpotifyMood], tuple[str, ...]]


class MoodQueryRegistry:
    """Registry mapping each SpotifyMood to its cold-start discovery search queries."""

    def __init__(self) -> None:
        self._queries: dict[SpotifyMood, tuple[str, ...]] = {}

    def register(self, mood: SpotifyMood, queries: Sequence[str]) -> None:
        cleaned = tuple(q.strip() for q in queries if q.strip())
        if not cleaned:
            raise ValueError(f"Discovery queries for mood '{mood.value}' cannot be empty")
        self._queries[mood] = cleaned

    def get(self, mood: SpotifyMood) -> tuple[str, ...]:
        return self._queries[mood]

    def require_all(self, moods: Iterable[SpotifyMood]) -> None:
        missing = [mood.value for mood in moods if mood not in self._queries]
        if missing:
            raise ValueError(f"Missing discovery queries for moods: {', '.join(missing)}")

    def __call__(self, mood: SpotifyMood) -> tuple[str, ...]:
        return self.get(mood)


def create_default_query_registry() -> MoodQueryRegistry:
    registry = MoodQueryRegistry()
    registry.register(
        SpotifyMood.COZY,
        ("cozy acoustic indie", "rainy day jazz lofi", "warm autumn folk"),
    )
    registry.register(
        SpotifyMood.FOCUS,
        ("deep focus instrumental", "coding lofi beats", "ambient concentration"),
    )
    registry.register(
        SpotifyMood.CHILL,
        ("chill downtempo electronic", "mellow indie soul", "afternoon chillhop"),
    )
    registry.register(
        SpotifyMood.UPBEAT,
        ("upbeat indie feel good", "sunny groove funk house", "morning energy boost"),
    )
    registry.register(
        SpotifyMood.NIGHT,
        ("late night ambient electronic", "midnight lofi chill", "night drive synthwave"),
    )
    registry.require_all(SpotifyMood)
    return registry


@dataclass(frozen=True, slots=True)
class CompletedPlaySession:
    """Playlist playback session that crossed the minimum listening duration threshold."""

    playlist_uri: str
    playlist_name: str


class PlaybackHistoryTracker:
    """Tracks continuous/paused playlist playback and emits once active play reaches 30 s."""

    def __init__(
        self,
        *,
        min_duration_s: float = DEFAULT_MIN_PLAY_DURATION_S,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._min_duration_s = max(0.0, min_duration_s)
        self._clock = clock
        self._active_uri: str | None = None
        self._active_name: str = ""
        self._accumulated_s: float = 0.0
        self._resumed_at: float | None = None
        self._recorded: bool = False

    def reset(self) -> None:
        self._active_uri = None
        self._active_name = ""
        self._accumulated_s = 0.0
        self._resumed_at = None
        self._recorded = False

    def rearm(self) -> None:
        """Emit the completed session again on the next observation (it could not be stored)."""
        self._recorded = False

    def observe(
        self,
        playlist_uri: str | None,
        playlist_name: str = "",
        *,
        is_playing: bool,
        now: float | None = None,
    ) -> CompletedPlaySession | None:
        """Observe one polled playback snapshot; return a session once when threshold is met."""
        ts = self._clock() if now is None else now
        if not playlist_uri:
            self.reset()
            return None

        if playlist_uri != self._active_uri:
            self._active_uri = playlist_uri
            self._active_name = playlist_name
            self._accumulated_s = 0.0
            self._resumed_at = ts if is_playing else None
            self._recorded = False
            if is_playing and self._min_duration_s == 0.0:
                self._recorded = True
                return CompletedPlaySession(playlist_uri=playlist_uri, playlist_name=playlist_name)
            return None

        if playlist_name:
            self._active_name = playlist_name

        if self._recorded:
            return None

        if is_playing:
            if self._resumed_at is None:
                self._resumed_at = ts
            elapsed = self._accumulated_s + max(0.0, ts - self._resumed_at)
            if elapsed >= self._min_duration_s:
                self._accumulated_s = elapsed
                self._recorded = True
                return CompletedPlaySession(
                    playlist_uri=playlist_uri,
                    playlist_name=self._active_name or playlist_uri,
                )
        elif self._resumed_at is not None:
            self._accumulated_s += max(0.0, ts - self._resumed_at)
            self._resumed_at = None

        return None


def _gaussian(delta: float, sigma: float) -> float:
    return math.exp(-0.5 * (delta / sigma) ** 2)


def _circular_hour_diff(h1: float, h2: float) -> float:
    diff = abs(h1 - h2)
    return min(diff, 24.0 - diff)


def _local_hour(dt: datetime) -> float:
    local = to_local_time(dt)
    return local.hour + local.minute / 60.0


def _event_similarity(
    event: SpotifyPlayEvent,
    environment: EnvironmentPayload,
    now_hour: float,
) -> float:
    temp_sim = _gaussian(event.temperature_c - environment.temperature_c, _SIGMA_TEMP_C)
    press_sim = _gaussian(event.pressure_hpa - environment.pressure_hpa, _SIGMA_PRESSURE_HPA)
    hum_sim = _gaussian(event.humidity_pct - environment.humidity_pct, _SIGMA_HUMIDITY_PCT)
    hour_sim = _gaussian(_circular_hour_diff(_local_hour(event.played_at), now_hour), _SIGMA_HOUR)
    return 0.40 * temp_sim + 0.25 * press_sim + 0.15 * hum_sim + 0.20 * hour_sim


def rank_learned_playlists(
    history: Sequence[SpotifyPlayEvent],
    environment: EnvironmentPayload,
    *,
    now: datetime | None = None,
    profile_id: int | None = None,
    limit: int = 4,
    min_similarity: float = _MIN_LEARNED_SIMILARITY,
) -> tuple[SpotifyPlaylistItem, ...]:
    """Rank playlists from playback history by similarity to current (T, P, H, hour) and recency."""
    if not history or limit <= 0:
        return ()

    ref_time = now if now is not None else datetime.now().astimezone()
    ref_utc = ensure_utc(ref_time)
    ref_hour = _local_hour(ref_time)

    # Aggregate weighted score, best similarity, and latest name per playlist_uri.
    agg_score: dict[str, float] = {}
    best_sim: dict[str, float] = {}
    latest_meta: dict[str, tuple[datetime, str]] = {}

    for event in history:
        sim = _event_similarity(event, environment, ref_hour)
        event_utc = ensure_utc(event.played_at)
        age_days = max(0.0, (ref_utc - event_utc).total_seconds() / 86400.0)
        recency = 0.5 ** (age_days / _RECENCY_HALF_LIFE_DAYS)
        boost = _PROFILE_MATCH_BOOST if (profile_id is not None and event.profile_id == profile_id) else 1.0

        uri = event.playlist_uri
        agg_score[uri] = agg_score.get(uri, 0.0) + sim * recency * boost
        if sim > best_sim.get(uri, 0.0):
            best_sim[uri] = sim
        prev = latest_meta.get(uri)
        if prev is None or event_utc >= prev[0]:
            latest_meta[uri] = (event_utc, event.playlist_name)

    eligible = [uri for uri, sim in best_sim.items() if sim >= min_similarity]
    eligible.sort(key=lambda uri: (-agg_score[uri], -latest_meta[uri][0].timestamp(), uri))

    return tuple(
        SpotifyPlaylistItem(
            uri=uri,
            name=latest_meta[uri][1],
            source=SpotifyPlaylistSource.LEARNED,
        )
        for uri in eligible[:limit]
    )


@dataclass(frozen=True, slots=True)
class _CacheEntry:
    items: tuple[SpotifyPlaylistItem, ...]
    expires_at: float


class DiscoveryCache:
    """Per-mood TTL cache for public playlist discovery with rotating search queries."""

    def __init__(
        self,
        *,
        query_resolver: QueryResolver | None = None,
        ttl_s: float = DEFAULT_DISCOVERY_TTL_S,
        search_limit: int = DEFAULT_SEARCH_LIMIT,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._resolve_queries: QueryResolver = query_resolver or create_default_query_registry()
        self._ttl_s = max(1.0, ttl_s)
        self._search_limit = max(1, search_limit)
        self._clock = clock
        self._entries: dict[SpotifyMood, _CacheEntry] = {}
        self._rotations: dict[SpotifyMood, int] = {}

    def get_or_fetch(
        self,
        mood: SpotifyMood,
        fetcher: PlaylistSearchFn,
    ) -> tuple[SpotifyPlaylistItem, ...]:
        now = self._clock()
        entry = self._entries.get(mood)
        if entry is not None and now < entry.expires_at:
            return entry.items

        mood_queries = self._resolve_queries(mood)
        if not mood_queries:
            raise ValueError(f"QueryResolver returned no queries for mood '{mood.value}'")
        idx = self._rotations.get(mood, 0)
        query = mood_queries[idx % len(mood_queries)]
        self._rotations[mood] = idx + 1

        raw_items = fetcher(query, self._search_limit)
        seen: set[str] = set()
        normalized: list[SpotifyPlaylistItem] = []
        for item in raw_items:
            if item.uri in seen:
                continue
            seen.add(item.uri)
            normalized.append(
                SpotifyPlaylistItem(
                    uri=item.uri,
                    name=item.name,
                    source=SpotifyPlaylistSource.DISCOVERED,
                )
            )

        items = tuple(normalized)
        self._entries[mood] = _CacheEntry(items=items, expires_at=now + self._ttl_s)
        return items

    def invalidate(self, mood: SpotifyMood | None = None) -> None:
        if mood is None:
            self._entries.clear()
        else:
            self._entries.pop(mood, None)


def _rotate_items(
    items: Sequence[SpotifyPlaylistItem], step: int
) -> tuple[SpotifyPlaylistItem, ...]:
    if not items:
        return ()
    offset = step % len(items)
    if offset == 0:
        return tuple(items)
    return (*items[offset:], *items[:offset])


class PlaylistRecommender:
    """Combines learned history, rotated mood discovery (cold start + mix), and user playlists."""

    def __init__(
        self,
        *,
        recommended_limit: int = DEFAULT_RECOMMENDED_LIMIT,
        min_discovered_mix: int = DEFAULT_MIN_DISCOVERED_MIX,
        max_user_playlists: int = DEFAULT_MAX_USER_PLAYLISTS,
    ) -> None:
        self._recommended_limit = max(1, recommended_limit)
        self._min_discovered_mix = max(0, min(min_discovered_mix, self._recommended_limit))
        self._max_user_playlists = max(0, max_user_playlists)

    def recommend(
        self,
        *,
        mood: SpotifyMood | None,
        environment: EnvironmentPayload | None,
        history: Sequence[SpotifyPlayEvent],
        discovered_pool: Sequence[SpotifyPlaylistItem],
        user_playlists: Sequence[SpotifyPlaylistItem] = (),
        profile_id: int | None = None,
        now: datetime | None = None,
        rotation_step: int = 0,
    ) -> SpotifyPlaylistsPayload:
        """Build the final OLED/WebUI playlist payload: top recommended mix followed by user lists.

        Without a sensor reading there is nothing to compare history against, so learned
        playlists are skipped and only discovered and user playlists remain.
        """
        learned: tuple[SpotifyPlaylistItem, ...] = ()
        if environment is not None:
            learned = rank_learned_playlists(
                history,
                environment,
                now=now,
                profile_id=profile_id,
                limit=self._recommended_limit - self._min_discovered_mix,
            )

        recommended: list[SpotifyPlaylistItem] = list(learned)
        seen_uris: set[str] = {item.uri for item in recommended}

        for candidate in _rotate_items(discovered_pool, rotation_step):
            if len(recommended) >= self._recommended_limit:
                break
            if candidate.uri in seen_uris:
                continue
            seen_uris.add(candidate.uri)
            recommended.append(
                SpotifyPlaylistItem(
                    uri=candidate.uri,
                    name=candidate.name,
                    source=SpotifyPlaylistSource.DISCOVERED,
                )
            )

        user_section: list[SpotifyPlaylistItem] = []
        for item in user_playlists:
            if len(user_section) >= self._max_user_playlists:
                break
            if item.uri in seen_uris:
                continue
            seen_uris.add(item.uri)
            user_section.append(
                SpotifyPlaylistItem(
                    uri=item.uri,
                    name=item.name,
                    source=SpotifyPlaylistSource.USER,
                )
            )

        return SpotifyPlaylistsPayload(mood=mood, items=(*recommended, *user_section))
