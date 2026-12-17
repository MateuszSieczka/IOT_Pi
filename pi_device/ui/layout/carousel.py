from dataclasses import dataclass
from typing import Final

from PIL import Image
from PIL.ImageDraw import ImageDraw

from pi_device.color import RgbColor
from pi_device.ui.icons import ICON_SIZE, Icon, letter_icon, load_icon
from pi_device.ui.layout.element import Element, ElementPainter, Rect

SLIDE_S: Final[float] = 0.2

# Distance between tiles relative to the body width: both neighbours stay fully visible.
_SPACING_RATIO: Final[float] = 3 / 8
# Size and brightness of neighbours relative to the selected tile.
_SIDE_SCALE: Final[float] = 0.6
_SIDE_OPACITY: Final[float] = 0.35


@dataclass(frozen=True, slots=True)
class Tile:
    """Icon in a color; the letter replaces a missing icon."""

    letter: str
    color: RgbColor
    icon: Icon | None = None


@dataclass(frozen=True, slots=True)
class Carousel(Element):
    """Endless row of tiles with the selected one in the middle."""

    tiles: tuple[Tile, ...]
    selected_index: int

    def create_painter(self) -> "CarouselPainter":
        return CarouselPainter()


def shortest_step(current: int, target: int, count: int) -> int:
    """Return the signed number of tiles from current to target, going round the shorter way."""
    step = (target - current) % count
    return step if step <= count / 2 else step - count


@dataclass(frozen=True, slots=True)
class _Slide:
    """Movement between tiles; positions keep growing past the last tile instead of wrapping."""

    start: float
    target: int
    since: float

    def is_moving(self, now: float) -> bool:
        return self.start != self.target and now - self.since < SLIDE_S

    def position(self, now: float) -> float:
        if not self.is_moving(now):
            return self.target
        remaining = 1 - (now - self.since) / SLIDE_S
        return self.target + (self.start - self.target) * remaining**3  # slows down at the end


class CarouselPainter(ElementPainter[Carousel]):
    """Draws tiles and slides them to a newly selected one.

    A selection changed during a slide redirects it from where the tiles are, so turning the
    encoder quickly never queues up animations.
    """

    def __init__(self) -> None:
        self._slide: _Slide | None = None

    def paint(self, draw: ImageDraw, box: Rect, carousel: Carousel, now: float) -> float | None:
        tiles = carousel.tiles
        slide = self._redirect(carousel.selected_index, len(tiles), now)
        self._slide = slide

        position = slide.position(now)
        nearest = round(position)
        # A single tile has no neighbours; otherwise one more than visible slides in.
        reach = 2 if len(tiles) > 1 else 0
        for slot in range(nearest - reach, nearest + reach + 1):
            _draw_tile(draw, box, tiles[slot % len(tiles)], distance=slot - position)
        return now if slide.is_moving(now) else None

    def _redirect(self, selected: int, count: int, now: float) -> _Slide:
        if self._slide is None:
            return _Slide(start=selected, target=selected, since=now)
        step = shortest_step(self._slide.target, selected, count)
        if step == 0:
            return self._slide
        return _Slide(self._slide.position(now), self._slide.target + step, since=now)


def _draw_tile(draw: ImageDraw, box: Rect, tile: Tile, distance: float) -> None:
    x0, y0, x1, y1 = box
    nearness = max(0.0, 1 - abs(distance))
    size = round(ICON_SIZE * (_SIDE_SCALE + (1 - _SIDE_SCALE) * nearness))
    opacity = _SIDE_OPACITY + (1 - _SIDE_OPACITY) * nearness

    center_x = (x0 + x1) / 2 + distance * (x1 - x0) * _SPACING_RATIO
    center_y = (y0 + y1) / 2
    icon = load_icon(tile.icon) if tile.icon is not None else letter_icon(tile.letter)
    mask = icon.resize((size, size), Image.Resampling.LANCZOS).point(lambda v: round(v * opacity))
    draw.bitmap((round(center_x - size / 2), round(center_y - size / 2)), mask, fill=tile.color)
