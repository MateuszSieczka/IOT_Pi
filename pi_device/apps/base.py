from abc import ABC, abstractmethod
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any, Final

from pi_device.color import RgbColor
from pi_device.input_events import InputEvent
from pi_device.ui.icons import Icon, InlineIcon
from pi_device.ui.layout import Element, Symbol
from pi_device.ui.theme import COLOR_GREEN, COLOR_RED, COLOR_TEXT
from shared.completeness import require_all
from shared.controls import APP_MENU_SLOT, MappingSlot
from shared.mqtt_client import MqttPublisher, MqttRoute
from shared.mqtt_topics import PiOwner
from shared.profile_protocol import Profile
from shared.protocol import AppMode, FeedbackPayload

# The color tells which button, the shape how: a dot is a press, a capsule is a hold.
INPUT_SYMBOLS: Final[Mapping[MappingSlot, Symbol]] = {
    MappingSlot.GREEN_SHORT: Symbol(InlineIcon.PRESS, COLOR_GREEN),
    MappingSlot.GREEN_DOUBLE: Symbol(InlineIcon.DOUBLE_PRESS, COLOR_GREEN),
    MappingSlot.GREEN_LONG: Symbol(InlineIcon.HOLD, COLOR_GREEN),
    MappingSlot.RED_SHORT: Symbol(InlineIcon.PRESS, COLOR_RED),
    MappingSlot.RED_DOUBLE: Symbol(InlineIcon.DOUBLE_PRESS, COLOR_RED),
    MappingSlot.RED_LONG: Symbol(InlineIcon.HOLD, COLOR_RED),
    MappingSlot.ENCODER_ROTATE: Symbol(InlineIcon.TURN, COLOR_TEXT),
    MappingSlot.ENCODER_ROTATE_CW: Symbol(InlineIcon.TURN_RIGHT, COLOR_TEXT),
    MappingSlot.ENCODER_ROTATE_CCW: Symbol(InlineIcon.TURN_LEFT, COLOR_TEXT),
}
require_all(INPUT_SYMBOLS, MappingSlot, "input symbols")


@dataclass(frozen=True, slots=True)
class Hint:
    text: str
    slot: MappingSlot


# Hint for views where the red button only opens the app menu.
APP_MENU_HINT: Final[Hint] = Hint("Apps", APP_MENU_SLOT)


@dataclass(frozen=True, slots=True)
class Hints:
    green: Hint | None = None
    red: Hint | None = None


@dataclass(frozen=True, slots=True)
class StatusBadge:
    text: str
    color: RgbColor = (140, 220, 255)


class AppContext:
    """Shared Mini-OS state and system services exposed to Gizmo apps."""

    def __init__(
        self,
        publisher: MqttPublisher[PiOwner],
        request_redraw: Callable[[], None],
        open_app_menu: Callable[[], None],
        get_profile: Callable[[], Profile],
    ) -> None:
        self.publisher = publisher
        self.request_redraw = request_redraw
        self.open_app_menu = open_app_menu
        self._get_profile = get_profile
        self.mqtt_connected: bool = False
        self.pc_online: bool = False
        self.feedback: FeedbackPayload | None = None
        self.feedback_expires_at: float = 0.0

    @property
    def profile(self) -> Profile:
        """Profile that is active now."""
        return self._get_profile()


class GizmoApp(ABC):
    """Base contract for Mini-OS apps running on the Raspberry Pi terminal.

    Apps describe their screen with compose(); drawing, text scrolling and redraw timing belong
    to the system. The title, icon and accent color represent the app in the menu, status_icon
    in the status bar. An app with needs_pc is replaced by an offline notice and gets no input
    while the PC is unreachable.
    """

    mode: AppMode
    title: str
    icon: Icon
    status_icon: InlineIcon
    accent: RgbColor = COLOR_TEXT
    needs_pc: bool = False

    def is_available(self, ctx: AppContext) -> bool:
        return ctx.pc_online or not self.needs_pc

    def routes(self, ctx: AppContext) -> tuple[MqttRoute[Any], ...]:
        return ()

    def on_enter(self, ctx: AppContext) -> None:
        pass

    def on_exit(self, ctx: AppContext) -> None:
        pass

    def on_input(self, event: InputEvent, ctx: AppContext) -> None:
        pass

    @abstractmethod
    def compose(self, ctx: AppContext) -> Element: ...

    def get_hints(self, ctx: AppContext) -> Hints:
        return Hints()

    def is_connected(self, ctx: AppContext) -> bool:
        """Tell whether the app reaches what it works with; the status icon shows it."""
        return ctx.pc_online

    def get_status_text(self, ctx: AppContext) -> str:
        """Return the text of the status bar while the app is open."""
        return self.title

    def get_status_badge(self, ctx: AppContext) -> StatusBadge | None:
        return None
