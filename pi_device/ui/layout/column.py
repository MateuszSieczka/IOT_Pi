from dataclasses import dataclass
from typing import Self

from PIL.ImageDraw import ImageDraw

from pi_device.color import RgbColor
from pi_device.ui.layout.element import (
    MARGIN_X,
    Element,
    ElementPainter,
    Rect,
    ScreenArea,
    earliest,
)
from pi_device.ui.layout.text import Text, TextStyle
from pi_device.ui.theme import COLOR_MUTED, COLOR_TEXT


@dataclass(frozen=True, slots=True)
class Column(Element):
    """Elements stacked from the top; those without their own height share the free space."""

    children: tuple[Element, ...]
    top: int = 2
    gap: int = 0
    bottom: int = 0
    margin: int = MARGIN_X

    def create_painter(self) -> ElementPainter[Self]:
        return ColumnPainter()


class ColumnPainter(ElementPainter[Column]):
    def __init__(self) -> None:
        self._areas: list[ScreenArea] = []

    def paint(self, draw: ImageDraw, box: Rect, column: Column, now: float) -> float | None:
        children = column.children
        del self._areas[len(children) :]
        while len(self._areas) < len(children):
            self._areas.append(ScreenArea())

        x0, y, x1, _y1 = box
        y += column.top
        free_height = _share_free_space(column, box)
        frames: list[float | None] = []
        for area, child in zip(self._areas, children, strict=True):
            height = child.height if child.height is not None else free_height
            child_box = (x0 + column.margin, y, x1 - column.margin, y + height)
            frames.append(area.paint(draw, child_box, child, now))
            y += height + column.gap
        return earliest(frames)


def _share_free_space(column: Column, box: Rect) -> int:
    """Return the height of each child that does not have its own."""
    heights = [child.height for child in column.children]
    flexible = heights.count(None)
    if flexible == 0:
        return 0
    spacing = column.top + column.bottom + column.gap * (len(heights) - 1)
    taken = sum(height for height in heights if height is not None)
    return max(0, box[3] - box[1] - spacing - taken) // flexible


def message(title: str, subtitle: str, color: RgbColor = COLOR_TEXT) -> Column:
    """Return a short notice, e.g. an offline or setup state."""
    lines = (
        Text(title, TextStyle.TITLE, color),
        Text(subtitle, TextStyle.SMALL, COLOR_MUTED),
    )
    return Column(lines, top=5, gap=2)
