from enum import StrEnum
from typing import Annotated, Final, Literal, TypeAlias

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter


class ButtonControl(StrEnum):
    GREEN = "green"
    RED = "red"


class ButtonGesture(StrEnum):
    SHORT = "short"
    LONG = "long"
    DOUBLE = "double"


class AppMode(StrEnum):
    APP = "APP"
    HOME = "HOME"
    SPOTIFY = "SPOTIFY"
    POMODORO = "POMODORO"


class DeviceStatus(StrEnum):
    ONLINE = "online"
    OFFLINE = "offline"


class _PayloadModel(BaseModel):
    model_config = ConfigDict(frozen=True)


class _StrictPayloadModel(_PayloadModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class RfidPayload(_PayloadModel):
    uid: str


class ButtonInputPayload(_PayloadModel):
    button: ButtonControl
    gesture: ButtonGesture


class EncoderInputPayload(_PayloadModel):
    delta: int


class ModePayload(_PayloadModel):
    mode: AppMode


class AppStatePayload(_PayloadModel):
    profile: str
    app_name: str
    process_name: str
    green_hint: str = ""
    red_hint: str = ""
    encoder_hint: str = ""


class FeedbackPayload(_PayloadModel):
    text: str
    ok: bool = True
    duration_ms: int = 1200


class StatusPayload(_PayloadModel):
    status: DeviceStatus


class EnvironmentPayload(_PayloadModel):
    temperature_c: float = Field(ge=-40.0, le=85.0, allow_inf_nan=False)
    pressure_hpa: float = Field(ge=300.0, le=1100.0, allow_inf_nan=False)
    humidity_pct: float = Field(ge=0.0, le=100.0, allow_inf_nan=False)


# --- Spotify protocol ---


class SpotifyStatus(StrEnum):
    UNLINKED = "unlinked"
    NO_DEVICES = "no_devices"
    CHOOSE_DEVICE = "choose_device"
    IDLE = "idle"
    PLAYING = "playing"
    PAUSED = "paused"


class SpotifyMood(StrEnum):
    COZY = "cozy"
    FOCUS = "focus"
    CHILL = "chill"
    UPBEAT = "upbeat"
    NIGHT = "night"


class SpotifyAction(StrEnum):
    PLAY_PAUSE = "play_pause"
    NEXT = "next"
    PREVIOUS = "previous"
    VOLUME_DELTA = "volume_delta"
    PLAY_PLAYLIST = "play_playlist"
    SELECT_DEVICE = "select_device"
    CANCEL_PENDING = "cancel_pending"
    OPEN_PC_APP = "open_pc_app"
    REQUEST_LOGIN = "request_login"
    OPEN_PLAYLISTS = "open_playlists"


class SpotifyPlayPauseCmd(_StrictPayloadModel):
    action: Literal[SpotifyAction.PLAY_PAUSE] = SpotifyAction.PLAY_PAUSE


class SpotifyNextCmd(_StrictPayloadModel):
    action: Literal[SpotifyAction.NEXT] = SpotifyAction.NEXT


class SpotifyPreviousCmd(_StrictPayloadModel):
    action: Literal[SpotifyAction.PREVIOUS] = SpotifyAction.PREVIOUS


class SpotifyVolumeDeltaCmd(_StrictPayloadModel):
    action: Literal[SpotifyAction.VOLUME_DELTA] = SpotifyAction.VOLUME_DELTA
    delta: int


class SpotifyPlayPlaylistCmd(_StrictPayloadModel):
    action: Literal[SpotifyAction.PLAY_PLAYLIST] = SpotifyAction.PLAY_PLAYLIST
    playlist_uri: str = Field(min_length=1)


class SpotifySelectDeviceCmd(_StrictPayloadModel):
    action: Literal[SpotifyAction.SELECT_DEVICE] = SpotifyAction.SELECT_DEVICE
    device_id: str = Field(min_length=1)


class SpotifyCancelPendingCmd(_StrictPayloadModel):
    """Abandon playback that is still waiting for a device choice."""

    action: Literal[SpotifyAction.CANCEL_PENDING] = SpotifyAction.CANCEL_PENDING


class SpotifyOpenPcAppCmd(_StrictPayloadModel):
    action: Literal[SpotifyAction.OPEN_PC_APP] = SpotifyAction.OPEN_PC_APP


class SpotifyRequestLoginCmd(_StrictPayloadModel):
    action: Literal[SpotifyAction.REQUEST_LOGIN] = SpotifyAction.REQUEST_LOGIN


class SpotifyOpenPlaylistsCmd(_StrictPayloadModel):
    """Tell the PC that the user looks at the playlists, so it can replace old ones."""

    action: Literal[SpotifyAction.OPEN_PLAYLISTS] = SpotifyAction.OPEN_PLAYLISTS


SpotifyCommand: TypeAlias = Annotated[
    SpotifyPlayPauseCmd
    | SpotifyNextCmd
    | SpotifyPreviousCmd
    | SpotifyVolumeDeltaCmd
    | SpotifyPlayPlaylistCmd
    | SpotifySelectDeviceCmd
    | SpotifyCancelPendingCmd
    | SpotifyOpenPcAppCmd
    | SpotifyRequestLoginCmd
    | SpotifyOpenPlaylistsCmd,
    Field(discriminator="action"),
]

# Volume change per encoder detent: applied by the PC, previewed by the Pi.
SPOTIFY_VOLUME_STEP_PCT: Final[int] = 5

SPOTIFY_COMMAND_ADAPTER: Final[TypeAdapter[SpotifyCommand]] = TypeAdapter(SpotifyCommand)


class SpotifyStatePayload(_PayloadModel):
    status: SpotifyStatus = SpotifyStatus.UNLINKED
    track_name: str = ""
    artist_name: str = ""
    volume_percent: int | None = Field(default=None, ge=0, le=100)
    device_name: str = ""
    mood: SpotifyMood | None = None
    temperature_c: float | None = Field(default=None, ge=-40.0, le=85.0, allow_inf_nan=False)


class SpotifyPlaylistItem(_PayloadModel):
    uri: str = Field(min_length=1)
    name: str = Field(min_length=1)


class SpotifyPlaylistsPayload(_PayloadModel):
    """Recommendations: playlists that suited similar conditions, then new ones for the mood."""

    mood: SpotifyMood | None = None
    learned: tuple[SpotifyPlaylistItem, ...] = ()
    discovered: tuple[SpotifyPlaylistItem, ...] = ()
    loading: bool = False

    @property
    def items(self) -> tuple[SpotifyPlaylistItem, ...]:
        return self.learned + self.discovered


class SpotifyDeviceItem(_PayloadModel):
    id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    is_active: bool = False


class SpotifyDevicesPayload(_PayloadModel):
    items: tuple[SpotifyDeviceItem, ...] = ()
