from collections.abc import Iterator
from dataclasses import dataclass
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
from shared.protocol import ControlType, GestureType

GLOBAL_APP_PROCESS = "*"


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
    control: ControlType
    gesture: GestureType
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
class ConfigSnapshot:
    """Immutable in-memory configuration snapshot detached from SQLAlchemy ORM."""

    profiles_by_id: dict[int, Profile]
    profiles_by_uid: dict[str, Profile]
    default_profile: Profile
    apps_by_process: dict[str, AppConfig]
    mappings: dict[tuple[int, int, ControlType, GestureType], Mapping]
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
        control: ControlType,
        gesture: GestureType,
    ) -> Mapping | None:
        """Resolve button mapping for the active app, falling back to global '*'."""
        return self._find_mapping(profile_id, app_id, control, (gesture,))

    def resolve_encoder_mapping(
        self,
        profile_id: int,
        app_id: int,
        delta: int,
    ) -> Mapping | None:
        """Prefer directional (CW/CCW) mapping over generic rotate, with '*' fallback."""
        directional = GestureType.ROTATE_CW if delta > 0 else GestureType.ROTATE_CCW
        return self._find_mapping(
            profile_id,
            app_id,
            ControlType.ENCODER,
            (directional, GestureType.ROTATE),
        )

    def resolve_hints(self, profile_id: int, app_id: int) -> tuple[str, str, str]:
        """Return (green, red, encoder) OLED hint labels for the current context."""
        green = self._first_label(
            profile_id,
            app_id,
            ControlType.GREEN,
            (GestureType.SHORT, GestureType.LONG, GestureType.DOUBLE),
        )
        red = self._first_label(
            profile_id,
            app_id,
            ControlType.RED,
            (GestureType.SHORT, GestureType.DOUBLE),
        )
        encoder = self._first_label(
            profile_id,
            app_id,
            ControlType.ENCODER,
            (GestureType.ROTATE, GestureType.ROTATE_CW, GestureType.ROTATE_CCW),
        )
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
        control: ControlType,
        gestures: tuple[GestureType, ...],
    ) -> Iterator[Mapping]:
        for candidate_app_id in self._app_search_order(app_id):
            for gesture in gestures:
                if mapping := self.mappings.get((profile_id, candidate_app_id, control, gesture)):
                    yield mapping

    def _find_mapping(
        self,
        profile_id: int,
        app_id: int,
        control: ControlType,
        gestures: tuple[GestureType, ...],
    ) -> Mapping | None:
        return next(self._iter_mappings(profile_id, app_id, control, gestures), None)

    def _first_label(
        self,
        profile_id: int,
        app_id: int,
        control: ControlType,
        gestures: tuple[GestureType, ...],
    ) -> str:
        return next(
            (
                m.label
                for m in self._iter_mappings(profile_id, app_id, control, gestures)
                if m.label
            ),
            "",
        )


__all__ = [
    "GLOBAL_APP_PROCESS",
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
    "MasterAudioTarget",
    "PluginName",
    "ProcessAudioTarget",
    "Profile",
    "SpecialKey",
    "TriggerType",
    "WsEventType",
]
