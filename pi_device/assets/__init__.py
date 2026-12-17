"""Files bundled with the Pi app; the only place that knows where they are."""

from pathlib import Path
from typing import Final

_ASSETS_DIR: Final[Path] = Path(__file__).resolve().parent

FONTS_DIR: Final[Path] = _ASSETS_DIR / "fonts"
ICONS_DIR: Final[Path] = _ASSETS_DIR / "icons"
