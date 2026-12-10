from dataclasses import dataclass
from typing import Any, Final, Generic, TypeVar

from pydantic import BaseModel

from shared.protocol import (
    AppStatePayload,
    ButtonInputPayload,
    EncoderInputPayload,
    FeedbackPayload,
    ModePayload,
    RfidPayload,
    StatusPayload,
)


class TopicDirection:
    """Base phantom marker for MQTT topic direction."""


class PiToPcDir(TopicDirection):
    """Direction marker for topics published by Raspberry Pi to PC."""


class PcToPiDir(TopicDirection):
    """Direction marker for topics published by PC daemon to Raspberry Pi."""


DirT = TypeVar("DirT", bound=TopicDirection)
PayloadT = TypeVar("PayloadT", bound=BaseModel)


@dataclass(frozen=True, slots=True)
class TopicSpec(Generic[DirT, PayloadT]):
    """Direction- and payload-typed MQTT topic descriptor."""

    name: str
    payload_type: type[PayloadT]
    qos: int = 0
    retain: bool = False

    def parse(self, raw: str) -> PayloadT:
        return self.payload_type.model_validate_json(raw)


class _TopicGroup(Generic[DirT]):
    @classmethod
    def all(cls) -> tuple[TopicSpec[DirT, Any], ...]:
        return tuple(v for v in vars(cls).values() if isinstance(v, TopicSpec))


class PiToPc(_TopicGroup[PiToPcDir]):
    """MQTT topics published by Raspberry Pi and subscribed by PC daemon."""

    RFID: Final[TopicSpec[PiToPcDir, RfidPayload]] = TopicSpec("gizmo/in/rfid", RfidPayload)
    APP_BUTTON: Final[TopicSpec[PiToPcDir, ButtonInputPayload]] = TopicSpec(
        "gizmo/in/app/button", ButtonInputPayload
    )
    APP_ENCODER: Final[TopicSpec[PiToPcDir, EncoderInputPayload]] = TopicSpec(
        "gizmo/in/app/encoder", EncoderInputPayload
    )
    MODE: Final[TopicSpec[PiToPcDir, ModePayload]] = TopicSpec(
        "gizmo/in/mode", ModePayload, retain=True
    )
    STATUS: Final[TopicSpec[PiToPcDir, StatusPayload]] = TopicSpec(
        "gizmo/status/pi", StatusPayload, qos=1, retain=True
    )


class PcToPi(_TopicGroup[PcToPiDir]):
    """MQTT topics published by PC daemon and subscribed by Raspberry Pi."""

    APP_STATE: Final[TopicSpec[PcToPiDir, AppStatePayload]] = TopicSpec(
        "gizmo/out/app/state", AppStatePayload, retain=True
    )
    FEEDBACK: Final[TopicSpec[PcToPiDir, FeedbackPayload]] = TopicSpec(
        "gizmo/out/feedback", FeedbackPayload
    )
    STATUS: Final[TopicSpec[PcToPiDir, StatusPayload]] = TopicSpec(
        "gizmo/status/pc", StatusPayload, qos=1, retain=True
    )
