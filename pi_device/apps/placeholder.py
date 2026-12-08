from PIL import ImageFont
from PIL.ImageDraw import ImageDraw

from pi_device.apps.base import AppContext, GizmoApp, Hints, Rect
from shared.protocol import AppMode

FONT_TITLE = ImageFont.load_default(size=11)
FONT_BODY = ImageFont.load_default(size=9)


class PlaceholderApp(GizmoApp):
    """Stub view for post-MVP apps (HOME, SPOTIFY, POMODORO)."""

    def __init__(
        self,
        mode: AppMode,
        title: str,
        short_tag: str,
        accent: tuple[int, int, int] = (120, 190, 255),
    ) -> None:
        self.mode = mode
        self.title = title
        self.short_tag = short_tag
        self._accent = accent

    def render_body(self, draw: ImageDraw, box: Rect, ctx: AppContext) -> None:
        x0, y0, _x1, _y1 = box
        draw.text((x0 + 4, y0 + 3), self.title, font=FONT_TITLE, fill=self._accent)
        draw.text((x0 + 4, y0 + 17), "Do zaimple-", font=FONT_BODY, fill=(195, 200, 210))
        draw.text((x0 + 4, y0 + 27), "mentowania", font=FONT_BODY, fill=(195, 200, 210))

    def get_hints(self, ctx: AppContext) -> Hints:
        return Hints(green="", red="Hold:Menu")
