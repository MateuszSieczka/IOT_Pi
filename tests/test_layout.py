from itertools import pairwise
from typing import Final

import pytest
from fake_screen import BODY, Screen
from PIL import Image, ImageDraw

from pi_device.ui.icons import InlineIcon
from pi_device.ui.layout import (
    Align,
    Column,
    ListBox,
    ListRow,
    Overflow,
    ScreenArea,
    StatusItem,
    StatusLine,
    Symbol,
    Text,
)
from pi_device.ui.layout.element import MARGIN_X
from pi_device.ui.layout.marquee import PAUSE_S, SPEED_PX_PER_S, MarqueeState, marquee_state
from pi_device.ui.theme import COLOR_HIGHLIGHT

LONG: Final[str] = "Wyjątkowo długi tytuł, który się nie mieści"
LONGER: Final[str] = LONG + " na tak małym ekranie"
NEXT_PIXEL_S: Final[float] = 1 / SPEED_PX_PER_S


def _line(image: Image.Image, top: int, height: int = 9) -> bytes:
    return image.crop((0, top, 96, top + height)).tobytes()


def test_marquee_rests_then_second_copy_takes_the_place_of_the_first() -> None:
    text, line = 100, 90
    loop = text + line // 3
    loop_s = loop / SPEED_PX_PER_S

    def state(elapsed: float) -> MarqueeState:
        return marquee_state(text, line, elapsed)

    assert state(0.0) == MarqueeState((0, loop), still_for=PAUSE_S)
    assert state(PAUSE_S + 20 * NEXT_PIXEL_S).positions == (-20, loop - 20)
    assert state(PAUSE_S + loop_s - NEXT_PIXEL_S).positions == (1 - loop, 1)
    assert state(PAUSE_S + loop_s + 0.001).positions == (0, loop)


@pytest.mark.parametrize("fps", [20, 144])
def test_marquee_moves_evenly_at_any_frame_rate(fps: int) -> None:
    # Draw like the device does: when a frame is due, but never sooner than the FPS cap allows
    now = PAUSE_S
    shown: list[tuple[float, int]] = []
    for _ in range(60):
        state = marquee_state(200, 90, now)
        shown.append((now, -state.positions[0]))
        now += max(state.still_for, 1 / fps)

    steps = list(pairwise(shown))
    assert {after[1] - before[1] for before, after in steps} == {1}
    intervals = [after[0] - before[0] for before, after in steps]
    assert intervals == pytest.approx([NEXT_PIXEL_S] * len(intervals))


@pytest.mark.parametrize(
    "text", [Text("Cirrus", overflow=Overflow.SCROLL), Text(LONG, overflow=Overflow.ELLIPSIS)]
)
def test_still_text_never_asks_for_another_frame(text: Text) -> None:
    screen = Screen()
    first = screen.paint(Column((text,)), now=0.0)
    assert screen.redraw_at is None
    assert screen.paint(Column((text,)), now=PAUSE_S + 1.0).tobytes() == first.tobytes()


def test_long_text_rests_then_scrolls_between_margins() -> None:
    title = Column((Text(LONG, overflow=Overflow.SCROLL),))
    screen = Screen()
    first = screen.paint(title, now=100.0)
    assert screen.redraw_at == pytest.approx(100.0 + PAUSE_S)

    moved = screen.paint(title, now=100.0 + PAUSE_S + 1.0)
    assert moved.tobytes() != first.tobytes()
    assert screen.redraw_at == pytest.approx(100.0 + PAUSE_S + 1.0 + NEXT_PIXEL_S)
    for margin in ((0, 0, MARGIN_X, 64), (96 - MARGIN_X, 0, 96, 64)):
        assert moved.crop(margin).getbbox() is None


def test_new_text_restarts_only_its_own_line() -> None:
    def player(artist: str, track: str) -> Column:
        lines = (Text(artist, overflow=Overflow.SCROLL), Text(track, overflow=Overflow.SCROLL))
        return Column(lines)

    artist_top, track_top = 15, 26
    moves_at = PAUSE_S + 1.0
    screen = Screen()
    start = screen.paint(player(LONG, LONGER), now=0.0)
    screen.paint(player(LONG, LONGER), now=moves_at)

    new_track = screen.paint(player(LONG, LONGER + "!"), now=moves_at)
    assert _line(new_track, artist_top) != _line(start, artist_top)
    assert _line(new_track, track_top) == _line(start, track_top)
    assert screen.redraw_at == pytest.approx(moves_at + NEXT_PIXEL_S)


def test_only_the_selected_row_scrolls_and_starts_from_the_beginning() -> None:
    def devices(selected: int) -> ListBox:
        return ListBox("Devices", (ListRow(LONG), ListRow(LONG)), selected)

    screen = Screen()
    still = screen.paint(devices(0), now=0.0)
    moved = screen.paint(devices(0), now=PAUSE_S + 1.0)
    # Descenders of the first row reach one pixel into the second one
    assert _line(moved, 23) != _line(still, 23)
    assert _line(moved, 33, 8) == _line(still, 33, 8)

    screen.paint(devices(1), now=10.0)
    assert screen.redraw_at == pytest.approx(10.0 + PAUSE_S)


@pytest.mark.parametrize(
    ("selected", "bottom", "visible"),
    [
        (0, 51, "ABC"),
        (2, 51, "BCD"),
        (4, 51, "CDE"),
        (2, 60, "ABCD"),  # a taller body shows more rows
        (2, 96, "ABCDE"),
    ],
)
def test_list_shows_rows_that_fit_around_selection(
    selected: int, bottom: int, visible: str
) -> None:
    def paint_rows(names: str, selected_name: str) -> bytes:
        rows = tuple(ListRow(name) for name in names)
        layout = ListBox("List", rows, selected_index=names.index(selected_name))
        image = Image.new("RGB", (96, 96))
        ScreenArea().paint(ImageDraw.Draw(image), (0, 13, 96, bottom), layout, now=0.0)
        return image.crop((0, 23, 96, 96)).tobytes()

    name = "ABCDE"[selected]
    assert paint_rows("ABCDE", name) == paint_rows(visible, name)


def test_row_text_does_not_reach_the_symbol() -> None:
    symbol = Symbol(InlineIcon.HOLD, (255, 0, 0))
    symbol_x = BODY[2] - MARGIN_X - symbol.width

    def right_edge(text: str, now: float) -> bytes:
        rows = ListBox("List", (ListRow(text, symbol=symbol), ListRow(text, symbol=symbol)), 1)
        screen = Screen()
        screen.paint(rows, now=0.0)
        return screen.paint(rows, now).crop((symbol_x, 23, 96, 41)).tobytes()

    # Neither when it is cut nor when it moves
    assert right_edge(LONG, 0.0) == right_edge("A", 0.0) == right_edge(LONG, PAUSE_S + 2.0)


def test_status_line_scrolls_only_the_last_item() -> None:
    line = StatusLine((StatusItem("60%", InlineIcon.VOLUME), StatusItem(LONG)))
    screen = Screen()
    still, moved = screen.paint(line, now=0.0), screen.paint(line, now=PAUSE_S + 1.0)
    fixed_part = (0, 0, Symbol(InlineIcon.VOLUME, line.color).width + Text("60%").width, 64)
    assert moved.crop(fixed_part).tobytes() == still.crop(fixed_part).tobytes()
    assert moved.tobytes() != still.tobytes()


def test_column_gives_free_space_to_the_element_without_its_own_height() -> None:
    rows = ListBox("", (ListRow("A"), ListRow("B")), selected_index=1)
    image = Screen().paint(Column((Text("label"), rows), top=2, gap=1, bottom=5), now=0.0)

    # 38 px of body - 2 top - 11 text - 1 gap - 5 bottom leaves 19 px: the header and one row
    highlight_x = BODY[2] - MARGIN_X - 3
    highlighted = [y for y in range(64) if image.getpixel((highlight_x, y)) == COLOR_HIGHLIGHT]
    assert highlighted == list(range(37, 46))


def test_text_alignment() -> None:
    def ink(align: Align) -> tuple[int, int]:
        image = Screen().paint(Column((Text("II", align=align),)), now=0.0)
        left, _top, right, _bottom = image.getbbox() or (0, 0, 0, 0)
        return left, 96 - right

    left, center, right = ink(Align.LEFT), ink(Align.CENTER), ink(Align.RIGHT)
    assert left[0] < center[0] < right[0]
    assert abs(center[0] - center[1]) <= 2
    assert right[1] <= 4
