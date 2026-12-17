from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Final

from pi_device.color import RgbColor
from pi_device.hardware.base import LedBackend
from pi_device.input_events import InputEvent
from pi_device.ui.icons import Icon
from pi_device.ui.layout import Element
from pi_device.ui.theme import COLOR_TEXT
from shared.mqtt_client import MqttPublisher, MqttRoute
from shared.mqtt_topics import PiOwner
from shared.protocol import AppMode, FeedbackPayload

# Hint for views where the red button has no action besides the system menu.
MENU_HINT: Final[str] = "Hold:Menu"


@dataclass(frozen=True, slots=True)
class Hints:
    green: str = ""
    red: str = ""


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
    ) -> None:
        self.publisher = publisher
        self.request_redraw = request_redraw
        self.mqtt_connected: bool = False
        self.pc_online: bool = False
        self.feedback: FeedbackPayload | None = None
        self.feedback_expires_at: float = 0.0


class GizmoApp(ABC):
    """Base contract for Mini-OS apps running on the Raspberry Pi terminal.

    Apps describe their screen with compose(); drawing, text scrolling and redraw timing belong
    to the system. The title, icon and accent color represent the app in the menu. An app with
    needs_pc is replaced by an offline notice and gets no input while the PC is unreachable.
    """

    mode: AppMode
    title: str
    short_tag: str
    icon: Icon | None = None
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

    def get_status_badge(self, ctx: AppContext) -> StatusBadge | None:
        return None

    def render_leds(self, leds: LedBackend, ctx: AppContext) -> None:
        pass
