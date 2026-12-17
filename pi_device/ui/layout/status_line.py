from dataclasses import dataclass
from typing import Final

from PIL.ImageDraw import ImageDraw

from pi_device.color import RgbColor
from pi_device.ui.icons import InlineIcon
from pi_device.ui.layout.element import Element, ElementPainter, Rect
from pi_device.ui.layout.symbol import Symbol, paint_symbol
from pi_device.ui.layout.text import MARGIN_X, Overflow, Text, TextPainter
from pi_device.ui.theme import COLOR_MUTED, COLOR_SEPARATOR

_ICON_GAP: Final[int] = 2
_SEPARATOR_GAP: Final[int] = 3


@dataclass(frozen=True, slots=True)
class StatusItem:
    """Short fact, e.g. the volume; the icon tells what it is about."""

    text: str
    icon: InlineIcon | None = None


@dataclass(frozen=True, slots=True)
class StatusLine(Element):
    """Facts separated by bars; the last one scrolls if the remaining width is too small."""

    items: tuple[StatusItem, ...]
    color: RgbColor = COLOR_MUTED

    @property
    def height(self) -> int:
        return Text("").height

    def create_painter(self) -> "StatusLinePainter":
        return StatusLinePainter()


class StatusLinePainter(ElementPainter[StatusLine]):
    def __init__(self) -> None:
        self._still_text = TextPainter()
        self._last_text = TextPainter()

    def paint(self, draw: ImageDraw, box: Rect, line: StatusLine, now: float) -> float | None:
        x0, y0, x1, y1 = box
        x = x0 + MARGIN_X
        last = len(line.items) - 1
        next_frame: float | None = None
        for index, item in enumerate(line.items):
            if index > 0:
                x = _paint_separator(draw, box, x)
            if item.icon is not None:
                symbol = Symbol(item.icon, line.color)
                paint_symbol(draw, symbol, x, y0, y1)
                x += symbol.width + _ICON_GAP
            if x >= x1 - MARGIN_X:
                break
            text_box = (x - MARGIN_X, y0, x1, y1)
            if index == last:
                text = Text(item.text, color=line.color, overflow=Overflow.SCROLL)
                next_frame = self._last_text.paint(draw, text_box, text, now)
            else:
                text = Text(item.text, color=line.color)
                self._still_text.paint(draw, text_box, text, now)
                x += text.width
        return next_frame


def _paint_separator(draw: ImageDraw, box: Rect, x: int) -> int:
    """Draw a bar and return where the next item starts."""
    x += _SEPARATOR_GAP
    draw.line((x, box[1] + 2, x, box[3] - 2), fill=COLOR_SEPARATOR)
    return x + 1 + _SEPARATOR_GAP
