from typing import Literal, Self, TypeAlias

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from pc_daemon.models import TriggerType, WsEventType
from pc_daemon.steps import ActionStep
from shared.protocol import AppMode, ControlType, GestureType

ALLOWED_GESTURES_BY_CONTROL: dict[ControlType, frozenset[GestureType]] = {
    ControlType.GREEN: frozenset({GestureType.SHORT, GestureType.LONG, GestureType.DOUBLE}),
    ControlType.RED: frozenset({GestureType.SHORT, GestureType.DOUBLE}),
    ControlType.ENCODER: frozenset(
        {GestureType.ROTATE, GestureType.ROTATE_CW, GestureType.ROTATE_CCW}
    ),
}


class _ApiInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)


class BrokerSettingsDTO(_ApiInput):
    host: str = Field(min_length=1, max_length=255)
    port: int = Field(default=1883, ge=1, le=65535)

    @field_validator("host")
    @classmethod
    def _validate_host(cls, value: str) -> str:
        if any(ch.isspace() or ord(ch) < 32 or ch in {'"', "'", "\\"} for ch in value):
            raise ValueError("Broker host contains invalid characters")
        return value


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


class ProfileIn(_ApiInput):
    name: str = Field(min_length=1, max_length=64)
    rfid_uid: str | None = Field(default=None, max_length=64)
    is_default: bool = False

    @field_validator("rfid_uid")
    @classmethod
    def _empty_uid_to_none(cls, value: str | None) -> str | None:
        return value or None


class ProfileOut(ProfileIn):
    model_config = ConfigDict(from_attributes=True, str_strip_whitespace=True)
    id: int


class AppIn(_ApiInput):
    process_name: str = Field(min_length=1, max_length=128)
    display_name: str = Field(min_length=1, max_length=64)

    @field_validator("process_name")
    @classmethod
    def _normalize_process_name(cls, value: str) -> str:
        return value.lower()


class AppOut(AppIn):
    model_config = ConfigDict(from_attributes=True, str_strip_whitespace=True)
    id: int


class MappingIn(_ApiInput):
    profile_id: int
    app_id: int
    control: ControlType
    gesture: GestureType
    label: str = Field(default="", max_length=32)
    steps: list[ActionStep] = Field(min_length=1)

    @model_validator(mode="after")
    def _validate_control_gesture(self) -> Self:
        allowed = ALLOWED_GESTURES_BY_CONTROL[self.control]
        if self.gesture not in allowed:
            raise ValueError(
                f"Gesture '{self.gesture.value}' is not valid for control '{self.control.value}'"
            )
        return self


class MappingOut(MappingIn):
    model_config = ConfigDict(from_attributes=True, str_strip_whitespace=True)
    id: int


class AutomationIn(_ApiInput):
    profile_id: int | None = None
    trigger: TriggerType
    enabled: bool = True
    steps: list[ActionStep] = Field(min_length=1)


class AutomationOut(AutomationIn):
    model_config = ConfigDict(from_attributes=True, str_strip_whitespace=True)
    id: int


class RfidEventDTO(BaseModel):
    uid: str


class StatusWsMessage(BaseModel):
    event: Literal[WsEventType.STATUS] = WsEventType.STATUS
    data: StatusDTO


class RfidWsMessage(BaseModel):
    event: Literal[WsEventType.RFID] = WsEventType.RFID
    data: RfidEventDTO


WsMessage: TypeAlias = StatusWsMessage | RfidWsMessage
