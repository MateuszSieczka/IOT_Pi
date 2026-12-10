from dataclasses import dataclass
from typing import TypeAlias

from shared.protocol import ButtonControl, ButtonGesture


@dataclass(frozen=True, slots=True)
class ButtonEvent:
    button: ButtonControl
    gesture: ButtonGesture


@dataclass(frozen=True, slots=True)
class EncoderEvent:
    delta: int


@dataclass(frozen=True, slots=True)
class RfidEvent:
    uid: str


InputEvent: TypeAlias = ButtonEvent | EncoderEvent | RfidEvent
