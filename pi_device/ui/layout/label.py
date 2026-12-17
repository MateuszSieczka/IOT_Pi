from dataclasses import dataclass
from typing import Self

from PIL.ImageDraw import ImageDraw

from pi_device.ui.layout.element import Element, ElementPainter, Rect
from pi_device.ui.layout.symbol import Symbol, paint_symbol
from pi_device.ui.layout.text import Text, TextPainter


@dataclass(frozen=True, slots=True)
class Label(Element):
    """Text with a symbol in front of it, both in the middle of the available height."""

    symbol: Symbol
    text: Text
    gap: int = 2

    @property
    def height(self) -> int:
        return max(self.text.height, self.symbol.height)

    def create_painter(self) -> ElementPainter[Self]:
        return LabelPainter()


class LabelPainter(ElementPainter[Label]):
    def __init__(self) -> None:
        self._text = TextPainter()

    def paint(self, draw: ImageDraw, box: Rect, label: Label, now: float) -> float | None:
        x0, y0, x1, y1 = box
        paint_symbol(draw, label.symbol, x0, y0, y1)
        text_x = x0 + label.symbol.width + label.gap
        text_y = y0 + (y1 - y0 - label.text.height) // 2
        return self._text.paint(draw, (text_x, text_y, x1, y1), label.text, now)
