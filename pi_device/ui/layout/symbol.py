from dataclasses import dataclass

from PIL.ImageDraw import ImageDraw

from pi_device.color import RgbColor
from pi_device.ui.icons import InlineIcon, load_icon


@dataclass(frozen=True, slots=True)
class Symbol:
    """Small icon in a color, standing in a line of text."""

    icon: InlineIcon
    color: RgbColor

    @property
    def width(self) -> int:
        return load_icon(self.icon).width

    @property
    def height(self) -> int:
        return load_icon(self.icon).height


def paint_symbol(draw: ImageDraw, symbol: Symbol, x: int, top: int, bottom: int) -> None:
    """Draw the symbol at x, halfway between the top and bottom of the line."""
    mask = load_icon(symbol.icon)
    draw.bitmap((x, top + (bottom - top - mask.height) // 2), mask, fill=symbol.color)
