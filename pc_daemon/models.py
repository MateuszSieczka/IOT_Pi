from dataclasses import dataclass
from enum import StrEnum
from typing import Any, TypeAlias

from shared.protocol import ControlType, GestureType

GLOBAL_APP_PROCESS = "*"


class PluginName(StrEnum):
    KEYBOARD = "keyboard"
    AUDIO = "audio"
    DELAY = "delay"


class KeyboardAction(StrEnum):
    TAP = "tap"
    COMBO = "combo"
    TEXT = "text"


class AudioAction(StrEnum):
    CHANGE_VOLUME = "change_volume"
    SET_VOLUME = "set_volume"
    TOGGLE_MUTE = "toggle_mute"
    SET_MUTE = "set_mute"
    PLAY_PAUSE = "play_pause"
    NEXT = "next"
    PREVIOUS = "previous"


class DelayAction(StrEnum):
    SLEEP = "sleep"


class AudioTarget(StrEnum):
    ACTIVE = "active"
    MASTER = "master"


class TriggerType(StrEnum):
    PROFILE_ENTER = "profile:enter"
    PROFILE_EXIT = "profile:exit"
    PROFILE_RESCAN = "profile:rescan"


class WsEventType(StrEnum):
    STATUS = "status"
    RFID = "rfid"


ActionName: TypeAlias = KeyboardAction | AudioAction | DelayAction


def parse_action(plugin: PluginName, raw_action: str) -> ActionName:
    match plugin:
        case PluginName.KEYBOARD:
            return KeyboardAction(raw_action)
        case PluginName.AUDIO:
            return AudioAction(raw_action)
        case PluginName.DELAY:
            return DelayAction(raw_action)


@dataclass(frozen=True, slots=True)
class ActionStep:
    plugin: PluginName
    action: ActionName
    params: dict[str, Any]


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
        return self.apps_by_process.get(process_name.lower(), self.global_app)

    def resolve_mapping(
        self,
        profile_id: int,
        app_id: int,
        control: ControlType,
        gesture: GestureType,
    ) -> Mapping | None:
        direct = self.mappings.get((profile_id, app_id, control, gesture))
        if direct is not None:
            return direct
        if app_id != self.global_app.id:
            return self.mappings.get((profile_id, self.global_app.id, control, gesture))
        return None

    def resolve_encoder_mapping(
        self,
        profile_id: int,
        app_id: int,
        delta: int,
    ) -> Mapping | None:
        directional = GestureType.ROTATE_CW if delta > 0 else GestureType.ROTATE_CCW
        for candidate_app_id in self._app_search_order(app_id):
            if m := self.mappings.get(
                (profile_id, candidate_app_id, ControlType.ENCODER, directional)
            ):
                return m
            if m := self.mappings.get(
                (profile_id, candidate_app_id, ControlType.ENCODER, GestureType.ROTATE)
            ):
                return m
        return None

    def resolve_hints(self, profile_id: int, app_id: int) -> tuple[str, str, str]:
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

    def _first_label(
        self,
        profile_id: int,
        app_id: int,
        control: ControlType,
        gestures: tuple[GestureType, ...],
    ) -> str:
        for gesture in gestures:
            mapping = self.resolve_mapping(profile_id, app_id, control, gesture)
            if mapping is not None and mapping.label:
                return mapping.label
        return ""
