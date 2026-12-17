from enum import StrEnum
from functools import cache
from typing import Final

from PIL import Image

from pi_device.assets import ICONS_DIR

ICON_SIZE: Final[int] = 24


class Icon(StrEnum):
    """App icons bundled in pi_device/assets/icons (values are file names).

    Files are ICON_SIZE pixels square and grayscale: white is painted in the app's color.
    """

    MONITOR = "monitor.png"
    HOME = "home.png"
    SPOTIFY = "spotify.png"
    TIMER = "timer.png"


class InlineIcon(StrEnum):
    """Icons from the same directory, as small as the text they stand next to."""

    MONITOR = "monitor_small.png"
    HOME = "home_small.png"
    SPOTIFY = "spotify_small.png"
    TIMER = "timer_small.png"
    VOLUME = "volume.png"
    PRESS = "press.png"
    DOUBLE_PRESS = "double_press.png"
    HOLD = "hold.png"
    TURN = "turn.png"
    TURN_LEFT = "turn_left.png"
    TURN_RIGHT = "turn_right.png"


@cache
def load_icon(icon: Icon | InlineIcon) -> Image.Image:
    """Return the icon as a grayscale mask."""
    with Image.open(ICONS_DIR / icon.value) as image:
        return image.convert("L")
