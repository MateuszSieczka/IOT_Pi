"""Generate the multi-resolution Gizmo Windows application icon (packaging/assets/gizmo.ico)."""

from pathlib import Path
from typing import Final

from pc_daemon.icon import render_gizmo_icon

REPO_ROOT: Final[Path] = Path(__file__).resolve().parent.parent
OUTPUT_ICO: Final[Path] = REPO_ROOT / "packaging" / "assets" / "gizmo.ico"
ICON_SIZES: Final[list[tuple[int, int]]] = [
    (size, size) for size in (16, 24, 32, 48, 64, 128, 256)
]


def main() -> None:
    OUTPUT_ICO.parent.mkdir(parents=True, exist_ok=True)
    master = render_gizmo_icon(512, connected=True)
    master.save(OUTPUT_ICO, format="ICO", sizes=ICON_SIZES)
    print(f"Wrote {OUTPUT_ICO}")


if __name__ == "__main__":
    main()
