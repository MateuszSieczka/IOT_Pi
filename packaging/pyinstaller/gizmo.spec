# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller specification for the Gizmo Windows desktop application (--onedir)."""

from __future__ import annotations

import os
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_submodules, copy_metadata

SPEC_DIR = Path(SPECPATH).resolve()
REPO_ROOT = SPEC_DIR.parent.parent
ASSETS_DIR = REPO_ROOT / "packaging" / "assets"
ICON_PATH = ASSETS_DIR / "gizmo.ico"
TRAY_ICONS = (
    ASSETS_DIR / "tray_online.png",
    ASSETS_DIR / "tray_offline.png",
)
WEB_UI_DIST = REPO_ROOT / "web_ui" / "dist"
VERSION_FILE = os.environ.get("GIZMO_VERSION_FILE") or None

if not (WEB_UI_DIST / "index.html").is_file():
    raise SystemExit(
        f"Missing built frontend at {WEB_UI_DIST}. Run `cd web_ui && npm run build` first."
    )

datas: list[tuple[str, str]] = [
    (str(WEB_UI_DIST), "web_ui/dist"),
    (str(REPO_ROOT / "pc_daemon" / "storage" / "migrations"), "pc_daemon/storage/migrations"),
    (str(REPO_ROOT / "pc_daemon" / "api" / "templates"), "pc_daemon/api/templates"),
    (str(ICON_PATH), "packaging/assets"),
    *((str(path), "packaging/assets") for path in TRAY_ICONS),
]
binaries: list[tuple[str, str]] = []
hiddenimports: list[str] = [
    # Uvicorn dynamic string imports
    "uvicorn.logging",
    "uvicorn.loops",
    "uvicorn.loops.auto",
    "uvicorn.protocols",
    "uvicorn.protocols.http",
    "uvicorn.protocols.http.auto",
    "uvicorn.protocols.http.h11_impl",
    "uvicorn.protocols.websockets",
    "uvicorn.protocols.websockets.auto",
    "uvicorn.protocols.websockets.websockets_impl",
    "uvicorn.lifespan",
    "uvicorn.lifespan.on",
    "uvicorn.lifespan.off",
    # SQLAlchemy & Alembic runtime imports
    "sqlalchemy.dialects.sqlite",
    "sqlalchemy.sql.default_comparator",
    # Imported only by the migrations, which are bundled as data
    "shared.alembic_env",
    # Windows tray, input, audio, and media plugins
    "pystray._win32",
    "pynput.keyboard._win32",
    "pynput.mouse._win32",
    "pycaw.pycaw",
    "comtypes.stream",
]

# Collect native WebView2 / pythonnet / clr_loader runtime DLLs and helpers.
for pkg in ("webview", "pythonnet", "clr_loader"):
    pkg_datas, pkg_binaries, pkg_hidden = collect_all(pkg)
    datas += pkg_datas
    binaries += pkg_binaries
    hiddenimports += pkg_hidden

hiddenimports += collect_submodules(
    "alembic", filter=lambda name: not name.startswith("alembic.testing")
)
hiddenimports += collect_submodules("winrt")

for dist_name in ("gizmo-iot", "paho-mqtt", "pydantic", "fastapi", "uvicorn"):
    datas += copy_metadata(dist_name)

a = Analysis(
    [str(REPO_ROOT / "pc_daemon" / "__main__.py")],
    pathex=[str(REPO_ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "pi_device", "pytest", "mypy", "ruff", "numpy", "alembic.testing"],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Gizmo",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    icon=str(ICON_PATH) if ICON_PATH.is_file() else None,
    version=VERSION_FILE,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="Gizmo",
)
