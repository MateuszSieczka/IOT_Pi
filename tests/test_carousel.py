from typing import Final

import pytest
from fake_screen import Screen

from pi_device.color import RgbColor
from pi_device.ui.icons import Icon
from pi_device.ui.layout import Carousel, Text, Tile
from pi_device.ui.layout.carousel import SLIDE_S, shortest_step

SLIDE_OVER_S: Final[float] = SLIDE_S + 0.001
COLORS: Final[tuple[RgbColor, ...]] = ((255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 0))


def _menu(selected: int, colors: tuple[RgbColor, ...] = COLORS) -> Carousel:
    return Carousel(tuple(Tile(Icon.HOME, color) for color in colors), selected)


def _at_rest(selected: int) -> bytes:
    return Screen().paint(_menu(selected), now=0.0).tobytes()


@pytest.mark.parametrize(
    ("current", "target", "step"), [(0, 1, 1), (1, 0, -1), (3, 0, 1), (0, 3, -1), (2, 2, 0)]
)
def test_shortest_step_goes_round_the_ends(current: int, target: int, step: int) -> None:
    assert shortest_step(current, target, count=4) == step


def test_selection_slides_and_then_rests() -> None:
    screen = Screen()
    screen.paint(_menu(0), now=0.0)
    assert screen.redraw_at is None

    screen.paint(_menu(1), now=1.0)
    assert screen.redraw_at == 1.0
    halfway = screen.paint(_menu(1), now=1.0 + SLIDE_S / 2)
    assert halfway.tobytes() not in (_at_rest(0), _at_rest(1))

    assert screen.paint(_menu(1), now=1.0 + SLIDE_OVER_S).tobytes() == _at_rest(1)
    assert screen.redraw_at is None


def test_reopened_menu_does_not_slide() -> None:
    screen = Screen()
    screen.paint(_menu(2), now=0.0)
    screen.paint(Text("another app"), now=1.0)
    assert screen.paint(_menu(0), now=2.0).tobytes() == _at_rest(0)


def test_quick_turns_end_together_instead_of_queueing() -> None:
    screen = Screen()
    for turn in range(4):
        screen.paint(_menu(turn), now=turn * 0.03)
    assert screen.paint(_menu(3), now=3 * 0.03 + SLIDE_OVER_S).tobytes() == _at_rest(3)


def test_slide_continues_past_the_last_tile() -> None:
    def halfway(before: int, after: int) -> bytes:
        identical = COLORS[:1] * 4
        screen = Screen()
        screen.paint(_menu(before, identical), now=0.0)
        return screen.paint(_menu(after, identical), now=SLIDE_S / 2).tobytes()

    # With identical tiles the movement 3 -> 0 must look like any other single step
    assert halfway(3, 0) == halfway(0, 1)
    assert halfway(0, 3) == halfway(1, 0)
