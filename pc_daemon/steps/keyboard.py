from enum import StrEnum
from typing import Annotated, Literal, TypeAlias

from pydantic import AfterValidator, Field

from pc_daemon.steps.base import PluginName, StepModel


class KeyboardAction(StrEnum):
    TAP = "tap"
    COMBO = "combo"
    TEXT = "text"


class SpecialKey(StrEnum):
    CTRL = "ctrl"
    SHIFT = "shift"
    ALT = "alt"
    WIN = "win"
    TAB = "tab"
    ENTER = "enter"
    ESC = "esc"
    SPACE = "space"
    BACKSPACE = "backspace"
    DELETE = "delete"
    UP = "up"
    DOWN = "down"
    LEFT = "left"
    RIGHT = "right"
    MEDIA_PLAY_PAUSE = "media_play_pause"
    MEDIA_NEXT = "media_next"
    MEDIA_PREVIOUS = "media_previous"
    MEDIA_VOLUME_UP = "media_volume_up"
    MEDIA_VOLUME_DOWN = "media_volume_down"
    MEDIA_VOLUME_MUTE = "media_volume_mute"
    F1 = "f1"
    F2 = "f2"
    F3 = "f3"
    F4 = "f4"
    F5 = "f5"
    F6 = "f6"
    F7 = "f7"
    F8 = "f8"
    F9 = "f9"
    F10 = "f10"
    F11 = "f11"
    F12 = "f12"


def _validate_key_spec(value: SpecialKey | str) -> SpecialKey | str:
    if isinstance(value, SpecialKey):
        return value
    try:
        return SpecialKey(value.lower())
    except ValueError:
        pass
    if len(value) == 1 and value.isprintable() and not value.isspace():
        return value
    raise ValueError(f"Unsupported key: {value!r}")


KeySpec: TypeAlias = Annotated[SpecialKey | str, AfterValidator(_validate_key_spec)]


class TapParams(StepModel):
    key: KeySpec


class ComboParams(StepModel):
    keys: tuple[KeySpec, ...] = Field(min_length=1)


class TextParams(StepModel):
    text: str


class KeyboardTapStep(StepModel):
    plugin: Literal[PluginName.KEYBOARD] = PluginName.KEYBOARD
    action: Literal[KeyboardAction.TAP] = KeyboardAction.TAP
    params: TapParams


class KeyboardComboStep(StepModel):
    plugin: Literal[PluginName.KEYBOARD] = PluginName.KEYBOARD
    action: Literal[KeyboardAction.COMBO] = KeyboardAction.COMBO
    params: ComboParams


class KeyboardTextStep(StepModel):
    plugin: Literal[PluginName.KEYBOARD] = PluginName.KEYBOARD
    action: Literal[KeyboardAction.TEXT] = KeyboardAction.TEXT
    params: TextParams


KeyboardStep: TypeAlias = KeyboardTapStep | KeyboardComboStep | KeyboardTextStep
