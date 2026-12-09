from typing import Literal, TypeAlias

from pydantic import BaseModel, ConfigDict, Field

from pc_daemon.models import TriggerType, WsEventType
from pc_daemon.steps import ActionStep
from shared.protocol import AppMode, ControlType, GestureType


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
    steps: list[ActionStep] = Field(min_length=1)


class MappingOut(BaseModel):
    id: int
    profile_id: int
    app_id: int
    control: ControlType
    gesture: GestureType
    label: str
    steps: list[ActionStep]


class AutomationIn(BaseModel):
    profile_id: int | None = None
    trigger: TriggerType
    enabled: bool = True
    steps: list[ActionStep] = Field(min_length=1)


class AutomationOut(BaseModel):
    id: int
    profile_id: int | None
    trigger: TriggerType
    enabled: bool
    steps: list[ActionStep]


class RfidEventDTO(BaseModel):
    uid: str


class StatusWsMessage(BaseModel):
    event: Literal[WsEventType.STATUS] = WsEventType.STATUS
    data: StatusDTO


class RfidWsMessage(BaseModel):
    event: Literal[WsEventType.RFID] = WsEventType.RFID
    data: RfidEventDTO


WsMessage: TypeAlias = StatusWsMessage | RfidWsMessage
