"""Rasterize the SVG Gizmo emblems into Windows .ico and system tray PNG assets."""

import io
from pathlib import Path
from typing import Final

import resvg_py
from PIL import Image

REPO_ROOT: Final[Path] = Path(__file__).resolve().parent.parent
ASSETS_DIR: Final[Path] = REPO_ROOT / "packaging" / "assets"

ONLINE_SVG: Final[Path] = REPO_ROOT / "web_ui" / "public" / "favicon.svg"
OFFLINE_SVG: Final[Path] = ASSETS_DIR / "gizmo_offline.svg"

OUTPUT_ICO: Final[Path] = ASSETS_DIR / "gizmo.ico"
OUTPUT_TRAY_ONLINE: Final[Path] = ASSETS_DIR / "tray_online.png"
OUTPUT_TRAY_OFFLINE: Final[Path] = ASSETS_DIR / "tray_offline.png"

ICO_SIZES: Final[tuple[int, ...]] = (16, 24, 32, 48, 64, 128, 256)
TRAY_SIZE: Final[int] = 64


def _rasterize_svg(svg_path: Path, size: int) -> Image.Image:
    png_bytes = resvg_py.svg_to_bytes(svg_path=str(svg_path), width=size, height=size)
    with Image.open(io.BytesIO(png_bytes)) as img:
        return img.convert("RGBA")


def main() -> None:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)

    ico_frames = [_rasterize_svg(ONLINE_SVG, size) for size in ICO_SIZES]
    ico_frames[-1].save(OUTPUT_ICO, format="ICO", append_images=ico_frames[:-1])
    print(f"Wrote {OUTPUT_ICO}")

    _rasterize_svg(ONLINE_SVG, TRAY_SIZE).save(OUTPUT_TRAY_ONLINE, format="PNG")
    print(f"Wrote {OUTPUT_TRAY_ONLINE}")

    _rasterize_svg(OFFLINE_SVG, TRAY_SIZE).save(OUTPUT_TRAY_OFFLINE, format="PNG")
    print(f"Wrote {OUTPUT_TRAY_OFFLINE}")


if __name__ == "__main__":
    main()
