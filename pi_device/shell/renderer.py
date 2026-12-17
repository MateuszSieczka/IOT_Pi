from dataclasses import dataclass
from typing import Final

from PIL import Image, ImageDraw, ImageFont

from pi_device.apps.base import AppContext, GizmoApp, Hints, StatusBadge
from pi_device.hardware.base import OLED_HEIGHT, OLED_WIDTH
from pi_device.shell.switcher import AppSwitcher
from pi_device.ui.fonts import FontFamily, load_font
from pi_device.ui.layout import Element, Rect, ScreenArea, message
from pi_device.ui.theme import (
    BG_BAR,
    BG_MAIN,
    BORDER,
    COLOR_AMBER,
    COLOR_GREEN,
    COLOR_OFFLINE,
    COLOR_RED,
    COLOR_TEXT,
)

TOP_BAR_HEIGHT: Final[int] = 12
BOTTOM_BAR_Y: Final[int] = 51
BODY_BOX: Final[Rect] = (0, TOP_BAR_HEIGHT + 1, OLED_WIDTH, BOTTOM_BAR_Y)

FONT_TINY: Final[ImageFont.FreeTypeFont] = load_font(8)
FONT_SMALL: Final[ImageFont.FreeTypeFont] = load_font(9)
# Badges are symbols such as a note, which only DejaVu contains.
FONT_BADGE: Final[ImageFont.FreeTypeFont] = load_font(8, FontFamily.DEJAVU_SANS_CONDENSED)


def _clip(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    max_w: int,
) -> str:
    if draw.textlength(text, font=font) <= max_w:
        return text
    while text and draw.textlength(text, font=font) > max_w:
        text = text[:-1]
    return text


PC_OFFLINE: Final[Element] = message("PC offline", "Waiting MQTT...", COLOR_OFFLINE)


@dataclass(frozen=True, slots=True)
class Frame:
    """Rendered screen and, for a moving one, the time when the next frame is due."""

    image: Image.Image
    redraw_at: float | None


class OledRenderer:
    """Renders Gizmo's 3-zone layout (status bar, body, hints) into a 96x64 RGB image."""

    def __init__(self) -> None:
        self._body_area = ScreenArea()

    def render(
        self,
        active_app: GizmoApp,
        all_apps: tuple[GizmoApp, ...],
        switcher: AppSwitcher,
        ctx: AppContext,
        now: float,
    ) -> Frame:
        img = Image.new("RGB", (OLED_WIDTH, OLED_HEIGHT), BG_MAIN)
        draw = ImageDraw.Draw(img)

        badges = self._collect_badges(all_apps, ctx)
        self._draw_top_bar(draw, active_app, badges, ctx)

        if switcher.is_open:
            body, hints = switcher.compose(), switcher.get_hints()
        elif active_app.is_available(ctx):
            body, hints = active_app.compose(ctx), active_app.get_hints(ctx)
        else:
            body, hints = PC_OFFLINE, Hints()
        redraw_at = self._body_area.paint(draw, BODY_BOX, body, now)
        if ctx.feedback is not None and not switcher.is_open:
            self._draw_feedback_toast(draw, ctx.feedback.text, ctx.feedback.ok)
        self._draw_bottom_hints(draw, hints)
        return Frame(img, redraw_at)

    def _collect_badges(self, all_apps: tuple[GizmoApp, ...], ctx: AppContext) -> list[StatusBadge]:
        badges: list[StatusBadge] = []
        for app in all_apps:
            badge = app.get_status_badge(ctx)
            if badge is not None:
                badges.append(badge)
        return badges

    def _draw_top_bar(
        self,
        draw: ImageDraw.ImageDraw,
        active_app: GizmoApp,
        badges: list[StatusBadge],
        ctx: AppContext,
    ) -> None:
        draw.rectangle((0, 0, OLED_WIDTH - 1, TOP_BAR_HEIGHT - 1), fill=BG_BAR)
        draw.line((0, TOP_BAR_HEIGHT, OLED_WIDTH - 1, TOP_BAR_HEIGHT), fill=BORDER)

        if ctx.mqtt_connected and ctx.pc_online:
            dot_color = COLOR_GREEN
        elif ctx.mqtt_connected:
            dot_color = COLOR_AMBER
        else:
            dot_color = COLOR_RED

        draw.ellipse((3, 3, 8, 8), fill=dot_color)
        draw.text((12, 1), active_app.short_tag, font=FONT_TINY, fill=COLOR_TEXT)

        cursor_x = OLED_WIDTH - 3
        for badge in reversed(badges):
            text_w = int(draw.textlength(badge.text, font=FONT_BADGE))
            cursor_x -= text_w
            if cursor_x < 40:
                break
            draw.text((cursor_x, 1), badge.text, font=FONT_BADGE, fill=badge.color)
            cursor_x -= 4

    def _draw_feedback_toast(self, draw: ImageDraw.ImageDraw, text: str, ok: bool) -> None:
        border = COLOR_GREEN if ok else COLOR_RED
        draw.rectangle((3, 34, OLED_WIDTH - 4, 49), fill=(18, 22, 30), outline=border)
        clipped = _clip(draw, text, FONT_SMALL, OLED_WIDTH - 12)
        draw.text((6, 36), clipped, font=FONT_SMALL, fill=COLOR_TEXT)

    def _draw_bottom_hints(self, draw: ImageDraw.ImageDraw, hints: Hints) -> None:
        draw.line((0, BOTTOM_BAR_Y, OLED_WIDTH - 1, BOTTOM_BAR_Y), fill=BORDER)
        draw.rectangle((0, BOTTOM_BAR_Y + 1, OLED_WIDTH - 1, OLED_HEIGHT - 1), fill=BG_BAR)

        if hints.green:
            draw.ellipse((3, 55, 7, 59), fill=COLOR_GREEN)
            draw.text(
                (10, 53), _clip(draw, hints.green, FONT_TINY, 36), font=FONT_TINY, fill=COLOR_TEXT
            )

        if hints.red:
            draw.ellipse((50, 55, 54, 59), fill=COLOR_RED)
            draw.text(
                (57, 53), _clip(draw, hints.red, FONT_TINY, 38), font=FONT_TINY, fill=COLOR_TEXT
            )
