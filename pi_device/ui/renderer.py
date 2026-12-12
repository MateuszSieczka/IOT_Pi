from PIL import Image, ImageDraw, ImageFont

from pi_device.apps.base import AppContext, GizmoApp, Hints, StatusBadge
from pi_device.ui.switcher import AppSwitcher

OLED_WIDTH = 96
OLED_HEIGHT = 64

TOP_BAR_HEIGHT = 12
BOTTOM_BAR_Y = 51
BODY_BOX = (0, TOP_BAR_HEIGHT + 1, OLED_WIDTH, BOTTOM_BAR_Y)

FONT_TINY = ImageFont.load_default(size=8)
FONT_SMALL = ImageFont.load_default(size=9)

BG_MAIN = (10, 12, 18)
BG_BAR = (20, 26, 38)
BORDER = (45, 56, 76)
COLOR_GREEN = (46, 213, 115)
COLOR_RED = (255, 95, 95)
COLOR_AMBER = (245, 180, 60)
COLOR_TEXT = (235, 240, 248)
COLOR_MUTED = (145, 160, 180)
COLOR_HIGHLIGHT = (38, 86, 150)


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


def truncate_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    max_w: int,
) -> str:
    """Truncate text with a '..' suffix so it fits within max_w pixels."""
    if draw.textlength(text, font=font) <= max_w:
        return text
    while text and draw.textlength(text + "..", font=font) > max_w:
        text = text[:-1]
    return text + ".."


class OledRenderer:
    """Renders Gizmo's 3-zone layout (status bar, body, hints) into a 96x64 RGB image."""

    def render(
        self,
        active_app: GizmoApp,
        all_apps: tuple[GizmoApp, ...],
        switcher: AppSwitcher,
        ctx: AppContext,
    ) -> Image.Image:
        img = Image.new("RGB", (OLED_WIDTH, OLED_HEIGHT), BG_MAIN)
        draw = ImageDraw.Draw(img)

        badges = self._collect_badges(all_apps, ctx)
        self._draw_top_bar(draw, active_app, badges, ctx)

        if switcher.is_open:
            self._draw_switcher(draw, switcher)
            self._draw_bottom_hints(draw, Hints(green="OK", red="Back"))
        else:
            active_app.render_body(draw, BODY_BOX, ctx)
            if ctx.feedback is not None:
                self._draw_feedback_toast(draw, ctx.feedback.text, ctx.feedback.ok)
            self._draw_bottom_hints(draw, active_app.get_hints(ctx))

        return img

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
            text_w = int(draw.textlength(badge.text, font=FONT_TINY))
            cursor_x -= text_w
            if cursor_x < 40:
                break
            draw.text((cursor_x, 1), badge.text, font=FONT_TINY, fill=badge.color)
            cursor_x -= 4

    def _draw_switcher(self, draw: ImageDraw.ImageDraw, switcher: AppSwitcher) -> None:
        y = TOP_BAR_HEIGHT + 1
        row_h = 9
        for idx, app in enumerate(switcher.apps):
            if y + row_h > BOTTOM_BAR_Y:
                break
            selected = idx == switcher.selected_index
            if selected:
                draw.rectangle((1, y, OLED_WIDTH - 2, y + row_h - 1), fill=COLOR_HIGHLIGHT)
                prefix = ">"
                color = COLOR_TEXT
            else:
                prefix = " "
                color = COLOR_MUTED
            draw.text((3, y), f"{prefix} {app.mode.value}", font=FONT_TINY, fill=color)
            y += row_h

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
                (57, 53), _clip(draw, hints.red, FONT_TINY, 37), font=FONT_TINY, fill=COLOR_TEXT
            )
