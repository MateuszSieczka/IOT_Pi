from collections.abc import Callable
from typing import Final

from pi_device.climate import Climate
from pi_device.spotify.client import SpotifyClient
from pi_device.spotify.discovery import MoodDiscovery
from pi_device.spotify.models import SpotifyPlaylists
from pi_device.spotify.recommender import recommend_playlists
from pi_device.storage import PiDatabase, list_spotify_plays

# Coming back sooner shows the same playlists, so one seen a moment ago can still be chosen.
PLAYLISTS_MAX_AGE_S: Final[float] = 15 * 60.0


class PlaylistFeed:
    """Keeps the recommendations on the screen and replaces them when they are old."""

    def __init__(
        self, database: PiDatabase, on_change: Callable[[SpotifyPlaylists], None]
    ) -> None:
        self._database = database
        self._on_change = on_change
        self._discovery = MoodDiscovery()
        self._playlists = SpotifyPlaylists()
        self._recommended_at: float | None = None

    def clear(self) -> None:
        """Forget recommendations, which come from the history of one account."""
        self._recommended_at = None
        self._show(SpotifyPlaylists())

    def refresh_old(self, client: SpotifyClient, climate: Climate, *, now: float) -> None:
        """Recommend again, unless the current playlists are recent and fit the mood."""
        is_recent = (
            self._recommended_at is not None and now - self._recommended_at < PLAYLISTS_MAX_AGE_S
        )
        if not is_recent or self._playlists.mood != climate.mood:
            self.refresh(client, climate, now=now)

    def refresh(self, client: SpotifyClient, climate: Climate, *, now: float) -> None:
        playlists = self._playlists
        self._show(SpotifyPlaylists(mood=climate.mood, loading=True))
        try:
            playlists = self._recommend(client, climate)
            self._recommended_at = now
        finally:
            # After a failure the previous playlists come back.
            self._show(playlists)

    def _recommend(self, client: SpotifyClient, climate: Climate) -> SpotifyPlaylists:
        found = self._discovery.find(climate.mood, client.search_playlists)
        with self._database.session() as session:
            plays = list_spotify_plays(session, user_id=client.get_user().id)
        return recommend_playlists(climate, plays, found)

    def _show(self, playlists: SpotifyPlaylists) -> None:
        self._playlists = playlists
        self._on_change(playlists)
