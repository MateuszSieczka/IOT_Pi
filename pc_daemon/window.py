from __future__ import annotations

import importlib.util
import logging
import sys
import threading
from pathlib import Path
from typing import Any

from pc_daemon.paths import app_icon_path, webview_storage_dir
from pc_daemon.version import APP_NAME

logger = logging.getLogger(__name__)


def is_pywebview_available() -> bool:
    """Return True when pywebview can be imported in the current environment."""
    return importlib.util.find_spec("webview") is not None


class DesktopWindow:
    """Native Windows Edge WebView2 shell hosting the local Gizmo dashboard.

    Closing the window hides it to the system tray instead of terminating the daemon;
    calling ``close()`` performs a real shutdown so ``run()`` exits cleanly.
    """

    def __init__(
        self,
        url: str,
        title: str = APP_NAME,
        width: int = 1120,
        height: int = 760,
        min_size: tuple[int, int] = (860, 600),
        start_hidden: bool = False,
        icon_path: Path | None = None,
    ) -> None:
        self._url = url
        self._title = title
        self._width = width
        self._height = height
        self._min_size = min_size
        self._start_hidden = start_hidden
        self._icon_path = icon_path if icon_path is not None else app_icon_path()

        self._lock = threading.Lock()
        self._window: Any | None = None
        self._quitting = False

    def run(self) -> None:
        """Create the native window and block on the GUI event loop (main thread)."""
        import webview

        window = webview.create_window(
            title=self._title,
            url=self._url,
            width=self._width,
            height=self._height,
            min_size=self._min_size,
            hidden=self._start_hidden,
            confirm_close=False,
            background_color="#0f141e",
        )
        if window is None:
            raise RuntimeError("pywebview failed to create desktop window")
        window.events.closing += self._on_closing

        with self._lock:
            self._window = window

        start_kwargs: dict[str, Any] = {
            "private_mode": False,
            "storage_path": str(webview_storage_dir()),
        }
        if sys.platform == "win32":
            start_kwargs["gui"] = "edgechromium"
        if self._icon_path.is_file():
            start_kwargs["icon"] = str(self._icon_path)

        try:
            webview.start(**start_kwargs)
        finally:
            with self._lock:
                self._window = None

    def show(self) -> None:
        """Show and restore the desktop window from the system tray."""
        with self._lock:
            window = self._window
        if window is None:
            return
        try:
            window.show()
            window.restore()
        except Exception:
            logger.exception("Failed to show desktop window")

    def close(self) -> None:
        """Permanently destroy the window so the main GUI loop terminates."""
        with self._lock:
            self._quitting = True
            window = self._window
        if window is None:
            return
        try:
            window.destroy()
        except Exception:
            logger.exception("Failed to destroy desktop window")

    def _on_closing(self) -> bool:
        with self._lock:
            quitting = self._quitting
            window = self._window
        if quitting:
            return True
        if window is not None:
            try:
                window.hide()
            except Exception:
                logger.exception("Failed to hide desktop window to tray")
        return False
