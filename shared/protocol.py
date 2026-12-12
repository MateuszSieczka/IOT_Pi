from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, model_validator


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


class SpotifyMood(StrEnum):
    COZY = "cozy"
    FOCUS = "focus"
    CHILL = "chill"
    VIBE = "vibe"
    UPBEAT = "upbeat"


class SpotifyPlaylistSource(StrEnum):
    LEARNED = "learned"
    DISCOVERED = "discovered"
    USER = "user"


class SpotifyAction(StrEnum):
    PLAY_PAUSE = "play_pause"
    NEXT = "next"
    PREVIOUS = "previous"
    VOLUME_DELTA = "volume_delta"
    PLAY_PLAYLIST = "play_playlist"
    SELECT_DEVICE = "select_device"
    OPEN_PC_APP = "open_pc_app"
    REQUEST_LOGIN = "request_login"
    REFRESH = "refresh"


class EnvironmentPayload(_PayloadModel):
    temperature_c: float | None = Field(default=None, ge=-55.0, le=125.0, allow_inf_nan=False)
    pressure_hpa: float | None = Field(default=None, ge=300.0, le=1200.0, allow_inf_nan=False)
    humidity_pct: float | None = Field(default=None, ge=0.0, le=100.0, allow_inf_nan=False)


class SpotifyCommandPayload(_PayloadModel):
    action: SpotifyAction
    delta: int | None = None
    playlist_uri: str | None = None
    device_id: str | None = None

    @model_validator(mode="after")
    def _validate_action_args(self) -> "SpotifyCommandPayload":
        if self.action == SpotifyAction.VOLUME_DELTA and self.delta is None:
            raise ValueError("volume_delta requires delta")
        if self.action == SpotifyAction.PLAY_PLAYLIST and not self.playlist_uri:
            raise ValueError("play_playlist requires playlist_uri")
        if self.action == SpotifyAction.SELECT_DEVICE and not self.device_id:
            raise ValueError("select_device requires device_id")
        return self


class SpotifyStatePayload(_PayloadModel):
    linked: bool = False
    is_playing: bool = False
    track_name: str = ""
    artist_name: str = ""
    volume_percent: int | None = Field(default=None, ge=0, le=100)
    device_name: str = ""
    mood: SpotifyMood | None = None
    temperature_c: float | None = Field(default=None, ge=-55.0, le=125.0, allow_inf_nan=False)
    choose_device: bool = False
    no_devices: bool = False


class SpotifyPlaylistItem(_PayloadModel):
    uri: str = Field(min_length=1)
    name: str = Field(min_length=1)
    source: SpotifyPlaylistSource = SpotifyPlaylistSource.USER


class SpotifyPlaylistsPayload(_PayloadModel):
    mood: SpotifyMood | None = None
    items: tuple[SpotifyPlaylistItem, ...] = ()


class SpotifyDeviceItem(_PayloadModel):
    id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    is_active: bool = False


class SpotifyDevicesPayload(_PayloadModel):
    items: tuple[SpotifyDeviceItem, ...] = ()
