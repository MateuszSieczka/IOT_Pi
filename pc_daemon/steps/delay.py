from enum import StrEnum
from typing import Literal

from pydantic import Field

from pc_daemon.steps.base import PluginName, StepModel


class DelayAction(StrEnum):
    SLEEP = "sleep"


class SleepParams(StepModel):
    ms: int = Field(default=0, ge=0)


class DelaySleepStep(StepModel):
    plugin: Literal[PluginName.DELAY] = PluginName.DELAY
    action: Literal[DelayAction.SLEEP] = DelayAction.SLEEP
    params: SleepParams = Field(default_factory=SleepParams)
