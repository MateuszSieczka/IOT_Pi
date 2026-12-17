"""Generate the multi-resolution Gizmo Windows application icon (packaging/assets/gizmo.ico)."""

from __future__ import annotations

from pathlib import Path
from typing import Final

from PIL import Image, ImageDraw

REPO_ROOT: Final[Path] = Path(__file__).resolve().parent.parent
OUTPUT_ICO: Final[Path] = REPO_ROOT / "packaging" / "assets" / "gizmo.ico"
ICON_SIZES: Final[list[tuple[int, int]]] = [
    (size, size) for size in (16, 24, 32, 48, 64, 128, 256)
]


def render_icon(size: int = 512) -> Image.Image:
    """Render a supersampled Gizmo emblem matching the system tray icon."""
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)

    pad = size // 16
    draw.rounded_rectangle(
        (pad, pad, size - pad, size - pad),
        radius=size // 5,
        fill=(24, 28, 36, 255),
    )

    ring_pad = int(size * 0.17)
    ring_width = max(4, int(size * 0.095))
    emerald = (46, 204, 113, 255)
    draw.ellipse(
        (ring_pad, ring_pad, size - ring_pad, size - ring_pad),
        outline=emerald,
        width=ring_width,
    )

    dot_pad = int(size * 0.36)
    draw.ellipse((dot_pad, dot_pad, size - dot_pad, size - dot_pad), fill=emerald)
    return canvas


def main() -> None:
    OUTPUT_ICO.parent.mkdir(parents=True, exist_ok=True)
    master = render_icon(512)
    master.save(OUTPUT_ICO, format="ICO", sizes=ICON_SIZES)
    print(f"Wrote {OUTPUT_ICO}")


if __name__ == "__main__":
    main()
