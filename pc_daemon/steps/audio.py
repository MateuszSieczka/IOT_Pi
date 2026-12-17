from enum import StrEnum
from typing import Annotated, Literal, TypeAlias

from pydantic import Field

from pc_daemon.steps.base import PluginName, StepModel


class AudioAction(StrEnum):
    CHANGE_VOLUME = "change_volume"
    SET_VOLUME = "set_volume"
    TOGGLE_MUTE = "toggle_mute"
    SET_MUTE = "set_mute"
    PLAY_PAUSE = "play_pause"
    NEXT = "next"
    PREVIOUS = "previous"


class AudioTargetKind(StrEnum):
    ACTIVE = "active"
    MASTER = "master"
    PROCESS = "process"


class ActiveAudioTarget(StepModel):
    kind: Literal[AudioTargetKind.ACTIVE] = AudioTargetKind.ACTIVE


class MasterAudioTarget(StepModel):
    kind: Literal[AudioTargetKind.MASTER] = AudioTargetKind.MASTER


class ProcessAudioTarget(StepModel):
    kind: Literal[AudioTargetKind.PROCESS] = AudioTargetKind.PROCESS
    process: str = Field(min_length=1)


AudioTarget: TypeAlias = Annotated[
    ActiveAudioTarget | MasterAudioTarget | ProcessAudioTarget,
    Field(discriminator="kind"),
]


class AudioTargetParams(StepModel):
    target: AudioTarget = Field(default_factory=ActiveAudioTarget)


class ChangeVolumeParams(StepModel):
    target: AudioTarget = Field(default_factory=ActiveAudioTarget)
    step: float = Field(default=0.05, gt=0.0, le=1.0)
    delta: int = 1


class SetVolumeParams(StepModel):
    target: AudioTarget = Field(default_factory=ActiveAudioTarget)
    level: float = Field(ge=0.0, le=1.0)


class SetMuteParams(StepModel):
    target: AudioTarget = Field(default_factory=ActiveAudioTarget)
    muted: bool


class AudioChangeVolumeStep(StepModel):
    plugin: Literal[PluginName.AUDIO] = PluginName.AUDIO
    action: Literal[AudioAction.CHANGE_VOLUME] = AudioAction.CHANGE_VOLUME
    params: ChangeVolumeParams = Field(default_factory=ChangeVolumeParams)


class AudioSetVolumeStep(StepModel):
    plugin: Literal[PluginName.AUDIO] = PluginName.AUDIO
    action: Literal[AudioAction.SET_VOLUME] = AudioAction.SET_VOLUME
    params: SetVolumeParams


class AudioToggleMuteStep(StepModel):
    plugin: Literal[PluginName.AUDIO] = PluginName.AUDIO
    action: Literal[AudioAction.TOGGLE_MUTE] = AudioAction.TOGGLE_MUTE
    params: AudioTargetParams = Field(default_factory=AudioTargetParams)


class AudioSetMuteStep(StepModel):
    plugin: Literal[PluginName.AUDIO] = PluginName.AUDIO
    action: Literal[AudioAction.SET_MUTE] = AudioAction.SET_MUTE
    params: SetMuteParams


class AudioPlayPauseStep(StepModel):
    plugin: Literal[PluginName.AUDIO] = PluginName.AUDIO
    action: Literal[AudioAction.PLAY_PAUSE] = AudioAction.PLAY_PAUSE
    params: AudioTargetParams = Field(default_factory=AudioTargetParams)


class AudioNextStep(StepModel):
    plugin: Literal[PluginName.AUDIO] = PluginName.AUDIO
    action: Literal[AudioAction.NEXT] = AudioAction.NEXT
    params: AudioTargetParams = Field(default_factory=AudioTargetParams)


class AudioPreviousStep(StepModel):
    plugin: Literal[PluginName.AUDIO] = PluginName.AUDIO
    action: Literal[AudioAction.PREVIOUS] = AudioAction.PREVIOUS
    params: AudioTargetParams = Field(default_factory=AudioTargetParams)


AudioVolumeStep: TypeAlias = (
    AudioChangeVolumeStep | AudioSetVolumeStep | AudioToggleMuteStep | AudioSetMuteStep
)
AudioMediaStep: TypeAlias = AudioPlayPauseStep | AudioNextStep | AudioPreviousStep
AudioStep: TypeAlias = AudioVolumeStep | AudioMediaStep
