import math
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Final, Self

from PIL import Image, ImageDraw
from PIL.ImageFont import FreeTypeFont

from pi_device.color import RgbColor
from pi_device.ui.fonts import FontFamily, load_font
from pi_device.ui.layout.element import Element, ElementPainter, Rect
from pi_device.ui.layout.marquee import marquee_state
from pi_device.ui.theme import COLOR_TEXT


class TextStyle(StrEnum):
    TINY = "tiny"
    SMALL = "small"
    TITLE = "title"
    LARGE = "large"
    BADGE = "badge"


class Align(StrEnum):
    LEFT = "left"
    CENTER = "center"
    RIGHT = "right"


class Overflow(StrEnum):
    """What happens to text that is wider than its place."""

    ELLIPSIS = "ellipsis"
    CLIP = "clip"
    SCROLL = "scroll"


@dataclass(frozen=True, slots=True)
class _StyleMetrics:
    font: FreeTypeFont
    line_height: int


_STYLES: Final[Mapping[TextStyle, _StyleMetrics]] = {
    TextStyle.TINY: _StyleMetrics(load_font(8), line_height=10),
    TextStyle.SMALL: _StyleMetrics(load_font(9), line_height=11),
    TextStyle.TITLE: _StyleMetrics(load_font(11), line_height=14),
    TextStyle.LARGE: _StyleMetrics(load_font(12), line_height=14),
    # Badges are symbols such as a note, which only DejaVu contains.
    TextStyle.BADGE: _StyleMetrics(load_font(8, FontFamily.DEJAVU_SANS_CONDENSED), line_height=10),
}


@dataclass(frozen=True, slots=True)
class Text(Element):
    """Single line of text."""

    content: str
    style: TextStyle = TextStyle.SMALL
    color: RgbColor = COLOR_TEXT
    overflow: Overflow = Overflow.ELLIPSIS
    align: Align = Align.LEFT

    @property
    def height(self) -> int:
        return _STYLES[self.style].line_height

    @property
    def width(self) -> int:
        return math.ceil(_STYLES[self.style].font.getlength(self.content))

    def create_painter(self) -> ElementPainter[Self]:
        return TextPainter()


class TextPainter(ElementPainter[Text]):
    """Draws text from edge to edge of its box; scrolling starts over with a new content."""

    def __init__(self) -> None:
        self._scrolled_content: str | None = None
        self._scrolled_since = 0.0

    def paint(self, draw: ImageDraw.ImageDraw, box: Rect, text: Text, now: float) -> float | None:
        left, top, right, _bottom = box
        if text.overflow == Overflow.SCROLL and text.width > right - left:
            return self._paint_scrolling(draw, box, text, now)

        self._scrolled_content = None
        font = _STYLES[text.style].font
        ending = "" if text.overflow == Overflow.CLIP else ".."
        content = _shorten(text.content, font, right - left, ending)
        free_width = right - left - math.ceil(font.getlength(content))
        x = left + _alignment_offset(text.align, free_width)
        draw.text((x, top), content, font=font, fill=text.color)
        return None

    def _paint_scrolling(
        self, draw: ImageDraw.ImageDraw, visible: Rect, text: Text, now: float
    ) -> float:
        if text.content != self._scrolled_content:
            self._scrolled_content = text.content
            self._scrolled_since = now

        left, top, right, _bottom = visible
        marquee = marquee_state(text.width, right - left, now - self._scrolled_since)
        # Draw through a mask, so the moving text is cut off exactly at the margins.
        font = _STYLES[text.style].font
        mask = Image.new("L", (right - left, sum(font.getmetrics())))
        mask_draw = ImageDraw.Draw(mask)
        for x in marquee.positions:
            mask_draw.text((x, 0), text.content, font=font, fill=255)
        draw.bitmap((left, top), mask, fill=text.color)
        return now + marquee.still_for


def _alignment_offset(align: Align, free_width: int) -> int:
    match align:
        case Align.LEFT:
            return 0
        case Align.CENTER:
            return free_width // 2
        case Align.RIGHT:
            return free_width


def _shorten(text: str, font: FreeTypeFont, max_width: int, ending: str) -> str:
    if font.getlength(text) <= max_width:
        return text
    while text and font.getlength(text + ending) > max_width:
        text = text[:-1]
    return text + ending
