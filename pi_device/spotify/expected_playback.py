from dataclasses import dataclass, replace
from typing import Final

from pi_device.spotify.client import SpotifyPlayback

EXPECTATION_LIFETIME_S: Final[float] = 3.0


@dataclass(slots=True)
class ExpectedPlayback:
    """Remembers what a command just changed until Spotify starts reporting it.

    Spotify answers with the old state for a moment after a command. Without this the screen
    would jump back, and quick volume changes would start from an outdated value.
    """

    is_playing: bool | None = None
    volume_percent: int | None = None
    expires_at: float = 0.0

    def expect(
        self, *, now: float, is_playing: bool | None = None, volume_percent: int | None = None
    ) -> None:
        if is_playing is not None:
            self.is_playing = is_playing
        if volume_percent is not None:
            self.volume_percent = volume_percent
        self.expires_at = now + EXPECTATION_LIFETIME_S

    def clear(self) -> None:
        self.is_playing = None
        self.volume_percent = None

    def correct(self, reported: SpotifyPlayback, *, now: float) -> SpotifyPlayback:
        """Return the reported playback with changes that Spotify does not report yet."""
        if now >= self.expires_at:
            self.clear()
        if self.is_playing == reported.is_playing:
            self.is_playing = None
        if self.volume_percent == reported.volume_percent:
            self.volume_percent = None
        if self.is_playing is not None:
            reported = replace(reported, is_playing=self.is_playing)
        if self.volume_percent is not None and reported.volume_percent is not None:
            reported = replace(reported, volume_percent=self.volume_percent)
        return reported
