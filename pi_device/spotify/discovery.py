from collections.abc import Callable, Mapping, Sequence
from typing import Final, TypeAlias

from pi_device.spotify.models import SpotifyPlaylist
from shared.completeness import require_all
from shared.protocol import Mood

# Spotify returns no more than this at once.
SEARCH_LIMIT: Final[int] = 10

PlaylistSearch: TypeAlias = Callable[[str, int], Sequence[SpotifyPlaylist]]

_QUERIES: Final[Mapping[Mood, tuple[str, ...]]] = {
    Mood.COZY: ("cozy acoustic indie", "rainy day jazz lofi", "warm autumn folk"),
    Mood.FOCUS: ("deep focus instrumental", "coding lofi beats", "ambient concentration"),
    Mood.CHILL: ("chill downtempo electronic", "mellow indie soul", "afternoon chillhop"),
    Mood.UPBEAT: ("upbeat indie feel good", "sunny groove funk house", "morning energy boost"),
    Mood.NIGHT: ("late night ambient electronic", "midnight lofi chill", "night drive synthwave"),
}
require_all(_QUERIES, Mood, "search queries for moods")


class MoodDiscovery:
    """Finds public playlists for a mood, with a different result each time.

    Consecutive calls take the next search query of the mood and start from a further result.
    """

    def __init__(self) -> None:
        self._steps: dict[Mood, int] = {}

    def find(self, mood: Mood, search: PlaylistSearch) -> tuple[SpotifyPlaylist, ...]:
        queries = _QUERIES[mood]
        step = self._steps.get(mood, 0)
        found: dict[str, SpotifyPlaylist] = {}
        for playlist in search(queries[step % len(queries)], SEARCH_LIMIT):
            found.setdefault(playlist.uri, playlist)
        self._steps[mood] = step + 1

        playlists = tuple(found.values())
        offset = step % len(playlists) if playlists else 0
        return playlists[offset:] + playlists[:offset]
