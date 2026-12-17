from dataclasses import dataclass
from typing import Final, Self

from PIL.ImageDraw import ImageDraw

from pi_device.ui.layout import Element, ElementPainter, Overflow, Rect, Text, TextPainter
from pi_device.ui.theme import BG_TOAST, COLOR_GREEN, COLOR_RED

_PADDING: Final[int] = 3


@dataclass(frozen=True, slots=True)
class Toast(Element):
    """Short message drawn over the screen for a moment."""

    text: str
    ok: bool

    def create_painter(self) -> ElementPainter[Self]:
        return ToastPainter()


class ToastPainter(ElementPainter[Toast]):
    def __init__(self) -> None:
        self._text = TextPainter()

    def paint(self, draw: ImageDraw, box: Rect, toast: Toast, now: float) -> float | None:
        x0, y0, x1, y1 = box
        outline = COLOR_GREEN if toast.ok else COLOR_RED
        draw.rectangle((x0, y0, x1 - 1, y1 - 1), fill=BG_TOAST, outline=outline)
        text = Text(toast.text, overflow=Overflow.CLIP)
        text_y = y0 + (y1 - y0 - text.height) // 2
        return self._text.paint(draw, (x0 + _PADDING, text_y, x1 - _PADDING, y1), text, now)
