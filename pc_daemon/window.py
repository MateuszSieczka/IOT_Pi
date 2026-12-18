import importlib.util
import logging
import sys
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any, Protocol

from pc_daemon.paths import app_icon_path, webview_storage_dir
from pc_daemon.version import APP_NAME

logger = logging.getLogger(__name__)


class _NativeWindow(Protocol):
    def hide(self) -> None: ...

    def show(self) -> None: ...

    def restore(self) -> None: ...

    def destroy(self) -> None: ...


class _WindowBackend(Protocol):
    def create(
        self,
        *,
        title: str,
        url: str,
        width: int,
        height: int,
        min_size: tuple[int, int],
        hidden: bool,
        on_closing: Callable[[], bool],
    ) -> _NativeWindow: ...

    def start(self, *, storage_path: Path, icon_path: Path | None) -> None: ...


_DARK_BG = "#0f1217"
_LIGHT_BG = "#f5f6f8"


def _initial_background_color() -> str:
    """Match Windows light/dark app theme so WebView2 does not flash while loading."""
    if sys.platform == "win32":
        import winreg

        try:
            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
            ) as key:
                value, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
                if value == 1:
                    return _LIGHT_BG
        except OSError:
            pass
    return _DARK_BG


class _PyWebviewBackend:
    def create(
        self,
        *,
        title: str,
        url: str,
        width: int,
        height: int,
        min_size: tuple[int, int],
        hidden: bool,
        on_closing: Callable[[], bool],
    ) -> _NativeWindow:
        import webview

        window = webview.create_window(
            title=title,
            url=url,
            width=width,
            height=height,
            min_size=min_size,
            hidden=hidden,
            confirm_close=False,
            background_color=_initial_background_color(),
        )
        if window is None:
            raise RuntimeError("pywebview failed to create desktop window")
        window.events.closing += on_closing
        return window

    def start(self, *, storage_path: Path, icon_path: Path | None) -> None:
        import webview

        start_kwargs: dict[str, Any] = {
            "private_mode": False,
            "storage_path": str(storage_path),
        }
        if sys.platform == "win32":
            start_kwargs["gui"] = "edgechromium"
        if icon_path is not None and icon_path.is_file():
            start_kwargs["icon"] = str(icon_path)
        webview.start(**start_kwargs)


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
        *,
        backend: _WindowBackend | None = None,
    ) -> None:
        self._url = url
        self._title = title
        self._width = width
        self._height = height
        self._min_size = min_size
        self._start_hidden = start_hidden
        self._icon_path = icon_path if icon_path is not None else app_icon_path()
        self._backend: _WindowBackend = backend if backend is not None else _PyWebviewBackend()

        self._lock = threading.Lock()
        self._window: _NativeWindow | None = None
        self._quitting = False

    def run(self) -> None:
        """Create the native window and block on the GUI event loop (main thread)."""
        window = self._backend.create(
            title=self._title,
            url=self._url,
            width=self._width,
            height=self._height,
            min_size=self._min_size,
            hidden=self._start_hidden,
            on_closing=self._on_closing,
        )
        with self._lock:
            self._window = window

        try:
            self._backend.start(storage_path=webview_storage_dir(), icon_path=self._icon_path)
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
