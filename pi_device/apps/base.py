from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, TypeAlias

from PIL.ImageDraw import ImageDraw

from pi_device.hardware.base import LedBackend
from pi_device.input_events import InputEvent
from shared.mqtt_client import MqttPublisher, MqttRoute
from shared.mqtt_topics import PiOwner
from shared.protocol import AppMode, FeedbackPayload

Rect: TypeAlias = tuple[int, int, int, int]


@dataclass(frozen=True, slots=True)
class Hints:
    green: str = ""
    red: str = ""


@dataclass(frozen=True, slots=True)
class StatusBadge:
    text: str
    color: tuple[int, int, int] = (140, 220, 255)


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
    """Base contract for Mini-OS apps running on the Raspberry Pi terminal."""

    mode: AppMode
    title: str
    short_tag: str

    def routes(self, ctx: AppContext) -> tuple[MqttRoute[Any], ...]:
        return ()

    def on_enter(self, ctx: AppContext) -> None:
        pass

    def on_exit(self, ctx: AppContext) -> None:
        pass

    def on_input(self, event: InputEvent, ctx: AppContext) -> None:
        pass

    @abstractmethod
    def render_body(self, draw: ImageDraw, box: Rect, ctx: AppContext) -> None: ...

    def get_hints(self, ctx: AppContext) -> Hints:
        return Hints()

    def get_status_badge(self, ctx: AppContext) -> StatusBadge | None:
        return None

    def render_leds(self, leds: LedBackend, ctx: AppContext) -> None:
        pass
