from dataclasses import dataclass
from typing import Final, Generic, TypeVar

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


class TopicOwner:
    """Base phantom marker identifying which producer owns (publishes) an MQTT topic."""


class PiOwner(TopicOwner):
    """Owner marker for topics published by Raspberry Pi."""


class PcOwner(TopicOwner):
    """Owner marker for topics published by PC daemon."""


OwnerT = TypeVar("OwnerT", bound=TopicOwner)
PayloadT = TypeVar("PayloadT", bound=BaseModel)


@dataclass(frozen=True, slots=True)
class TopicSpec(Generic[OwnerT, PayloadT]):
    """Owner- and payload-typed MQTT topic descriptor."""

    name: str
    payload_type: type[PayloadT]
    qos: int = 0
    retain: bool = False

    def parse(self, raw: str) -> PayloadT:
        return self.payload_type.model_validate_json(raw)


class PiTopics:
    """MQTT topics published by Raspberry Pi (any peer may subscribe to a subset)."""

    RFID: Final[TopicSpec[PiOwner, RfidPayload]] = TopicSpec("gizmo/in/rfid", RfidPayload)
    APP_BUTTON: Final[TopicSpec[PiOwner, ButtonInputPayload]] = TopicSpec(
        "gizmo/in/app/button", ButtonInputPayload
    )
    APP_ENCODER: Final[TopicSpec[PiOwner, EncoderInputPayload]] = TopicSpec(
        "gizmo/in/app/encoder", EncoderInputPayload
    )
    MODE: Final[TopicSpec[PiOwner, ModePayload]] = TopicSpec(
        "gizmo/in/mode", ModePayload, retain=True
    )
    STATUS: Final[TopicSpec[PiOwner, StatusPayload]] = TopicSpec(
        "gizmo/status/pi", StatusPayload, qos=1, retain=True
    )


class PcTopics:
    """MQTT topics published by PC daemon (any peer may subscribe to a subset)."""

    APP_STATE: Final[TopicSpec[PcOwner, AppStatePayload]] = TopicSpec(
        "gizmo/out/app/state", AppStatePayload, retain=True
    )
    FEEDBACK: Final[TopicSpec[PcOwner, FeedbackPayload]] = TopicSpec(
        "gizmo/out/feedback", FeedbackPayload
    )
    STATUS: Final[TopicSpec[PcOwner, StatusPayload]] = TopicSpec(
        "gizmo/status/pc", StatusPayload, qos=1, retain=True
    )
