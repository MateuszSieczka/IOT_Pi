"""Part of the OLED between both bars, painted the way the renderer does it."""

from typing import Final

from PIL import Image, ImageDraw

from pi_device.ui.layout import Element, Rect, ScreenArea

BODY: Final[Rect] = (0, 13, 96, 51)


class Screen:
    def __init__(self) -> None:
        self._area = ScreenArea()
        self.redraw_at: float | None = None

    def paint(self, element: Element, now: float) -> Image.Image:
        image = Image.new("RGB", (96, 64))
        self.redraw_at = self._area.paint(ImageDraw.Draw(image), BODY, element, now)
        return image
