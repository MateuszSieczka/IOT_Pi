import json
from dataclasses import asdict, dataclass
from enum import StrEnum
from typing import Self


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


@dataclass(frozen=True, slots=True)
class RfidPayload:
    uid: str

    def to_json(self) -> str:
        return json.dumps(asdict(self))

    @classmethod
    def from_json(cls, raw: str) -> Self:
        data = json.loads(raw)
        return cls(uid=str(data["uid"]))


@dataclass(frozen=True, slots=True)
class InputPayload:
    control: ControlType
    gesture: GestureType
    delta: int = 0

    def to_json(self) -> str:
        return json.dumps(
            {
                "control": self.control.value,
                "gesture": self.gesture.value,
                "delta": self.delta,
            }
        )

    @classmethod
    def from_json(cls, raw: str) -> Self:
        data = json.loads(raw)
        return cls(
            control=ControlType(data["control"]),
            gesture=GestureType(data["gesture"]),
            delta=int(data.get("delta", 0)),
        )


@dataclass(frozen=True, slots=True)
class ModePayload:
    mode: AppMode

    def to_json(self) -> str:
        return json.dumps({"mode": self.mode.value})

    @classmethod
    def from_json(cls, raw: str) -> Self:
        data = json.loads(raw)
        return cls(mode=AppMode(data["mode"]))


@dataclass(frozen=True, slots=True)
class AppStatePayload:
    profile: str
    app_name: str
    process_name: str
    green_hint: str = ""
    red_hint: str = ""
    encoder_hint: str = ""

    def to_json(self) -> str:
        return json.dumps(asdict(self))

    @classmethod
    def from_json(cls, raw: str) -> Self:
        data = json.loads(raw)
        return cls(
            profile=str(data["profile"]),
            app_name=str(data["app_name"]),
            process_name=str(data["process_name"]),
            green_hint=str(data.get("green_hint", "")),
            red_hint=str(data.get("red_hint", "")),
            encoder_hint=str(data.get("encoder_hint", "")),
        )


@dataclass(frozen=True, slots=True)
class FeedbackPayload:
    text: str
    ok: bool = True
    duration_ms: int = 1200

    def to_json(self) -> str:
        return json.dumps(asdict(self))

    @classmethod
    def from_json(cls, raw: str) -> Self:
        data = json.loads(raw)
        return cls(
            text=str(data["text"]),
            ok=bool(data.get("ok", True)),
            duration_ms=int(data.get("duration_ms", 1200)),
        )
