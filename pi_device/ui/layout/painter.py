import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final, TypeAlias

from PIL import Image, ImageDraw
from PIL.ImageFont import FreeTypeFont

from pi_device.ui.fonts import load_font
from pi_device.ui.layout.elements import Column, Layout, ListBox, Overflow, Text, TextStyle
from pi_device.ui.layout.marquee import MarqueeState, marquee_state
from pi_device.ui.theme import COLOR_HIGHLIGHT, COLOR_MUTED, COLOR_TEXT

Rect: TypeAlias = tuple[int, int, int, int]

_MARGIN_X: Final[int] = 3
_LIST_HEADER_HEIGHT: Final[int] = 10
_LIST_ROW_HEIGHT: Final[int] = 9


@dataclass(frozen=True, slots=True)
class _StyleMetrics:
    font: FreeTypeFont
    line_height: int


_STYLES: Final[Mapping[TextStyle, _StyleMetrics]] = {
    TextStyle.SMALL: _StyleMetrics(load_font(9), line_height=11),
    TextStyle.TITLE: _StyleMetrics(load_font(11), line_height=14),
    TextStyle.LARGE: _StyleMetrics(load_font(12), line_height=14),
}


@dataclass(frozen=True, slots=True)
class _PlacedText:
    text: Text
    x: int
    y: int
    max_width: int
    highlight: Rect | None = None

    @property
    def font(self) -> FreeTypeFont:
        return _STYLES[self.text.style].font

    @property
    def width(self) -> int:
        return math.ceil(self.font.getlength(self.text.content))

    @property
    def scrolls(self) -> bool:
        return self.text.overflow == Overflow.SCROLL and self.width > self.max_width


@dataclass(frozen=True, slots=True)
class _ScrollingLine:
    content: str
    since: float


class BodyPainter:
    """Draws screen descriptions and remembers how long each scrolling line has been shown.

    Lines scroll independently of each other; a line starts over only when its text changes.
    """

    def __init__(self) -> None:
        self._scrolling: dict[int, _ScrollingLine] = {}

    def paint(
        self, draw: ImageDraw.ImageDraw, box: Rect, layout: Layout, now: float
    ) -> float | None:
        """Draw the layout; return when it needs the next frame, or None for a still screen."""
        match layout:
            case Column():
                placed = _place_column(layout, box)
            case ListBox():
                placed = _place_list(layout, box)

        self._scrolling = {
            index: self._continue_or_start(index, item.text.content, now)
            for index, item in enumerate(placed)
            if item.scrolls
        }
        next_moves: list[float] = []
        for index, item in enumerate(placed):
            if item.highlight is not None:
                draw.rectangle(item.highlight, fill=COLOR_HIGHLIGHT)
            if index in self._scrolling:
                shown_for = now - self._scrolling[index].since
                marquee = marquee_state(item.width, item.max_width, shown_for)
                _draw_scrolling(draw, item, marquee)
                next_moves.append(now + marquee.still_for)
            else:
                _draw_still(draw, item)
        return min(next_moves, default=None)

    def _continue_or_start(self, index: int, content: str, now: float) -> _ScrollingLine:
        line = self._scrolling.get(index)
        if line is not None and line.content == content:
            return line
        return _ScrollingLine(content, since=now)


def _place_column(column: Column, box: Rect) -> list[_PlacedText]:
    x0, y0, x1, _y1 = box
    placed: list[_PlacedText] = []
    y = y0 + column.top
    for line in column.lines:
        placed.append(_PlacedText(line, x0 + _MARGIN_X, y, x1 - x0 - 2 * _MARGIN_X))
        y += _STYLES[line.style].line_height + column.gap
    return placed


def _place_list(list_box: ListBox, box: Rect) -> list[_PlacedText]:
    x0, y0, x1, y1 = box
    selected = list_box.selected_index
    position = Text(f"{selected + 1}/{len(list_box.rows)}", color=COLOR_MUTED)
    position_width = round(_STYLES[position.style].font.getlength(position.content))
    position_x = x1 - _MARGIN_X - position_width
    title_width = position_x - x0 - 2 * _MARGIN_X

    # Glyphs have an empty pixel row above them, hence the shift by one.
    placed = [
        _PlacedText(Text(list_box.title), x0 + _MARGIN_X, y0 - 1, title_width),
        _PlacedText(position, position_x, y0 - 1, position_width),
    ]
    y = y0 + _LIST_HEADER_HEIGHT
    capacity = (y1 - y) // _LIST_ROW_HEIGHT
    width = x1 - x0 - 2 * _MARGIN_X
    for index in _visible_rows(len(list_box.rows), selected, capacity):
        row = list_box.rows[index]
        if index == selected:
            text = Text(row.text, color=COLOR_TEXT, overflow=Overflow.SCROLL)
            highlight = (x0 + 1, y, x1 - 2, y + _LIST_ROW_HEIGHT - 1)
            placed.append(_PlacedText(text, x0 + _MARGIN_X, y - 1, width, highlight))
        else:
            text = Text(row.text, color=row.color)
            placed.append(_PlacedText(text, x0 + _MARGIN_X, y - 1, width))
        y += _LIST_ROW_HEIGHT
    return placed


def _visible_rows(count: int, selected: int, capacity: int) -> range:
    """Return the rows to show, keeping the selected one in the middle where possible."""
    first = max(0, min(selected - capacity // 2, count - capacity))
    return range(first, min(first + capacity, count))


def _draw_still(draw: ImageDraw.ImageDraw, item: _PlacedText) -> None:
    content = _ellipsize(item.text.content, item.font, item.max_width)
    draw.text((item.x, item.y), content, font=item.font, fill=item.text.color)


def _draw_scrolling(draw: ImageDraw.ImageDraw, item: _PlacedText, marquee: MarqueeState) -> None:
    # Draw through a mask, so the moving text is cut off exactly at the margins.
    mask = Image.new("L", (item.max_width, sum(item.font.getmetrics())))
    mask_draw = ImageDraw.Draw(mask)
    for x in marquee.positions:
        mask_draw.text((x, 0), item.text.content, font=item.font, fill=255)
    draw.bitmap((item.x, item.y), mask, fill=item.text.color)


def _ellipsize(text: str, font: FreeTypeFont, max_width: int) -> str:
    if font.getlength(text) <= max_width:
        return text
    while text and font.getlength(text + "..") > max_width:
        text = text[:-1]
    return text + ".."
