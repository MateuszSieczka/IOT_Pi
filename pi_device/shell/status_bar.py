from dataclasses import dataclass
from typing import Final, Self

from PIL.ImageDraw import ImageDraw

from pi_device.apps.base import StatusBadge
from pi_device.ui.layout import (
    Element,
    ElementPainter,
    Label,
    LabelPainter,
    Overflow,
    Rect,
    Symbol,
    Text,
    TextPainter,
    TextStyle,
)
from pi_device.ui.theme import BG_BAR, BORDER

_LEFT: Final[int] = 2
_RIGHT: Final[int] = 3
_ICON_GAP: Final[int] = 3
_BADGE_GAP: Final[int] = 4
# Badges leave the space before this point to the text.
_BADGES_MIN_X: Final[int] = 40


@dataclass(frozen=True, slots=True)
class StatusBar(Element):
    """Top of the screen: icon and text of the active app, then badges of all apps."""

    icon: Symbol
    text: str
    badges: tuple[StatusBadge, ...]

    def create_painter(self) -> ElementPainter[Self]:
        return StatusBarPainter()


class StatusBarPainter(ElementPainter[StatusBar]):
    """Draws the bar over its bottom line; a text that does not fit before the badges scrolls."""

    def __init__(self) -> None:
        self._label = LabelPainter()
        self._badge = TextPainter()

    def paint(self, draw: ImageDraw, box: Rect, bar: StatusBar, now: float) -> float | None:
        x0, y0, x1, y1 = box
        line_y = y1 - 1
        draw.rectangle((x0, y0, x1 - 1, line_y - 1), fill=BG_BAR)
        draw.line((x0, line_y, x1 - 1, line_y), fill=BORDER)

        right = self._paint_badges(draw, (x0, y0, x1 - _RIGHT, line_y), bar.badges, now)
        text = Text(bar.text, TextStyle.TINY, overflow=Overflow.SCROLL)
        label = Label(bar.icon, text, gap=_ICON_GAP)
        return self._label.paint(draw, (x0 + _LEFT, y0, right, line_y), label, now)

    def _paint_badges(
        self, draw: ImageDraw, box: Rect, badges: tuple[StatusBadge, ...], now: float
    ) -> int:
        """Draw badges from the right edge and return where the free space ends."""
        _x0, y0, right, y1 = box
        for badge in reversed(badges):
            text = Text(badge.text, TextStyle.BADGE, badge.color)
            left = right - text.width
            if left < _BADGES_MIN_X:
                break
            y = y0 + (y1 - y0 - text.height) // 2
            self._badge.paint(draw, (left, y, right, y1), text, now)
            right = left - _BADGE_GAP
        return right
