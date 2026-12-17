from typing import Final

import pytest
from PIL import Image, ImageDraw

from pi_device.color import RgbColor
from pi_device.ui.icons import ICON_SIZE, Icon, letter_icon, load_icon
from pi_device.ui.layout import Carousel, Column, Element, Rect, ScreenArea, Tile
from pi_device.ui.layout.carousel import SLIDE_S, shortest_step

BOX: Final[Rect] = (0, 13, 96, 51)
SLIDE_OVER_S: Final[float] = SLIDE_S + 0.001
COLORS: Final[tuple[RgbColor, ...]] = ((255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 0))


class Screen:
    def __init__(self) -> None:
        self._area = ScreenArea()
        self.redraw_at: float | None = None

    def paint(self, element: Element, now: float) -> bytes:
        image = Image.new("RGB", (96, 64))
        self.redraw_at = self._area.paint(ImageDraw.Draw(image), BOX, element, now)
        return image.tobytes()


def _menu(selected: int, count: int = 4) -> Carousel:
    tiles = tuple(Tile(str(index), COLORS[index % 4]) for index in range(count))
    return Carousel(tiles, selected)


def _at_rest(selected: int, count: int = 4) -> bytes:
    return Screen().paint(_menu(selected, count), now=0.0)


@pytest.mark.parametrize(
    ("current", "target", "count", "step"),
    [(0, 1, 4, 1), (1, 0, 4, -1), (3, 0, 4, 1), (0, 3, 4, -1), (5, 0, 6, 1), (2, 2, 4, 0)],
)
def test_shortest_step_goes_round_the_ends(
    current: int, target: int, count: int, step: int
) -> None:
    assert shortest_step(current, target, count) == step


def test_menu_appears_without_a_slide() -> None:
    screen = Screen()
    screen.paint(_menu(2), now=0.0)
    assert screen.redraw_at is None

    # Also when it is opened again with another app selected
    screen.paint(Column(()), now=1.0)
    assert screen.paint(_menu(0), now=2.0) == _at_rest(0)
    assert screen.redraw_at is None


def test_selection_slides_and_then_rests() -> None:
    screen = Screen()
    screen.paint(_menu(0), now=0.0)

    screen.paint(_menu(1), now=1.0)
    assert screen.redraw_at == 1.0
    halfway = screen.paint(_menu(1), now=1.0 + SLIDE_S / 2)
    assert halfway not in (_at_rest(0), _at_rest(1))
    assert screen.redraw_at is not None

    assert screen.paint(_menu(1), now=1.0 + SLIDE_OVER_S) == _at_rest(1)
    assert screen.redraw_at is None


def test_quick_turns_end_together_instead_of_queueing() -> None:
    screen = Screen()
    screen.paint(_menu(0, count=6), now=0.0)
    for turn in range(1, 4):
        screen.paint(_menu(turn, count=6), now=1.0 + turn * 0.03)
    last_turn_at = 1.0 + 3 * 0.03
    assert screen.paint(_menu(3, count=6), now=last_turn_at + SLIDE_OVER_S) == _at_rest(3, count=6)
    assert screen.redraw_at is None


def test_slide_continues_past_the_last_tile() -> None:
    def halfway(before: int, after: int) -> bytes:
        tiles = tuple(Tile("A", COLORS[0]) for _ in range(4))
        screen = Screen()
        screen.paint(Carousel(tiles, before), now=0.0)
        return screen.paint(Carousel(tiles, after), now=SLIDE_S / 2)

    # With identical tiles the movement 3 -> 0 must look like any other single step
    assert halfway(3, 0) == halfway(0, 1)
    assert halfway(0, 3) == halfway(1, 0)


@pytest.mark.parametrize("count", [1, 2, 3])
def test_short_menus_can_be_drawn(count: int) -> None:
    for selected in range(count):
        assert any(_at_rest(selected, count))


@pytest.mark.parametrize("icon", list(Icon))
def test_bundled_icons_fill_the_expected_size(icon: Icon) -> None:
    mask = load_icon(icon)
    assert (mask.mode, mask.size) == ("L", (ICON_SIZE, ICON_SIZE))
    assert mask.getextrema() == (0, 255)


def test_letter_replaces_missing_icon() -> None:
    assert letter_icon("A").tobytes() != letter_icon("B").tobytes()
    with_letter = Screen().paint(Carousel((Tile("N", COLORS[0]),), 0), now=0.0)
    with_icon = Screen().paint(Carousel((Tile("N", COLORS[0], Icon.HOME),), 0), now=0.0)
    assert with_letter != with_icon
