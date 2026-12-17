from typing import Annotated, Literal, Self, TypeAlias

from pydantic import BaseModel, ConfigDict, Field, WithJsonSchema, field_validator

from pc_daemon.models import (
    AppData,
    AutomationData,
    MappingData,
    ProfileData,
    TriggerType,
    WsEventType,
)
from pc_daemon.steps import ActionStep
from shared.controls import RESERVED_SYSTEM_SLOTS, MappingSlot
from shared.protocol import AppMode, EnvironmentPayload, MoodPayload
from shared.spotify_protocol import SpotifyAccountPayload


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
    environment: EnvironmentPayload | None = None
    vibe: MoodPayload | None = None


class SpotifyClientIdDTO(_ApiInput):
    client_id: str | None = Field(default=None, max_length=128, pattern=r"^[A-Za-z0-9]*$")

    @field_validator("client_id")
    @classmethod
    def _empty_client_id_to_none(cls, value: str | None) -> str | None:
        return value or None


class SpotifyAccountDTO(SpotifyAccountPayload):
    """Account announced by Gizmo, with the address that its Spotify application must allow."""

    redirect_uri: str

    @classmethod
    def of(cls, account: SpotifyAccountPayload, redirect_uri: str) -> Self:
        return cls(redirect_uri=redirect_uri, **account.model_dump())


class ProfileIn(_ApiInput):
    name: str = Field(min_length=1, max_length=64)
    rfid_uid: str | None = Field(default=None, max_length=64)
    is_default: bool = False

    @field_validator("rfid_uid")
    @classmethod
    def _empty_uid_to_none(cls, value: str | None) -> str | None:
        return value or None

    def to_data(self) -> ProfileData:
        return ProfileData(name=self.name, rfid_uid=self.rfid_uid, is_default=self.is_default)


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

    def to_data(self) -> AppData:
        return AppData(process_name=self.process_name, display_name=self.display_name)


class AppOut(AppIn):
    model_config = ConfigDict(from_attributes=True, str_strip_whitespace=True)
    id: int


# Clients learn from the schema which slots they may offer.
_AssignableSlot: TypeAlias = Annotated[
    MappingSlot,
    WithJsonSchema(
        {
            "type": "string",
            "enum": [slot.value for slot in MappingSlot if slot not in RESERVED_SYSTEM_SLOTS],
        }
    ),
]


class MappingBase(_ApiInput):
    profile_id: int
    app_id: int
    slot: _AssignableSlot
    label: str = Field(default="", max_length=32)
    steps: list[ActionStep] = Field(min_length=1)


class MappingIn(MappingBase):
    @field_validator("slot")
    @classmethod
    def _reject_reserved_slot(cls, value: MappingSlot) -> MappingSlot:
        if value in RESERVED_SYSTEM_SLOTS:
            raise ValueError(f"Slot '{value.value}' is reserved by the system")
        return value

    def to_data(self) -> MappingData:
        return MappingData(
            profile_id=self.profile_id,
            app_id=self.app_id,
            slot=self.slot,
            label=self.label,
            steps=tuple(self.steps),
        )


class MappingOut(MappingBase):
    model_config = ConfigDict(from_attributes=True, str_strip_whitespace=True)
    id: int


class AutomationIn(_ApiInput):
    profile_id: int | None = None
    trigger: TriggerType
    enabled: bool = True
    steps: list[ActionStep] = Field(min_length=1)

    def to_data(self) -> AutomationData:
        return AutomationData(
            profile_id=self.profile_id,
            trigger=self.trigger,
            enabled=self.enabled,
            steps=tuple(self.steps),
        )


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


class SpotifyAccountWsMessage(BaseModel):
    event: Literal[WsEventType.SPOTIFY_ACCOUNT] = WsEventType.SPOTIFY_ACCOUNT
    data: SpotifyAccountDTO


WsMessage: TypeAlias = StatusWsMessage | RfidWsMessage | SpotifyAccountWsMessage
