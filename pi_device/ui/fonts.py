from enum import StrEnum
from pathlib import Path
from typing import Final

from PIL import ImageDraw, ImageFont

FONTS_DIR: Final[Path] = Path(__file__).resolve().parent.parent / "assets" / "fonts"


class FontFamily(StrEnum):
    """Typefaces bundled in pi_device/assets/fonts (values are file names)."""

    DEJAVU_SANS_CONDENSED = "DejaVuSansCondensed.ttf"
    ROBOTO_CONDENSED = "RobotoCondensed-Regular.ttf"


# The one place that selects the typeface of the whole OLED UI.
ACTIVE_FONT: Final[FontFamily] = FontFamily.DEJAVU_SANS_CONDENSED


def load_font(size: int, family: FontFamily = ACTIVE_FONT) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(FONTS_DIR / family.value, size)


def truncate_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    max_w: int,
) -> str:
    """Truncate text with a '..' suffix so it fits within max_w pixels."""
    if draw.textlength(text, font=font) <= max_w:
        return text
    while text and draw.textlength(text + "..", font=font) > max_w:
        text = text[:-1]
    return text + ".."
