from dataclasses import dataclass
from typing import Final, Self

from PIL.ImageDraw import ImageDraw

from pi_device.color import RgbColor
from pi_device.ui.layout.element import MARGIN_X, Element, ElementPainter, Rect
from pi_device.ui.layout.symbol import Symbol, paint_symbol
from pi_device.ui.layout.text import Align, Overflow, Text, TextPainter
from pi_device.ui.theme import COLOR_HIGHLIGHT, COLOR_MUTED, COLOR_TEXT

_HEADER_HEIGHT: Final[int] = 10
_ROW_HEIGHT: Final[int] = 9
_GAP: Final[int] = 3


@dataclass(frozen=True, slots=True)
class ListRow:
    """Row of a list; the symbol stands at the right edge."""

    text: str
    color: RgbColor = COLOR_MUTED
    symbol: Symbol | None = None


@dataclass(frozen=True, slots=True)
class ListBox(Element):
    """Titled list of any length; the screen shows as many rows around the selected one as fit."""

    title: str
    rows: tuple[ListRow, ...]
    selected_index: int

    def create_painter(self) -> ElementPainter[Self]:
        return ListBoxPainter()


class ListBoxPainter(ElementPainter[ListBox]):
    """Draws the header and visible rows; only the selected row scrolls."""

    def __init__(self) -> None:
        self._still_text = TextPainter()
        self._selected_text = TextPainter()
        self._selected_index: int | None = None

    def paint(self, draw: ImageDraw, box: Rect, list_box: ListBox, now: float) -> float | None:
        selected = list_box.selected_index
        if selected != self._selected_index:
            self._selected_index = selected
            self._selected_text = TextPainter()

        self._paint_header(draw, box, list_box, now)
        x0, y0, x1, y1 = box
        y = y0 + _HEADER_HEIGHT
        next_frame: float | None = None
        for index in _visible_rows(len(list_box.rows), selected, (y1 - y) // _ROW_HEIGHT):
            row = list_box.rows[index]
            # Glyphs have an empty pixel row above them, hence the shift by one.
            right = x1 - MARGIN_X
            if index == selected:
                draw.rectangle((x0 + 1, y, x1 - 2, y + _ROW_HEIGHT - 1), fill=COLOR_HIGHLIGHT)
            if row.symbol is not None:
                symbol_x = right - row.symbol.width
                paint_symbol(draw, row.symbol, symbol_x, y, y + _ROW_HEIGHT)
                right = symbol_x - _GAP
            text_box = (x0 + MARGIN_X, y - 1, right, y + _ROW_HEIGHT)
            if index == selected:
                text = Text(row.text, color=COLOR_TEXT, overflow=Overflow.SCROLL)
                next_frame = self._selected_text.paint(draw, text_box, text, now)
            else:
                self._still_text.paint(draw, text_box, Text(row.text, color=row.color), now)
            y += _ROW_HEIGHT
        return next_frame

    def _paint_header(self, draw: ImageDraw, box: Rect, list_box: ListBox, now: float) -> None:
        left, top, right, bottom = box[0] + MARGIN_X, box[1] - 1, box[2] - MARGIN_X, box[3]
        counter = f"{list_box.selected_index + 1}/{len(list_box.rows)}"
        position = Text(counter, color=COLOR_MUTED, align=Align.RIGHT)
        self._still_text.paint(draw, (left, top, right, bottom), position, now)
        title_box = (left, top, right - position.width - _GAP, bottom)
        self._still_text.paint(draw, title_box, Text(list_box.title), now)


def _visible_rows(count: int, selected: int, capacity: int) -> range:
    """Return the rows to show, keeping the selected one in the middle where possible."""
    first = max(0, min(selected - capacity // 2, count - capacity))
    return range(first, min(first + capacity, count))
