"""OLED colors shared by the system UI and Mini-OS apps."""

from typing import Final

from pi_device.color import RgbColor

BG_MAIN: Final[RgbColor] = (10, 12, 18)
BG_BAR: Final[RgbColor] = (20, 26, 38)
BG_TOAST: Final[RgbColor] = (18, 22, 30)
BORDER: Final[RgbColor] = (45, 56, 76)
COLOR_GREEN: Final[RgbColor] = (46, 213, 115)
COLOR_RED: Final[RgbColor] = (255, 95, 95)
# The only color of a missing connection, for the status icon and for texts.
COLOR_OFFLINE: Final[RgbColor] = (245, 175, 65)
COLOR_TEXT: Final[RgbColor] = (235, 240, 248)
COLOR_MUTED: Final[RgbColor] = (145, 160, 180)
COLOR_SEPARATOR: Final[RgbColor] = (85, 98, 120)
COLOR_HIGHLIGHT: Final[RgbColor] = (38, 86, 150)
