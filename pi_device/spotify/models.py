"""What Gizmo shows about Spotify and what the user can tell it to do."""

from dataclasses import dataclass
from enum import StrEnum
from typing import Final, TypeAlias

from shared.protocol import Mood

# Volume change per encoder detent: applied by the player, previewed on the screen.
VOLUME_STEP_PCT: Final[int] = 5


class SpotifyStatus(StrEnum):
    CONNECTING = "connecting"
    OFFLINE = "offline"
    UNLINKED = "unlinked"
    NO_DEVICES = "no_devices"
    CHOOSE_DEVICE = "choose_device"
    IDLE = "idle"
    PLAYING = "playing"
    PAUSED = "paused"


@dataclass(frozen=True, slots=True)
class SpotifyState:
    status: SpotifyStatus = SpotifyStatus.CONNECTING
    track_name: str = ""
    artist_name: str = ""
    volume_percent: int | None = None
    device_name: str = ""
    mood: Mood | None = None
    temperature_c: float | None = None


@dataclass(frozen=True, slots=True)
class SpotifyPlaylist:
    uri: str
    name: str


@dataclass(frozen=True, slots=True)
class SpotifyPlaylists:
    """Recommendations: playlists that suited similar conditions, then new ones for the mood."""

    mood: Mood | None = None
    learned: tuple[SpotifyPlaylist, ...] = ()
    discovered: tuple[SpotifyPlaylist, ...] = ()
    loading: bool = False

    @property
    def items(self) -> tuple[SpotifyPlaylist, ...]:
        return self.learned + self.discovered


@dataclass(frozen=True, slots=True)
class SpotifyDevice:
    id: str
    name: str
    is_active: bool = False


@dataclass(frozen=True, slots=True)
class SpotifyDevices:
    items: tuple[SpotifyDevice, ...] = ()

    @property
    def active(self) -> SpotifyDevice | None:
        return next((device for device in self.items if device.is_active), None)


SpotifyUpdate: TypeAlias = SpotifyState | SpotifyPlaylists | SpotifyDevices


@dataclass(frozen=True, slots=True)
class SpotifyPlayPauseCmd:
    pass


@dataclass(frozen=True, slots=True)
class SpotifyNextCmd:
    pass


@dataclass(frozen=True, slots=True)
class SpotifyPreviousCmd:
    pass


@dataclass(frozen=True, slots=True)
class SpotifyVolumeDeltaCmd:
    delta: int


@dataclass(frozen=True, slots=True)
class SpotifyPlayPlaylistCmd:
    playlist_uri: str


@dataclass(frozen=True, slots=True)
class SpotifySelectDeviceCmd:
    device_id: str


@dataclass(frozen=True, slots=True)
class SpotifyCancelPendingCmd:
    """Abandon playback that is still waiting for a device choice."""


@dataclass(frozen=True, slots=True)
class SpotifyLaunchOnPcCmd:
    pass


@dataclass(frozen=True, slots=True)
class SpotifyRequestLoginCmd:
    pass


@dataclass(frozen=True, slots=True)
class SpotifyOpenPlaylistsCmd:
    """The user looks at the playlists, so old ones should be replaced."""


@dataclass(frozen=True, slots=True)
class SpotifyRefreshPlaylistsCmd:
    """The user wants other playlists now, however recent the current ones are."""


SpotifyCommand: TypeAlias = (
    SpotifyPlayPauseCmd
    | SpotifyNextCmd
    | SpotifyPreviousCmd
    | SpotifyVolumeDeltaCmd
    | SpotifyPlayPlaylistCmd
    | SpotifySelectDeviceCmd
    | SpotifyCancelPendingCmd
    | SpotifyLaunchOnPcCmd
    | SpotifyRequestLoginCmd
    | SpotifyOpenPlaylistsCmd
    | SpotifyRefreshPlaylistsCmd
)
