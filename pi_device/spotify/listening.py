import logging
from dataclasses import dataclass
from typing import Final

from pi_device.climate import Climate
from pi_device.spotify.client import SpotifyClient, SpotifyPlayback
from pi_device.storage import PiDatabase, record_spotify_play

logger = logging.getLogger(__name__)

MIN_PLAY_DURATION_S: Final[float] = 30.0


@dataclass(frozen=True, slots=True)
class CompletedPlaySession:
    """Playlist playback session that crossed the minimum listening duration threshold."""

    playlist_uri: str
    playlist_name: str


class PlaybackHistoryTracker:
    """Tracks continuous/paused playlist playback and emits once active play reaches 30 s."""

    def __init__(self, min_duration_s: float = MIN_PLAY_DURATION_S) -> None:
        self._min_duration_s = min_duration_s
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
        now: float,
    ) -> CompletedPlaySession | None:
        """Observe one polled playback snapshot; return a session once when threshold is met."""
        if not playlist_uri:
            self.reset()
            return None

        if playlist_uri != self._active_uri:
            self._active_uri = playlist_uri
            self._active_name = playlist_name
            self._accumulated_s = 0.0
            self._resumed_at = now if is_playing else None
            self._recorded = False
            return None

        if playlist_name:
            self._active_name = playlist_name

        if self._recorded:
            return None

        if is_playing:
            if self._resumed_at is None:
                self._resumed_at = now
            elapsed = self._accumulated_s + max(0.0, now - self._resumed_at)
            if elapsed >= self._min_duration_s:
                self._accumulated_s = elapsed
                self._recorded = True
                return CompletedPlaySession(
                    playlist_uri=playlist_uri,
                    playlist_name=self._active_name or playlist_uri,
                )
        elif self._resumed_at is not None:
            self._accumulated_s += max(0.0, now - self._resumed_at)
            self._resumed_at = None

        return None


class ListeningRecorder:
    """Remembers what the user listens to and in what surroundings."""

    def __init__(self, database: PiDatabase) -> None:
        self._database = database
        self._tracker = PlaybackHistoryTracker()

    def reset(self) -> None:
        self._tracker.reset()

    def observe(
        self,
        client: SpotifyClient,
        playback: SpotifyPlayback | None,
        climate: Climate | None,
        *,
        now: float,
    ) -> None:
        if playback is None:
            self._tracker.reset()
            return
        completed = self._tracker.observe(
            playback.playlist_uri, playback.playlist_name, is_playing=playback.is_playing, now=now
        )
        if completed is None:
            return
        if climate is None:
            self._tracker.rearm()
            return
        with self._database.transaction() as session:
            record_spotify_play(
                session,
                user_id=client.get_user().id,
                playlist_uri=completed.playlist_uri,
                playlist_name=completed.playlist_name,
                environment=climate.environment,
            )
        logger.info("Learned from listening to: %s", completed.playlist_name)
