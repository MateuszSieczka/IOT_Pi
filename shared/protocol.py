from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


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


class PayloadModel(BaseModel):
    model_config = ConfigDict(frozen=True)


class StrictPayloadModel(PayloadModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class RfidPayload(PayloadModel):
    """Card put on the reader; is_rescan when its profile was already active."""

    uid: str
    is_rescan: bool = False


class ButtonInputPayload(PayloadModel):
    button: ButtonControl
    gesture: ButtonGesture


class EncoderInputPayload(PayloadModel):
    delta: int


class ModePayload(PayloadModel):
    mode: AppMode


class AppStatePayload(PayloadModel):
    profile: str
    app_name: str
    process_name: str
    green_hint: str = ""
    red_hint: str = ""
    encoder_hint: str = ""


class FeedbackPayload(PayloadModel):
    text: str
    ok: bool = True
    duration_ms: int = 1200


class StatusPayload(PayloadModel):
    status: DeviceStatus


class EnvironmentPayload(PayloadModel):
    """Reading of the BME280 sensor, limited to what it can measure."""

    temperature_c: float = Field(ge=-40.0, le=85.0, allow_inf_nan=False)
    pressure_hpa: float = Field(ge=300.0, le=1100.0, allow_inf_nan=False)
    humidity_pct: float = Field(ge=0.0, le=100.0, allow_inf_nan=False)


class Mood(StrEnum):
    COZY = "cozy"
    FOCUS = "focus"
    CHILL = "chill"
    UPBEAT = "upbeat"
    NIGHT = "night"


class PressureTrend(StrEnum):
    FALLING = "falling"
    STABLE = "stable"
    RISING = "rising"


class MoodPayload(PayloadModel):
    """Mood of the surroundings with what it was based on."""

    mood: Mood
    pressure_trend: PressureTrend
    pressure_delta_hpa: float
    reason: str
