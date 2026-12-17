from dataclasses import dataclass
from typing import Final

from PIL import Image, ImageDraw

from pi_device.apps.base import APP_MENU_HINT, AppContext, GizmoApp, Hints
from pi_device.hardware.base import OLED_HEIGHT, OLED_WIDTH
from pi_device.shell.hint_bar import HintBar
from pi_device.shell.status_bar import StatusBar
from pi_device.shell.switcher import AppSwitcher
from pi_device.shell.toast import Toast
from pi_device.ui.layout import Element, Rect, ScreenArea, Symbol, message
from pi_device.ui.layout.element import earliest
from pi_device.ui.theme import BG_MAIN, COLOR_GREEN, COLOR_OFFLINE

_BAR_HEIGHT: Final[int] = 13
_TOAST_HEIGHT: Final[int] = 16
_TOAST_MARGIN: Final[int] = 3

STATUS_BOX: Final[Rect] = (0, 0, OLED_WIDTH, _BAR_HEIGHT)
BODY_BOX: Final[Rect] = (0, _BAR_HEIGHT, OLED_WIDTH, OLED_HEIGHT - _BAR_HEIGHT)
HINTS_BOX: Final[Rect] = (0, OLED_HEIGHT - _BAR_HEIGHT, OLED_WIDTH, OLED_HEIGHT)
# Over the last rows of the body, with one free row above the hints.
TOAST_BOX: Final[Rect] = (
    _TOAST_MARGIN,
    HINTS_BOX[1] - 1 - _TOAST_HEIGHT,
    OLED_WIDTH - _TOAST_MARGIN,
    HINTS_BOX[1] - 1,
)


@dataclass(frozen=True, slots=True)
class Frame:
    """Rendered screen and, for a moving one, the time when the next frame is due."""

    image: Image.Image
    redraw_at: float | None


class OledRenderer:
    """Puts the status bar, the body, a toast and the hints on the screen."""

    def __init__(self) -> None:
        self._status_area = ScreenArea()
        self._body_area = ScreenArea()
        self._toast_area = ScreenArea()
        self._hints_area = ScreenArea()

    def render(
        self,
        active_app: GizmoApp,
        all_apps: tuple[GizmoApp, ...],
        switcher: AppSwitcher,
        ctx: AppContext,
        now: float,
    ) -> Frame:
        if switcher.is_open:
            body, hints = switcher.compose(), switcher.get_hints()
        elif active_app.is_available(ctx):
            body, hints = active_app.compose(ctx), active_app.get_hints(ctx)
        else:
            body, hints = _offline_notice(ctx), Hints(red=APP_MENU_HINT)

        image = Image.new("RGB", (OLED_WIDTH, OLED_HEIGHT), BG_MAIN)
        draw = ImageDraw.Draw(image)
        frames = [
            self._status_area.paint(
                draw, STATUS_BOX, _status_bar(active_app, all_apps, ctx), now
            ),
            self._body_area.paint(draw, BODY_BOX, body, now),
            self._hints_area.paint(draw, HINTS_BOX, HintBar(hints), now),
        ]
        if ctx.feedback is not None and not switcher.is_open:
            toast = Toast(ctx.feedback.text, ctx.feedback.ok)
            frames.append(self._toast_area.paint(draw, TOAST_BOX, toast, now))
        return Frame(image, earliest(frames))


def _status_bar(
    active_app: GizmoApp, all_apps: tuple[GizmoApp, ...], ctx: AppContext
) -> StatusBar:
    badges = (app.get_status_badge(ctx) for app in all_apps)
    icon_color = COLOR_GREEN if active_app.is_connected(ctx) else COLOR_OFFLINE
    return StatusBar(
        icon=Symbol(active_app.status_icon, icon_color),
        text=active_app.get_status_text(ctx),
        badges=tuple(badge for badge in badges if badge is not None),
    )


def _offline_notice(ctx: AppContext) -> Element:
    missing = "Start Gizmo" if ctx.mqtt_connected else "No MQTT broker"
    return message("PC offline", missing, COLOR_OFFLINE)
