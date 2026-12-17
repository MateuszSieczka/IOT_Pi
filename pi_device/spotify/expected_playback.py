from dataclasses import dataclass, replace

from pi_device.spotify.client import SpotifyPlayback


@dataclass(slots=True)
class ExpectedPlayback:
    """Remembers what a command just changed until Spotify starts reporting it.

    Spotify answers with the old state for a moment after a command. Without this the screen
    would jump back, and quick volume changes would start from an outdated value.
    """

    is_playing: bool | None = None
    volume_percent: int | None = None
    # Only Spotify knows which track comes next, so this is the one that should disappear.
    skipped_track: str | None = None

    @property
    def is_confirmed(self) -> bool:
        return self == ExpectedPlayback()

    def correct(self, reported: SpotifyPlayback) -> SpotifyPlayback:
        """Return the reported playback with changes that Spotify does not report yet."""
        if self.is_playing == reported.is_playing:
            self.is_playing = None
        if self.volume_percent == reported.volume_percent:
            self.volume_percent = None
        if self.skipped_track != reported.track_name:
            self.skipped_track = None
        if self.is_playing is not None:
            reported = replace(reported, is_playing=self.is_playing)
        if self.volume_percent is not None and reported.volume_percent is not None:
            reported = replace(reported, volume_percent=self.volume_percent)
        return reported
