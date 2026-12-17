from enum import StrEnum

from pydantic import BaseModel, ConfigDict


class PluginName(StrEnum):
    KEYBOARD = "keyboard"
    AUDIO = "audio"
    DELAY = "delay"


class StepModel(BaseModel):
    """Part of a macro step; unknown fields are refused."""

    model_config = ConfigDict(frozen=True, extra="forbid")
