from collections.abc import Iterable
from enum import StrEnum
from typing import Annotated, Any, Final, Literal, TypeAlias

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, TypeAdapter


class PluginName(StrEnum):
    KEYBOARD = "keyboard"
    AUDIO = "audio"
    DELAY = "delay"


class KeyboardAction(StrEnum):
    TAP = "tap"
    COMBO = "combo"
    TEXT = "text"


class AudioAction(StrEnum):
    CHANGE_VOLUME = "change_volume"
    SET_VOLUME = "set_volume"
    TOGGLE_MUTE = "toggle_mute"
    SET_MUTE = "set_mute"
    PLAY_PAUSE = "play_pause"
    NEXT = "next"
    PREVIOUS = "previous"


class DelayAction(StrEnum):
    SLEEP = "sleep"


class AudioTargetKind(StrEnum):
    ACTIVE = "active"
    MASTER = "master"
    PROCESS = "process"


class _StrictModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class ActiveAudioTarget(_StrictModel):
    kind: Literal[AudioTargetKind.ACTIVE] = AudioTargetKind.ACTIVE


class MasterAudioTarget(_StrictModel):
    kind: Literal[AudioTargetKind.MASTER] = AudioTargetKind.MASTER


class ProcessAudioTarget(_StrictModel):
    kind: Literal[AudioTargetKind.PROCESS] = AudioTargetKind.PROCESS
    process: str = Field(min_length=1)


AudioTarget: TypeAlias = Annotated[
    ActiveAudioTarget | MasterAudioTarget | ProcessAudioTarget,
    Field(discriminator="kind"),
]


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


# --- Keyboard steps ---


class TapParams(_StrictModel):
    key: KeySpec


class ComboParams(_StrictModel):
    keys: tuple[KeySpec, ...] = Field(min_length=1)


class TextParams(_StrictModel):
    text: str


class KeyboardTapStep(_StrictModel):
    plugin: Literal[PluginName.KEYBOARD] = PluginName.KEYBOARD
    action: Literal[KeyboardAction.TAP] = KeyboardAction.TAP
    params: TapParams


class KeyboardComboStep(_StrictModel):
    plugin: Literal[PluginName.KEYBOARD] = PluginName.KEYBOARD
    action: Literal[KeyboardAction.COMBO] = KeyboardAction.COMBO
    params: ComboParams


class KeyboardTextStep(_StrictModel):
    plugin: Literal[PluginName.KEYBOARD] = PluginName.KEYBOARD
    action: Literal[KeyboardAction.TEXT] = KeyboardAction.TEXT
    params: TextParams


# --- Audio steps ---


class AudioTargetParams(_StrictModel):
    target: AudioTarget = Field(default_factory=ActiveAudioTarget)


class ChangeVolumeParams(_StrictModel):
    target: AudioTarget = Field(default_factory=ActiveAudioTarget)
    step: float = Field(default=0.05, gt=0.0, le=1.0)
    delta: int = 1


class SetVolumeParams(_StrictModel):
    target: AudioTarget = Field(default_factory=ActiveAudioTarget)
    level: float = Field(ge=0.0, le=1.0)


class SetMuteParams(_StrictModel):
    target: AudioTarget = Field(default_factory=ActiveAudioTarget)
    muted: bool


class AudioChangeVolumeStep(_StrictModel):
    plugin: Literal[PluginName.AUDIO] = PluginName.AUDIO
    action: Literal[AudioAction.CHANGE_VOLUME] = AudioAction.CHANGE_VOLUME
    params: ChangeVolumeParams = Field(default_factory=ChangeVolumeParams)


class AudioSetVolumeStep(_StrictModel):
    plugin: Literal[PluginName.AUDIO] = PluginName.AUDIO
    action: Literal[AudioAction.SET_VOLUME] = AudioAction.SET_VOLUME
    params: SetVolumeParams


class AudioToggleMuteStep(_StrictModel):
    plugin: Literal[PluginName.AUDIO] = PluginName.AUDIO
    action: Literal[AudioAction.TOGGLE_MUTE] = AudioAction.TOGGLE_MUTE
    params: AudioTargetParams = Field(default_factory=AudioTargetParams)


class AudioSetMuteStep(_StrictModel):
    plugin: Literal[PluginName.AUDIO] = PluginName.AUDIO
    action: Literal[AudioAction.SET_MUTE] = AudioAction.SET_MUTE
    params: SetMuteParams


class AudioPlayPauseStep(_StrictModel):
    plugin: Literal[PluginName.AUDIO] = PluginName.AUDIO
    action: Literal[AudioAction.PLAY_PAUSE] = AudioAction.PLAY_PAUSE
    params: AudioTargetParams = Field(default_factory=AudioTargetParams)


class AudioNextStep(_StrictModel):
    plugin: Literal[PluginName.AUDIO] = PluginName.AUDIO
    action: Literal[AudioAction.NEXT] = AudioAction.NEXT
    params: AudioTargetParams = Field(default_factory=AudioTargetParams)


class AudioPreviousStep(_StrictModel):
    plugin: Literal[PluginName.AUDIO] = PluginName.AUDIO
    action: Literal[AudioAction.PREVIOUS] = AudioAction.PREVIOUS
    params: AudioTargetParams = Field(default_factory=AudioTargetParams)


# --- Delay steps ---


class SleepParams(_StrictModel):
    ms: int = Field(default=0, ge=0)


class DelaySleepStep(_StrictModel):
    plugin: Literal[PluginName.DELAY] = PluginName.DELAY
    action: Literal[DelayAction.SLEEP] = DelayAction.SLEEP
    params: SleepParams = Field(default_factory=SleepParams)


KeyboardStep: TypeAlias = KeyboardTapStep | KeyboardComboStep | KeyboardTextStep
AudioVolumeStep: TypeAlias = (
    AudioChangeVolumeStep | AudioSetVolumeStep | AudioToggleMuteStep | AudioSetMuteStep
)
AudioMediaStep: TypeAlias = AudioPlayPauseStep | AudioNextStep | AudioPreviousStep
AudioStep: TypeAlias = AudioVolumeStep | AudioMediaStep
DelayStep: TypeAlias = DelaySleepStep
ActionStep: TypeAlias = KeyboardStep | AudioStep | DelayStep

_ACTION_STEP_ADAPTER: Final[TypeAdapter[ActionStep]] = TypeAdapter(ActionStep)


def parse_action_step(raw: object) -> ActionStep:
    """Validate and deserialize a raw dict into a typed ActionStep variant."""
    return _ACTION_STEP_ADAPTER.validate_python(raw)


def parse_action_steps(raw_steps: Iterable[object]) -> tuple[ActionStep, ...]:
    return tuple(parse_action_step(raw) for raw in raw_steps)


def dump_action_steps(steps: Iterable[ActionStep]) -> list[dict[str, Any]]:
    """Serialize steps to the JSON form stored in the database."""
    return [step.model_dump(mode="json") for step in steps]
