from dataclasses import dataclass
from typing import Final

from PIL.ImageDraw import ImageDraw

from pi_device.apps.base import Hints
from pi_device.ui.layout import (
    Element,
    ElementPainter,
    Label,
    LabelPainter,
    Overflow,
    Rect,
    Symbol,
    Text,
    TextStyle,
)
from pi_device.ui.theme import BG_BAR, BORDER, COLOR_GREEN, COLOR_RED

# First and last pixel columns of both hints; the red one is often longer.
_GREEN_COLUMNS: Final[tuple[int, int]] = (3, 46)
_RED_COLUMNS: Final[tuple[int, int]] = (50, 95)


@dataclass(frozen=True, slots=True)
class HintBar(Element):
    """Bottom of the screen: what both buttons do."""

    hints: Hints

    def create_painter(self) -> "HintBarPainter":
        return HintBarPainter()


class HintBarPainter(ElementPainter[HintBar]):
    def __init__(self) -> None:
        self._label = LabelPainter()

    def paint(self, draw: ImageDraw, box: Rect, bar: HintBar, now: float) -> float | None:
        x0, y0, x1, y1 = box
        draw.line((x0, y0, x1 - 1, y0), fill=BORDER)
        draw.rectangle((x0, y0 + 1, x1 - 1, y1 - 1), fill=BG_BAR)
        for color, hint, (left, right) in (
            (COLOR_GREEN, bar.hints.green, _GREEN_COLUMNS),
            (COLOR_RED, bar.hints.red, _RED_COLUMNS),
        ):
            if hint is not None and hint.text:
                label = Label(
                    Symbol(hint.icon, color),
                    Text(hint.text, TextStyle.TINY, overflow=Overflow.CLIP),
                )
                self._label.paint(draw, (left, y0 + 1, right, y1), label, now)
        return None
