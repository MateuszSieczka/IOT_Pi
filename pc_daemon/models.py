from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from pc_daemon.steps import (
    ActionStep,
    ActiveAudioTarget,
    AudioAction,
    AudioTarget,
    AudioTargetKind,
    DelayAction,
    KeyboardAction,
    MasterAudioTarget,
    PluginName,
    ProcessAudioTarget,
    SpecialKey,
)
from shared.protocol import ButtonControl, ButtonGesture

GLOBAL_APP_PROCESS = "*"


class MappingSlot(StrEnum):
    """Physical input slots supported by Gizmo hardware."""

    GREEN_SHORT = "green:short"
    GREEN_LONG = "green:long"
    GREEN_DOUBLE = "green:double"
    RED_SHORT = "red:short"
    RED_LONG = "red:long"
    RED_DOUBLE = "red:double"
    ENCODER_ROTATE = "encoder:rotate"
    ENCODER_ROTATE_CW = "encoder:rotate_cw"
    ENCODER_ROTATE_CCW = "encoder:rotate_ccw"

    @classmethod
    def from_button(cls, button: ButtonControl, gesture: ButtonGesture) -> "MappingSlot":
        return _BUTTON_TO_SLOT[(button, gesture)]


_BUTTON_TO_SLOT: dict[tuple[ButtonControl, ButtonGesture], MappingSlot] = {
    (ButtonControl.GREEN, ButtonGesture.SHORT): MappingSlot.GREEN_SHORT,
    (ButtonControl.GREEN, ButtonGesture.LONG): MappingSlot.GREEN_LONG,
    (ButtonControl.GREEN, ButtonGesture.DOUBLE): MappingSlot.GREEN_DOUBLE,
    (ButtonControl.RED, ButtonGesture.SHORT): MappingSlot.RED_SHORT,
    (ButtonControl.RED, ButtonGesture.LONG): MappingSlot.RED_LONG,
    (ButtonControl.RED, ButtonGesture.DOUBLE): MappingSlot.RED_DOUBLE,
}

# System-reserved slots (currently App Switcher shortcut). Kept separate from MappingSlot
# so changing the menu shortcut is a runtime policy change, not a schema/enum migration.
RESERVED_SYSTEM_SLOTS: frozenset[MappingSlot] = frozenset({MappingSlot.RED_LONG})

GREEN_HINT_SLOTS: tuple[MappingSlot, ...] = (
    MappingSlot.GREEN_SHORT,
    MappingSlot.GREEN_LONG,
    MappingSlot.GREEN_DOUBLE,
)
RED_HINT_SLOTS: tuple[MappingSlot, ...] = (
    MappingSlot.RED_SHORT,
    MappingSlot.RED_LONG,
    MappingSlot.RED_DOUBLE,
)
ENCODER_HINT_SLOTS: tuple[MappingSlot, ...] = (
    MappingSlot.ENCODER_ROTATE,
    MappingSlot.ENCODER_ROTATE_CW,
    MappingSlot.ENCODER_ROTATE_CCW,
)


class TriggerType(StrEnum):
    PROFILE_ENTER = "profile:enter"
    PROFILE_EXIT = "profile:exit"
    PROFILE_RESCAN = "profile:rescan"


class WsEventType(StrEnum):
    STATUS = "status"
    RFID = "rfid"


@dataclass(frozen=True, slots=True)
class Profile:
    id: int
    name: str
    rfid_uid: str | None
    is_default: bool


@dataclass(frozen=True, slots=True)
class AppConfig:
    id: int
    process_name: str
    display_name: str


@dataclass(frozen=True, slots=True)
class Mapping:
    id: int
    profile_id: int
    app_id: int
    slot: MappingSlot
    label: str
    steps: tuple[ActionStep, ...]


@dataclass(frozen=True, slots=True)
class Automation:
    id: int
    profile_id: int | None
    trigger: TriggerType
    enabled: bool
    steps: tuple[ActionStep, ...]


@dataclass(frozen=True, slots=True)
class SpotifyPlayEvent:
    """Detached record of a playlist play captured with ambient sensor context."""

    id: int
    played_at: datetime
    profile_id: int | None
    playlist_uri: str
    playlist_name: str
    temperature_c: float | None = None
    pressure_hpa: float | None = None
    humidity_pct: float | None = None


@dataclass(frozen=True, slots=True)
class ConfigSnapshot:
    """Immutable in-memory configuration snapshot detached from SQLAlchemy ORM."""

    profiles_by_id: dict[int, Profile]
    profiles_by_uid: dict[str, Profile]
    default_profile: Profile
    apps_by_process: dict[str, AppConfig]
    mappings: dict[tuple[int, int, MappingSlot], Mapping]
    automations: tuple[Automation, ...]

    @property
    def global_app(self) -> AppConfig:
        return self.apps_by_process[GLOBAL_APP_PROCESS]

    def resolve_app(self, process_name: str) -> AppConfig:
        """Return matching app config or the global '*' fallback."""
        return self.apps_by_process.get(process_name.lower(), self.global_app)

    def resolve_mapping(
        self,
        profile_id: int,
        app_id: int,
        slot: MappingSlot,
    ) -> Mapping | None:
        """Resolve mapping for the active app, falling back to global '*'."""
        return self._find_mapping(profile_id, app_id, (slot,))

    def resolve_encoder_mapping(
        self,
        profile_id: int,
        app_id: int,
        delta: int,
    ) -> Mapping | None:
        """Prefer directional (CW/CCW) mapping over generic rotate, with '*' fallback."""
        directional = MappingSlot.ENCODER_ROTATE_CW if delta > 0 else MappingSlot.ENCODER_ROTATE_CCW
        return self._find_mapping(
            profile_id,
            app_id,
            (directional, MappingSlot.ENCODER_ROTATE),
        )

    def resolve_hints(self, profile_id: int, app_id: int) -> tuple[str, str, str]:
        """Return (green, red, encoder) OLED hint labels for the current context."""
        green = self._first_label(profile_id, app_id, GREEN_HINT_SLOTS)
        red = self._first_label(profile_id, app_id, RED_HINT_SLOTS)
        encoder = self._first_label(profile_id, app_id, ENCODER_HINT_SLOTS)
        return green, red, encoder

    def resolve_automations(self, profile_id: int, trigger: TriggerType) -> tuple[Automation, ...]:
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
        profile_id: int,
        app_id: int,
        slots: tuple[MappingSlot, ...],
    ) -> Iterator[Mapping]:
        for candidate_app_id in self._app_search_order(app_id):
            for slot in slots:
                if mapping := self.mappings.get((profile_id, candidate_app_id, slot)):
                    yield mapping

    def _find_mapping(
        self,
        profile_id: int,
        app_id: int,
        slots: tuple[MappingSlot, ...],
    ) -> Mapping | None:
        return next(self._iter_mappings(profile_id, app_id, slots), None)

    def _first_label(
        self,
        profile_id: int,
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


__all__ = [
    "ENCODER_HINT_SLOTS",
    "GLOBAL_APP_PROCESS",
    "GREEN_HINT_SLOTS",
    "RED_HINT_SLOTS",
    "RESERVED_SYSTEM_SLOTS",
    "ActionStep",
    "ActiveAudioTarget",
    "AppConfig",
    "AudioAction",
    "AudioTarget",
    "AudioTargetKind",
    "Automation",
    "ConfigSnapshot",
    "DelayAction",
    "KeyboardAction",
    "Mapping",
    "MappingSlot",
    "MasterAudioTarget",
    "PluginName",
    "ProcessAudioTarget",
    "Profile",
    "SpecialKey",
    "SpotifyPlayEvent",
    "TriggerType",
    "WsEventType",
]
