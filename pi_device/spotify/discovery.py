from collections.abc import Callable, Iterable, Sequence
from typing import Final, TypeAlias

from pi_device.spotify.models import SpotifyPlaylist
from shared.protocol import Mood

DEFAULT_SEARCH_LIMIT: Final[int] = 10

PlaylistSearchFn: TypeAlias = Callable[[str, int], Sequence[SpotifyPlaylist]]
QueryResolver: TypeAlias = Callable[[Mood], tuple[str, ...]]


class MoodQueryRegistry:
    """Registry mapping each Mood to its cold-start discovery search queries."""

    def __init__(self) -> None:
        self._queries: dict[Mood, tuple[str, ...]] = {}

    def register(self, mood: Mood, queries: Sequence[str]) -> None:
        cleaned = tuple(q.strip() for q in queries if q.strip())
        if not cleaned:
            raise ValueError(f"Discovery queries for mood '{mood.value}' cannot be empty")
        self._queries[mood] = cleaned

    def get(self, mood: Mood) -> tuple[str, ...]:
        return self._queries[mood]

    def require_all(self, moods: Iterable[Mood]) -> None:
        missing = [mood.value for mood in moods if mood not in self._queries]
        if missing:
            raise ValueError(f"Missing discovery queries for moods: {', '.join(missing)}")

    def __call__(self, mood: Mood) -> tuple[str, ...]:
        return self.get(mood)


def create_default_query_registry() -> MoodQueryRegistry:
    registry = MoodQueryRegistry()
    registry.register(
        Mood.COZY,
        ("cozy acoustic indie", "rainy day jazz lofi", "warm autumn folk"),
    )
    registry.register(
        Mood.FOCUS,
        ("deep focus instrumental", "coding lofi beats", "ambient concentration"),
    )
    registry.register(
        Mood.CHILL,
        ("chill downtempo electronic", "mellow indie soul", "afternoon chillhop"),
    )
    registry.register(
        Mood.UPBEAT,
        ("upbeat indie feel good", "sunny groove funk house", "morning energy boost"),
    )
    registry.register(
        Mood.NIGHT,
        ("late night ambient electronic", "midnight lofi chill", "night drive synthwave"),
    )
    registry.require_all(Mood)
    return registry


class MoodDiscovery:
    """Finds public playlists for a mood, with a different result each time.

    Consecutive calls take the next search query of the mood and start from a further result.
    """

    def __init__(
        self,
        *,
        query_resolver: QueryResolver | None = None,
        search_limit: int = DEFAULT_SEARCH_LIMIT,
    ) -> None:
        self._resolve_queries: QueryResolver = query_resolver or create_default_query_registry()
        self._search_limit = max(1, search_limit)
        self._steps: dict[Mood, int] = {}

    def find(self, mood: Mood, search: PlaylistSearchFn) -> tuple[SpotifyPlaylist, ...]:
        queries = self._resolve_queries(mood)
        if not queries:
            raise ValueError(f"QueryResolver returned no queries for mood '{mood.value}'")
        step = self._steps.get(mood, 0)
        found: dict[str, SpotifyPlaylist] = {}
        for item in search(queries[step % len(queries)], self._search_limit):
            found.setdefault(item.uri, item)
        self._steps[mood] = step + 1

        items = tuple(found.values())
        offset = step % len(items) if items else 0
        return items[offset:] + items[:offset]
