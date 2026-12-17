from typing import Final

from PIL.ImageDraw import ImageDraw
from PIL.ImageFont import FreeTypeFont

from pi_device.apps.base import AppContext, GizmoApp, Hints, Rect
from pi_device.hardware.base import RgbColor
from pi_device.ui.fonts import load_font
from shared.protocol import AppMode

FONT_TITLE: Final[FreeTypeFont] = load_font(11)
FONT_BODY: Final[FreeTypeFont] = load_font(9)


class PlaceholderApp(GizmoApp):
    """Stub view for post-MVP apps (HOME, SPOTIFY, POMODORO)."""

    def __init__(
        self,
        mode: AppMode,
        title: str,
        short_tag: str,
        accent: RgbColor = (120, 190, 255),
    ) -> None:
        self.mode = mode
        self.title = title
        self.short_tag = short_tag
        self._accent = accent

    def render_body(self, draw: ImageDraw, box: Rect, ctx: AppContext) -> None:
        x0, y0, _x1, _y1 = box
        draw.text((x0 + 4, y0 + 3), self.title, font=FONT_TITLE, fill=self._accent)
        draw.text((x0 + 4, y0 + 20), "Coming soon", font=FONT_BODY, fill=(195, 200, 210))

    def get_hints(self, ctx: AppContext) -> Hints:
        return Hints(green="", red="Hold:Menu")
