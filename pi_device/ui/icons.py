from enum import StrEnum
from functools import cache
from pathlib import Path
from typing import Final

from PIL import Image, ImageDraw

from pi_device.ui.fonts import load_font

ICONS_DIR: Final[Path] = Path(__file__).resolve().parent.parent / "assets" / "icons"
ICON_SIZE: Final[int] = 24


class Icon(StrEnum):
    """Icons bundled in pi_device/assets/icons (values are file names).

    Files are ICON_SIZE pixels square and grayscale: white is painted in the app's color.
    """

    MONITOR = "monitor.png"
    HOME = "home.png"
    SPOTIFY = "spotify.png"
    TIMER = "timer.png"


@cache
def load_icon(icon: Icon) -> Image.Image:
    """Return the icon as a grayscale mask."""
    with Image.open(ICONS_DIR / icon.value) as image:
        return image.convert("L")


@cache
def letter_icon(letter: str) -> Image.Image:
    """Return a mask for an app without an icon: a rounded tile with the letter cut out."""
    mask = Image.new("L", (ICON_SIZE, ICON_SIZE))
    draw = ImageDraw.Draw(mask)
    draw.rounded_rectangle((1, 1, ICON_SIZE - 2, ICON_SIZE - 2), radius=5, fill=255)
    center = ICON_SIZE / 2
    draw.text((center, center), letter, font=load_font(16), fill=0, anchor="mm")
    return mask
