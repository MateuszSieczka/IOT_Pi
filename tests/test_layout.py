from dataclasses import dataclass
from itertools import pairwise
from typing import Final

import pytest
from PIL import Image, ImageDraw

from pi_device.ui.icons import InlineIcon
from pi_device.ui.layout import (
    Align,
    Column,
    Element,
    ElementPainter,
    ListBox,
    ListRow,
    Overflow,
    Rect,
    ScreenArea,
    StatusItem,
    StatusLine,
    Symbol,
    Text,
    TextStyle,
)
from pi_device.ui.layout.element import MARGIN_X
from pi_device.ui.layout.marquee import PAUSE_S, SPEED_PX_PER_S, MarqueeState, marquee_state

BOX: Final[Rect] = (0, 13, 96, 51)
LONG: Final[str] = "Wyjątkowo długi tytuł, który się nie mieści"
NEXT_PIXEL_S: Final[float] = 1 / SPEED_PX_PER_S
LONGER: Final[str] = LONG + " na tak małym ekranie"


class Screen:
    """Paints elements the way the renderer does and exposes the resulting pixels."""

    def __init__(self) -> None:
        self._area = ScreenArea()
        self.redraw_at: float | None = None

    def paint(self, element: Element, now: float) -> Image.Image:
        image = Image.new("RGB", (96, 64))
        self.redraw_at = self._area.paint(ImageDraw.Draw(image), BOX, element, now)
        return image


def _title(content: str, overflow: Overflow = Overflow.SCROLL) -> Column:
    return Column((Text(content, TextStyle.TITLE, overflow=overflow),))


def _line(image: Image.Image, top: int, height: int) -> bytes:
    return image.crop((0, top, 96, top + height)).tobytes()


def test_marquee_rests_then_second_copy_takes_the_place_of_the_first() -> None:
    text, line = 100, 90
    loop = text + line // 3
    loop_s = loop / SPEED_PX_PER_S

    def state(elapsed: float) -> MarqueeState:
        return marquee_state(text, line, elapsed)

    assert state(0.0) == MarqueeState((0, loop), still_for=PAUSE_S)
    assert state(PAUSE_S + 20 / SPEED_PX_PER_S).positions == (-20, loop - 20)
    assert state(PAUSE_S + loop_s - 1 / SPEED_PX_PER_S).positions == (1 - loop, 1)
    assert state(PAUSE_S + loop_s + 0.001).positions == (0, loop)


def test_marquee_gap_follows_line_width() -> None:
    narrow = marquee_state(200, 60, 0.0).positions[1]
    wide = marquee_state(200, 120, 0.0).positions[1]
    assert (narrow - 200, wide - 200) == (20, 40)


@pytest.mark.parametrize("fps", [20, 30, 50, 60, 144])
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
    assert intervals == pytest.approx([1 / SPEED_PX_PER_S] * len(intervals))


def test_text_that_fits_never_asks_for_another_frame() -> None:
    screen = Screen()
    first = screen.paint(_title("Cirrus"), now=0.0)
    assert screen.redraw_at is None
    assert screen.paint(_title("Cirrus"), now=10.0).tobytes() == first.tobytes()


def test_ellipsis_keeps_long_text_still() -> None:
    screen = Screen()
    first = screen.paint(_title(LONG, Overflow.ELLIPSIS), now=0.0)
    assert screen.redraw_at is None
    moved = screen.paint(_title(LONG, Overflow.ELLIPSIS), now=PAUSE_S + 1.0)
    assert moved.tobytes() == first.tobytes()


def test_long_text_rests_then_scrolls() -> None:
    screen = Screen()
    first = screen.paint(_title(LONG), now=100.0)
    assert screen.redraw_at == pytest.approx(100.0 + PAUSE_S)

    moved = screen.paint(_title(LONG), now=100.0 + PAUSE_S + 1.0)
    assert moved.tobytes() != first.tobytes()
    assert screen.redraw_at == pytest.approx(100.0 + PAUSE_S + 1.0 + NEXT_PIXEL_S)


@pytest.mark.parametrize("elapsed", [0.0, PAUSE_S + 0.7, PAUSE_S + 9.5, PAUSE_S + 11.0])
def test_scrolling_text_never_enters_margins(elapsed: float) -> None:
    screen = Screen()
    screen.paint(_title(LONG), now=0.0)
    image = screen.paint(_title(LONG), now=elapsed)
    for margin in ((0, 0, 3, 64), (93, 0, 96, 64)):
        assert image.crop(margin).getbbox() is None


def test_changed_text_restarts_scrolling() -> None:
    screen = Screen()
    screen.paint(_title(LONG), now=0.0)
    screen.paint(_title(LONG), now=PAUSE_S + 1.0)

    restarted = screen.paint(_title(LONGER), now=50.0)
    assert screen.redraw_at == pytest.approx(50.0 + PAUSE_S)
    assert restarted.tobytes() == Screen().paint(_title(LONGER), now=0.0).tobytes()


def test_still_line_does_not_restart_scrolling() -> None:
    def player(details: str) -> Column:
        return Column((Text(LONG, overflow=Overflow.SCROLL), Text(details)))

    moves_at = PAUSE_S + 1.0
    screen = Screen()
    screen.paint(player("60%"), now=0.0)
    screen.paint(player("65%"), now=moves_at)
    assert screen.redraw_at == pytest.approx(moves_at + NEXT_PIXEL_S)


def test_lines_scroll_independently() -> None:
    def player(artist: str, track: str) -> Column:
        lines = (Text(artist, overflow=Overflow.SCROLL), Text(track, overflow=Overflow.SCROLL))
        return Column(lines)

    artist_top, track_top = 15, 26
    artist_moves_at = PAUSE_S + 1.0
    screen = Screen()
    start = screen.paint(player(LONG, LONGER), now=0.0)
    screen.paint(player(LONG, LONGER), now=artist_moves_at)

    # A new track starts from the beginning and the artist keeps moving
    new_track = screen.paint(player(LONG, LONGER + "!"), now=artist_moves_at)
    assert _line(new_track, artist_top, 9) != _line(start, artist_top, 9)
    assert _line(new_track, track_top, 9) == _line(start, track_top, 9)
    assert screen.redraw_at == pytest.approx(artist_moves_at + NEXT_PIXEL_S)


def test_shorter_line_starts_its_next_loop_without_waiting() -> None:
    layout = Column((Text(LONG, overflow=Overflow.SCROLL), Text(LONGER, overflow=Overflow.SCROLL)))
    screen = Screen()
    frames = [screen.paint(layout, now=index * 0.05) for index in range(1200)]
    shorter = [_line(frame, 15, 9) for frame in frames]
    longer = [_line(frame, 26, 9) for frame in frames]
    assert any(
        short == shorter[0] and long != longer[0]
        for short, long in zip(shorter, longer, strict=True)
    )


def test_only_selected_row_scrolls() -> None:
    layout = ListBox("Devices", rows=(ListRow(LONG), ListRow(LONG)), selected_index=0)
    screen = Screen()
    still = screen.paint(layout, now=0.0)
    moved = screen.paint(layout, now=PAUSE_S + 1.0)
    # Descenders of the first row reach one pixel into the second one
    assert _line(moved, 23, 9) != _line(still, 23, 9)
    assert _line(moved, 33, 8) == _line(still, 33, 8)


@pytest.mark.parametrize(
    ("selected", "bottom", "visible"),
    [
        (0, 51, "ABC"),
        (1, 51, "ABC"),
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


@pytest.mark.parametrize("selected", [0, 1])
def test_row_text_does_not_reach_the_symbol(selected: int) -> None:
    symbol = Symbol(InlineIcon.HOLD, (255, 0, 0))
    symbol_x = BOX[2] - MARGIN_X - symbol.width

    def right_edge(text: str, now: float) -> bytes:
        rows = (ListRow(text, symbol=symbol), ListRow(text, symbol=symbol))
        screen = Screen()
        screen.paint(ListBox("List", rows, selected), now=0.0)
        frame = screen.paint(ListBox("List", rows, selected), now=now)
        return frame.crop((symbol_x, 23, 96, 41)).tobytes()

    # Neither when it is cut nor when it moves
    assert right_edge(LONG, 0.0) == right_edge("A", 0.0) == right_edge(LONG, PAUSE_S + 2.0)


def test_moving_selection_restarts_scrolling_even_for_equal_names() -> None:
    def devices(selected: int) -> ListBox:
        return ListBox("Devices", (ListRow(LONG), ListRow(LONG)), selected)

    screen = Screen()
    screen.paint(devices(0), now=0.0)
    screen.paint(devices(1), now=10.0)
    assert screen.redraw_at == pytest.approx(10.0 + PAUSE_S)


def test_status_line_scrolls_only_the_last_item() -> None:
    def paint(*names: str, now: float) -> Image.Image:
        return screen.paint(StatusLine(tuple(StatusItem(name) for name in names)), now)

    screen = Screen()
    still, moved = paint("60%", LONG, now=0.0), paint("60%", LONG, now=PAUSE_S + 1.0)
    last_item_x = Text("60%").width
    fixed_part = (0, 0, last_item_x, 64)
    assert moved.crop(fixed_part).tobytes() == still.crop(fixed_part).tobytes()
    assert moved.tobytes() != still.tobytes()

    paint("60%", "PC", now=0.0)
    assert screen.redraw_at is None


def test_status_line_survives_more_items_than_fit() -> None:
    items = tuple(StatusItem(LONG, InlineIcon.VOLUME) for _ in range(3))
    screen = Screen()
    screen.paint(StatusLine(items), now=0.0)
    assert screen.redraw_at is None


@dataclass(frozen=True, slots=True)
class Block(Element):
    """Element unknown to the layout package: a filled area that asks for frames."""

    fixed_height: int | None
    next_frame_in: float | None = None

    @property
    def height(self) -> int | None:
        return self.fixed_height

    def create_painter(self) -> "BlockPainter":
        return BlockPainter()


class BlockPainter(ElementPainter[Block]):
    """Gets darker with every frame, which shows whether the painter was kept."""

    def __init__(self) -> None:
        self._frames = 0

    def paint(
        self, draw: ImageDraw.ImageDraw, box: Rect, element: Block, now: float
    ) -> float | None:
        x0, y0, x1, y1 = box
        draw.rectangle((x0, y0, x1 - 1, y1 - 1), fill=(255 - self._frames, 0, 0))
        self._frames += 1
        return now + element.next_frame_in if element.next_frame_in is not None else None


def _block_rows(image: Image.Image) -> list[int]:
    # A column where only blocks reach: texts in these tests are short
    x = BOX[2] - MARGIN_X - 1
    return [y for y in range(image.height) if image.getpixel((x, y)) != (0, 0, 0)]


def test_column_stacks_any_elements_and_shares_free_space() -> None:
    column = Column(
        (Block(None), Text("label"), Block(None), Block(5)), top=2, gap=1, bottom=3
    )
    # 38 px of body - 2 top - 3 bottom - 3 gaps - 11 text - 5 fixed leaves 7 px for each block
    first, second, third = range(15, 22), range(35, 42), range(43, 48)
    assert _block_rows(Screen().paint(column, now=0.0)) == [*first, *second, *third]


def test_column_asks_for_the_earliest_frame_of_its_children() -> None:
    screen = Screen()
    screen.paint(Column((Block(5, next_frame_in=3.0), Block(5, next_frame_in=0.5), Block(5))), 10.0)
    assert screen.redraw_at == 10.5
    screen.paint(Column((Block(5),)), 11.0)
    assert screen.redraw_at is None


def test_element_keeps_its_painter_until_another_kind_takes_its_place() -> None:
    def shade(screen: Screen, column: Column) -> object:
        return screen.paint(column, now=0.0).getpixel((MARGIN_X, 15))

    screen = Screen()
    assert shade(screen, Column((Block(5),))) == (255, 0, 0)
    assert shade(screen, Column((Block(9), Text("added below")))) == (254, 0, 0)
    screen.paint(Column((Text("instead"),)), now=0.0)
    assert shade(screen, Column((Block(5),))) == (255, 0, 0)


def test_text_alignment() -> None:
    def ink(align: Align) -> tuple[int, int]:
        image = Screen().paint(Column((Text("II", align=align),)), now=0.0)
        left, _top, right, _bottom = image.getbbox() or (0, 0, 0, 0)
        return left, 96 - right

    left, center, right = ink(Align.LEFT), ink(Align.CENTER), ink(Align.RIGHT)
    assert left[0] < center[0] < right[0]
    assert abs(center[0] - center[1]) <= 2
    assert right[1] <= 4
