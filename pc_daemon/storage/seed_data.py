"""Configuration that a new installation starts with."""

from dataclasses import dataclass
from typing import Final

from pc_daemon.models import GLOBAL_APP_PROCESS, TriggerType
from pc_daemon.steps import (
    ActionStep,
    AudioChangeVolumeStep,
    AudioSetMuteStep,
    AudioTargetParams,
    AudioToggleMuteStep,
    ChangeVolumeParams,
    ComboParams,
    DelaySleepStep,
    KeyboardComboStep,
    KeyboardTapStep,
    KeySpec,
    ProcessAudioTarget,
    SetMuteParams,
    SleepParams,
    SpecialKey,
    TapParams,
)
from shared.controls import MappingSlot

_CTRL: Final[SpecialKey] = SpecialKey.CTRL
_SHIFT: Final[SpecialKey] = SpecialKey.SHIFT
_TAB: Final[SpecialKey] = SpecialKey.TAB

_DEFAULT: Final[str] = "Default"
_WORK: Final[str] = "Work"

_ANY_APP: Final[str] = GLOBAL_APP_PROCESS
_CHROME: Final[str] = "chrome.exe"
_SPOTIFY: Final[str] = "spotify.exe"
_VS_CODE: Final[str] = "code.exe"
_DISCORD: Final[str] = "discord.exe"


@dataclass(frozen=True, slots=True)
class SeedProfile:
    name: str
    rfid_uid: str
    is_default: bool = False


@dataclass(frozen=True, slots=True)
class SeedApp:
    process_name: str
    display_name: str


@dataclass(frozen=True, slots=True)
class SeedMapping:
    profile: str
    process_name: str
    slot: MappingSlot
    label: str
    steps: tuple[ActionStep, ...]


@dataclass(frozen=True, slots=True)
class SeedAutomation:
    profile: str
    trigger: TriggerType
    steps: tuple[ActionStep, ...]


def _map(
    profile: str, process_name: str, slot: MappingSlot, label: str, *steps: ActionStep
) -> SeedMapping:
    return SeedMapping(profile, process_name, slot, label, steps)


def _tap(key: KeySpec) -> KeyboardTapStep:
    return KeyboardTapStep(params=TapParams(key=key))


def _combo(*keys: KeySpec) -> KeyboardComboStep:
    return KeyboardComboStep(params=ComboParams(keys=keys))


def _volume(step: float) -> AudioChangeVolumeStep:
    return AudioChangeVolumeStep(params=ChangeVolumeParams(step=step))


_SPOTIFY_AUDIO: Final[ProcessAudioTarget] = ProcessAudioTarget(process=_SPOTIFY)
_SPOTIFY_MUTE: Final[AudioToggleMuteStep] = AudioToggleMuteStep(
    params=AudioTargetParams(target=_SPOTIFY_AUDIO)
)
_SPOTIFY_VOLUME: Final[AudioChangeVolumeStep] = AudioChangeVolumeStep(
    params=ChangeVolumeParams(target=_SPOTIFY_AUDIO, step=0.05)
)
_FORMAT_AND_SAVE: Final[tuple[ActionStep, ...]] = (
    _combo(_SHIFT, SpecialKey.ALT, "f"),
    DelaySleepStep(params=SleepParams(ms=150)),
    _combo(_CTRL, "s"),
)
_MUTE_DISCORD: Final[AudioSetMuteStep] = AudioSetMuteStep(
    params=SetMuteParams(target=ProcessAudioTarget(process=_DISCORD), muted=True)
)

PROFILES: Final[tuple[SeedProfile, ...]] = (
    SeedProfile(_DEFAULT, "SIM-DEFAULT", is_default=True),
    SeedProfile(_WORK, "SIM-WORK"),
)

APPS: Final[tuple[SeedApp, ...]] = (
    SeedApp(_ANY_APP, "Desktop"),
    SeedApp(_CHROME, "Chrome"),
    SeedApp(_SPOTIFY, "Spotify"),
    SeedApp(_VS_CODE, "VS Code"),
    SeedApp(_DISCORD, "Discord"),
)

MAPPINGS: Final[tuple[SeedMapping, ...]] = (
    # These work wherever the active app has no mapping of its own
    _map(_DEFAULT, _ANY_APP, MappingSlot.GREEN_SHORT, "Play", _tap(SpecialKey.MEDIA_PLAY_PAUSE)),
    _map(_DEFAULT, _ANY_APP, MappingSlot.GREEN_DOUBLE, "Next", _tap(SpecialKey.MEDIA_NEXT)),
    _map(_DEFAULT, _ANY_APP, MappingSlot.RED_SHORT, "Mute", AudioToggleMuteStep()),
    _map(_DEFAULT, _ANY_APP, MappingSlot.ENCODER_ROTATE, "Vol", _volume(0.05)),
    _map(_DEFAULT, _CHROME, MappingSlot.GREEN_SHORT, "NewTab", _combo(_CTRL, "t")),
    _map(_DEFAULT, _CHROME, MappingSlot.RED_SHORT, "Close", _combo(_CTRL, "w")),
    _map(_DEFAULT, _CHROME, MappingSlot.ENCODER_ROTATE_CW, "Tabs", _combo(_CTRL, _TAB)),
    _map(_DEFAULT, _CHROME, MappingSlot.ENCODER_ROTATE_CCW, "Tabs", _combo(_CTRL, _SHIFT, _TAB)),
    _map(_DEFAULT, _SPOTIFY, MappingSlot.GREEN_SHORT, "Play", _tap(SpecialKey.MEDIA_PLAY_PAUSE)),
    _map(_DEFAULT, _SPOTIFY, MappingSlot.RED_SHORT, "Mute", _SPOTIFY_MUTE),
    _map(_DEFAULT, _SPOTIFY, MappingSlot.ENCODER_ROTATE, "Vol", _SPOTIFY_VOLUME),
    _map(_DEFAULT, _VS_CODE, MappingSlot.GREEN_SHORT, "Save", _combo(_CTRL, "s")),
    _map(_DEFAULT, _VS_CODE, MappingSlot.GREEN_LONG, "Fmt+Sv", *_FORMAT_AND_SAVE),
    _map(_DEFAULT, _VS_CODE, MappingSlot.RED_SHORT, "Term", _combo(_CTRL, "`")),
    _map(_WORK, _ANY_APP, MappingSlot.GREEN_SHORT, "MuteMic", _combo(_CTRL, _SHIFT, "m")),
    _map(_WORK, _ANY_APP, MappingSlot.RED_SHORT, "MuteApp", AudioToggleMuteStep()),
    _map(_WORK, _ANY_APP, MappingSlot.ENCODER_ROTATE, "Vol", _volume(0.04)),
)

AUTOMATIONS: Final[tuple[SeedAutomation, ...]] = (
    SeedAutomation(_WORK, TriggerType.PROFILE_ENTER, (_MUTE_DISCORD,)),
)
