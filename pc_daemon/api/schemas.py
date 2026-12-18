from enum import StrEnum
from typing import Annotated, Literal, TypeAlias
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, WithJsonSchema, field_validator

from pc_daemon.config import NetworkPort
from pc_daemon.models import (
    LABEL_MAX_LENGTH,
    NAME_MAX_LENGTH,
    PROCESS_NAME_MAX_LENGTH,
    AppData,
    AutomationData,
    ConnectionState,
    MappingData,
    TriggerType,
)
from pc_daemon.steps import ActionStep
from shared.controls import RESERVED_SYSTEM_SLOTS, MappingSlot
from shared.profile_protocol import (
    PROFILE_NAME_MAX_LENGTH,
    RFID_UID_MAX_LENGTH,
    Profile,
    ProfilesPayload,
)
from shared.protocol import AppMode, EnvironmentPayload, MoodPayload
from shared.spotify_protocol import SpotifyAccountPayload


class _ApiInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)


class BrokerSettingsDTO(_ApiInput):
    host: str = Field(min_length=1, max_length=255)
    port: NetworkPort

    @field_validator("host")
    @classmethod
    def _validate_host(cls, value: str) -> str:
        if any(ch.isspace() or ord(ch) < 32 or ch in {'"', "'", "\\"} for ch in value):
            raise ValueError("Broker host contains invalid characters")
        return value


class StatusDTO(BaseModel):
    connection_state: ConnectionState
    mqtt_connected: bool
    pi_online: bool
    pi_mode: AppMode
    broker_host: str
    broker_port: int
    active_profile: str | None
    active_app: str
    active_process: str
    last_rfid_uid: str | None
    environment: EnvironmentPayload | None = None
    vibe: MoodPayload | None = None


class ProfileIn(_ApiInput):
    name: str = Field(min_length=1, max_length=PROFILE_NAME_MAX_LENGTH)
    rfid_uid: str = Field(min_length=1, max_length=RFID_UID_MAX_LENGTH)

    def to_profile(self, profile_id: UUID) -> Profile:
        return Profile(id=profile_id, name=self.name, rfid_uid=self.rfid_uid)


class AppIn(_ApiInput):
    process_name: str = Field(min_length=1, max_length=PROCESS_NAME_MAX_LENGTH)
    display_name: str = Field(min_length=1, max_length=NAME_MAX_LENGTH)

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
    profile_id: UUID
    app_id: int
    slot: _AssignableSlot
    label: str = Field(default="", max_length=LABEL_MAX_LENGTH)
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
    profile_id: UUID | None = None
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


class WsEventType(StrEnum):
    SNAPSHOT = "snapshot"
    STATUS = "status"
    RFID = "rfid"
    PROFILES = "profiles"
    SPOTIFY_ACCOUNT = "spotify_account"


class RfidEventDTO(BaseModel):
    uid: str


class SnapshotDTO(BaseModel):
    status: StatusDTO
    profiles: ProfilesPayload | None = None
    spotify_account: SpotifyAccountPayload | None = None


class SnapshotWsMessage(BaseModel):
    event: Literal[WsEventType.SNAPSHOT] = WsEventType.SNAPSHOT
    data: SnapshotDTO


class StatusWsMessage(BaseModel):
    event: Literal[WsEventType.STATUS] = WsEventType.STATUS
    data: StatusDTO


class RfidWsMessage(BaseModel):
    event: Literal[WsEventType.RFID] = WsEventType.RFID
    data: RfidEventDTO


class ProfilesWsMessage(BaseModel):
    event: Literal[WsEventType.PROFILES] = WsEventType.PROFILES
    data: ProfilesPayload


class SpotifyAccountWsMessage(BaseModel):
    event: Literal[WsEventType.SPOTIFY_ACCOUNT] = WsEventType.SPOTIFY_ACCOUNT
    data: SpotifyAccountPayload


WsMessage: TypeAlias = (
    SnapshotWsMessage
    | StatusWsMessage
    | RfidWsMessage
    | ProfilesWsMessage
    | SpotifyAccountWsMessage
)
