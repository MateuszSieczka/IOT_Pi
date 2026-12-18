import os
import sys
from pathlib import Path
from typing import Final

APP_DIR_NAME: Final[str] = "Gizmo"


def is_frozen() -> bool:
    """Return True when running from a PyInstaller-packaged executable."""
    return bool(getattr(sys, "frozen", False))


def resource_root() -> Path:
    """Return the root directory containing bundled read-only assets."""
    meipass = getattr(sys, "_MEIPASS", None)
    if is_frozen() and isinstance(meipass, str):
        return Path(meipass)
    return Path(__file__).resolve().parent.parent


def web_ui_dist_dir() -> Path:
    """Return the directory containing the built React frontend."""
    return resource_root() / "web_ui" / "dist"


def migrations_dir() -> Path:
    """Return the directory containing Alembic migration scripts."""
    return resource_root() / "pc_daemon" / "storage" / "migrations"


def templates_dir() -> Path:
    """Return the directory containing HTML pages served by the API itself."""
    return resource_root() / "pc_daemon" / "api" / "templates"


def app_icon_path() -> Path:
    """Return the path to the Windows .ico application icon."""
    return resource_root() / "packaging" / "assets" / "gizmo.ico"


def tray_icon_path(*, connected: bool) -> Path:
    """Return the path to the pre-rendered system tray PNG for the given connection state."""
    filename = "tray_online.png" if connected else "tray_offline.png"
    return resource_root() / "packaging" / "assets" / filename


def default_data_dir() -> Path:
    """Return the writable per-user data directory for DB, config, logs, and WebView2 cache.

    Frozen builds store state under %LOCALAPPDATA%/Gizmo so read-only install folders work;
    source checkouts keep files in the current working directory for convenient local dev.
    """
    if not is_frozen():
        return Path.cwd()

    local_app_data = os.environ.get("LOCALAPPDATA")
    base = Path(local_app_data) if local_app_data else Path.home() / "AppData" / "Local"
    data_dir = base / APP_DIR_NAME
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir


def default_db_path() -> Path:
    return default_data_dir() / "gizmo.db"


def default_config_path() -> Path:
    return default_data_dir() / "gizmo.toml"


def default_log_path() -> Path:
    return default_data_dir() / "gizmo_pc.log"


def webview_storage_dir() -> Path:
    storage = default_data_dir() / "webview2"
    storage.mkdir(parents=True, exist_ok=True)
    return storage
