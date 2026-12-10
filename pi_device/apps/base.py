from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass
from typing import TypeAlias

from PIL.ImageDraw import ImageDraw

from pi_device.hardware.base import LedBackend
from pi_device.input_events import InputEvent
from shared.protocol import (
    AppMode,
    AppStatePayload,
    ButtonInputPayload,
    EncoderInputPayload,
    FeedbackPayload,
)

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
    """Shared state and actions exposed to Gizmo apps."""

    def __init__(
        self,
        publish_button: Callable[[ButtonInputPayload], None],
        publish_encoder: Callable[[EncoderInputPayload], None],
        request_redraw: Callable[[], None],
    ) -> None:
        self.publish_button = publish_button
        self.publish_encoder = publish_encoder
        self.request_redraw = request_redraw
        self.mqtt_connected: bool = False
        self.pc_online: bool = False
        self.app_state: AppStatePayload = AppStatePayload(
            profile="Default",
            app_name="Waiting PC",
            process_name="*",
        )
        self.feedback: FeedbackPayload | None = None
        self.feedback_expires_at: float = 0.0


class GizmoApp(ABC):
    """Base contract for Mini-OS apps running on the Raspberry Pi terminal."""

    mode: AppMode
    title: str
    short_tag: str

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
