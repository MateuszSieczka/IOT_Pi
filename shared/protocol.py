from enum import StrEnum

from pydantic import BaseModel, ConfigDict


class ButtonControl(StrEnum):
    GREEN = "green"
    RED = "red"


class ButtonGesture(StrEnum):
    SHORT = "short"
    LONG = "long"
    DOUBLE = "double"


class ControlType(StrEnum):
    GREEN = "green"
    RED = "red"
    ENCODER = "encoder"


class GestureType(StrEnum):
    SHORT = "short"
    LONG = "long"
    DOUBLE = "double"
    ROTATE = "rotate"
    ROTATE_CW = "rotate_cw"
    ROTATE_CCW = "rotate_ccw"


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
