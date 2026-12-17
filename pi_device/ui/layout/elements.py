"""Building blocks an app uses to describe its screen; positions and animation are not its job."""

from dataclasses import dataclass
from enum import StrEnum
from typing import TypeAlias

from pi_device.color import RgbColor
from pi_device.ui.theme import COLOR_MUTED, COLOR_TEXT


class TextStyle(StrEnum):
    SMALL = "small"
    TITLE = "title"
    LARGE = "large"


class Overflow(StrEnum):
    """What happens to text that is wider than the screen."""

    ELLIPSIS = "ellipsis"
    SCROLL = "scroll"


@dataclass(frozen=True, slots=True)
class Text:
    content: str
    style: TextStyle = TextStyle.SMALL
    color: RgbColor = COLOR_TEXT
    overflow: Overflow = Overflow.ELLIPSIS


@dataclass(frozen=True, slots=True)
class Column:
    """Lines of text stacked from the top of the body."""

    lines: tuple[Text, ...]
    top: int = 2
    gap: int = 0


@dataclass(frozen=True, slots=True)
class ListRow:
    text: str
    color: RgbColor = COLOR_MUTED


@dataclass(frozen=True, slots=True)
class ListBox:
    """Titled list of any length; the screen shows as many rows around the selected one as fit."""

    title: str
    rows: tuple[ListRow, ...]
    selected_index: int


Layout: TypeAlias = Column | ListBox


def message(title: str, subtitle: str, color: RgbColor = COLOR_TEXT) -> Column:
    """Return a short notice, e.g. an offline or setup state."""
    lines = (
        Text(title, TextStyle.TITLE, color),
        Text(subtitle, TextStyle.SMALL, COLOR_MUTED),
    )
    return Column(lines, top=5, gap=2)
