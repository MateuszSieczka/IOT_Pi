from collections.abc import Iterator
from dataclasses import dataclass
from enum import StrEnum
from typing import Final
from uuid import UUID

from pc_daemon.steps import ActionStep
from shared.controls import (
    ENCODER_HINT_SLOTS,
    GREEN_HINT_SLOTS,
    RED_HINT_SLOTS,
    RESERVED_SYSTEM_SLOTS,
    MappingSlot,
)

GLOBAL_APP_PROCESS: Final[str] = "*"

# The longest texts accepted by the API and stored in the database.
NAME_MAX_LENGTH: Final[int] = 64
PROCESS_NAME_MAX_LENGTH: Final[int] = 128
LABEL_MAX_LENGTH: Final[int] = 32


class TriggerType(StrEnum):
    PROFILE_ENTER = "profile:enter"
    PROFILE_EXIT = "profile:exit"
    PROFILE_RESCAN = "profile:rescan"


class ConnectionState(StrEnum):
    """High-level PC-to-Gizmo link state reported to the UI and tray."""

    CONNECTING = "connecting"
    BROKER_OFFLINE = "broker_offline"
    GIZMO_OFFLINE = "gizmo_offline"
    ONLINE = "online"


@dataclass(frozen=True, slots=True)
class AppData:
    """Editable fields of an app, shared by new apps that do not have an id yet."""

    process_name: str
    display_name: str


@dataclass(frozen=True, slots=True)
class AppConfig(AppData):
    id: int


@dataclass(frozen=True, slots=True)
class MappingData:
    """Macro for an input of Gizmo; its profile is on Gizmo and may no longer exist."""

    profile_id: UUID
    app_id: int
    slot: MappingSlot
    label: str
    steps: tuple[ActionStep, ...]


@dataclass(frozen=True, slots=True)
class Mapping(MappingData):
    id: int


@dataclass(frozen=True, slots=True)
class AutomationData:
    """Macro for a change of the profile; without a profile it runs for all of them."""

    profile_id: UUID | None
    trigger: TriggerType
    enabled: bool
    steps: tuple[ActionStep, ...]


@dataclass(frozen=True, slots=True)
class Automation(AutomationData):
    id: int


@dataclass(frozen=True, slots=True)
class ConfigSnapshot:
    """Immutable in-memory configuration snapshot detached from SQLAlchemy ORM."""

    apps_by_process: dict[str, AppConfig]
    mappings: dict[tuple[UUID, int, MappingSlot], Mapping]
    automations: tuple[Automation, ...]

    @property
    def global_app(self) -> AppConfig:
        return self.apps_by_process[GLOBAL_APP_PROCESS]

    def resolve_app(self, process_name: str) -> AppConfig:
        """Return matching app config or the global '*' fallback."""
        return self.apps_by_process.get(process_name.lower(), self.global_app)

    def resolve_mapping(
        self,
        profile_id: UUID,
        app_id: int,
        slot: MappingSlot,
    ) -> Mapping | None:
        """Resolve mapping for the active app, falling back to global '*'."""
        return self._find_mapping(profile_id, app_id, (slot,))

    def resolve_encoder_mapping(
        self,
        profile_id: UUID,
        app_id: int,
        delta: int,
    ) -> Mapping | None:
        """Prefer directional (CW/CCW) mapping over generic rotate, with '*' fallback."""
        return self._find_mapping(profile_id, app_id, MappingSlot.from_rotation(delta))

    def resolve_hints(self, profile_id: UUID, app_id: int) -> tuple[str, str, str]:
        """Return (green, red, encoder) OLED hint labels for the current context."""
        green = self._first_label(profile_id, app_id, GREEN_HINT_SLOTS)
        red = self._first_label(profile_id, app_id, RED_HINT_SLOTS)
        encoder = self._first_label(profile_id, app_id, ENCODER_HINT_SLOTS)
        return green, red, encoder

    def resolve_automations(self, profile_id: UUID, trigger: TriggerType) -> tuple[Automation, ...]:
        return tuple(
            auto
            for auto in self.automations
            if auto.enabled and auto.trigger == trigger and auto.profile_id in (None, profile_id)
        )

    def _app_search_order(self, app_id: int) -> tuple[int, ...]:
        if app_id == self.global_app.id:
            return (app_id,)
        return (app_id, self.global_app.id)

    def _iter_mappings(
        self,
        profile_id: UUID,
        app_id: int,
        slots: tuple[MappingSlot, ...],
    ) -> Iterator[Mapping]:
        for candidate_app_id in self._app_search_order(app_id):
            for slot in slots:
                if mapping := self.mappings.get((profile_id, candidate_app_id, slot)):
                    yield mapping

    def _find_mapping(
        self,
        profile_id: UUID,
        app_id: int,
        slots: tuple[MappingSlot, ...],
    ) -> Mapping | None:
        return next(self._iter_mappings(profile_id, app_id, slots), None)

    def _first_label(
        self,
        profile_id: UUID,
        app_id: int,
        slots: tuple[MappingSlot, ...],
    ) -> str:
        return next(
            (
                m.label
                for m in self._iter_mappings(profile_id, app_id, slots)
                if m.slot not in RESERVED_SYSTEM_SLOTS and m.label
            ),
            "",
        )
