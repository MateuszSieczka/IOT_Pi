from dataclasses import dataclass
from typing import Protocol

from pi_device.spotify.models import SpotifyDevice, SpotifyPlaylist


class SpotifyClientError(RuntimeError):
    """Raised when a Spotify backend operation fails."""

    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class SpotifyUnreachableError(SpotifyClientError):
    """Raised when a request does not get to Spotify, usually for lack of internet."""


class SpotifyPremiumRequiredError(SpotifyClientError):
    """Raised when controlling playback is refused to an account without Premium."""


@dataclass(frozen=True, slots=True)
class SpotifyUser:
    """Identity of the currently authenticated Spotify account."""

    id: str
    display_name: str


@dataclass(frozen=True, slots=True)
class SpotifyPlayback:
    """Normalized snapshot of the user's current Spotify playback state."""

    is_playing: bool
    track_name: str
    artist_name: str
    volume_percent: int | None
    device_id: str | None
    device_name: str
    playlist_uri: str | None = None
    playlist_name: str = ""


class SpotifyClient(Protocol):
    """Spotify as seen by one logged-in account."""

    def get_user(self) -> SpotifyUser: ...

    def get_playback(self) -> SpotifyPlayback | None: ...

    def get_devices(self) -> tuple[SpotifyDevice, ...]: ...

    def search_playlists(self, query: str, limit: int = 10) -> tuple[SpotifyPlaylist, ...]: ...

    def play(self, device_id: str, context_uri: str | None = None) -> None: ...

    def pause(self, device_id: str | None = None) -> None: ...

    def next_track(self, device_id: str | None = None) -> None: ...

    def previous_track(self, device_id: str | None = None) -> None: ...

    def set_volume(self, volume_percent: int, device_id: str | None = None) -> None: ...

    def transfer_playback(self, device_id: str, *, play: bool = False) -> None: ...
