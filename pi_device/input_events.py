from dataclasses import dataclass
from typing import TypeAlias

from shared.protocol import ControlType, GestureType


@dataclass(frozen=True, slots=True)
class ButtonEvent:
    button: ControlType
    gesture: GestureType


@dataclass(frozen=True, slots=True)
class EncoderEvent:
    delta: int


@dataclass(frozen=True, slots=True)
class RfidEvent:
    uid: str


InputEvent: TypeAlias = ButtonEvent | EncoderEvent | RfidEvent
