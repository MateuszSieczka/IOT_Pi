from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from pc_daemon.models import (
    ActionName,
    PluginName,
    TriggerType,
    parse_action,
)
from shared.protocol import AppMode, ControlType, GestureType


class ActionStepDTO(BaseModel):
    plugin: PluginName
    action: ActionName
    params: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _validate_action_for_plugin(self) -> "ActionStepDTO":
        self.action = parse_action(self.plugin, self.action.value)
        return self


class BrokerSettingsDTO(BaseModel):
    host: str = Field(min_length=1, max_length=255)
    port: int = Field(default=1883, ge=1, le=65535)


class StatusDTO(BaseModel):
    mqtt_connected: bool
    pi_online: bool
    pi_mode: AppMode
    broker_host: str
    broker_port: int
    active_profile_id: int
    active_profile: str
    active_app: str
    active_process: str
    last_rfid_uid: str | None


class ProfileIn(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    rfid_uid: str | None = Field(default=None, max_length=64)
    is_default: bool = False


class ProfileOut(ProfileIn):
    model_config = ConfigDict(from_attributes=True)
    id: int


class AppIn(BaseModel):
    process_name: str = Field(min_length=1, max_length=128)
    display_name: str = Field(min_length=1, max_length=64)


class AppOut(AppIn):
    model_config = ConfigDict(from_attributes=True)
    id: int


class MappingIn(BaseModel):
    profile_id: int
    app_id: int
    control: ControlType
    gesture: GestureType
    label: str = Field(default="", max_length=32)
    steps: list[ActionStepDTO] = Field(min_length=1)


class MappingOut(BaseModel):
    id: int
    profile_id: int
    app_id: int
    control: ControlType
    gesture: GestureType
    label: str
    steps: list[ActionStepDTO]


class AutomationIn(BaseModel):
    profile_id: int | None = None
    trigger: TriggerType
    enabled: bool = True
    steps: list[ActionStepDTO] = Field(min_length=1)


class AutomationOut(BaseModel):
    id: int
    profile_id: int | None
    trigger: TriggerType
    enabled: bool
    steps: list[ActionStepDTO]
