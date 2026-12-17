import ctypes
import logging
import threading
from collections.abc import Callable
from ctypes import wintypes
from typing import Final, TypeAlias

import psutil
import win32api
import win32con
import win32gui
import win32process

from shared.threads import THREAD_START_TIMEOUT_S, THREAD_STOP_TIMEOUT_S

logger = logging.getLogger(__name__)

EVENT_SYSTEM_FOREGROUND: Final[int] = 0x0003
WINEVENT_OUTOFCONTEXT: Final[int] = 0x0000
WINEVENT_SKIPOWNPROCESS: Final[int] = 0x0002

WIN_EVENT_PROC = ctypes.WINFUNCTYPE(
    None,
    wintypes.HANDLE,
    wintypes.DWORD,
    wintypes.HWND,
    wintypes.LONG,
    wintypes.LONG,
    wintypes.DWORD,
    wintypes.DWORD,
)

WindowChangeCallback: TypeAlias = Callable[[str], None]


def resolve_process_name(hwnd: int) -> str | None:
    """Resolve a Win32 window handle to a lowercase executable name."""
    if not hwnd:
        return None
    _, pid = win32process.GetWindowThreadProcessId(hwnd)
    if pid <= 0:
        return None
    try:
        return str(psutil.Process(pid).name()).lower()
    except (psutil.NoSuchProcess, psutil.AccessDenied):
        return None


class WindowWatcher:
    """Monitors foreground window changes via Win32 SetWinEventHook."""

    def __init__(self, on_change: WindowChangeCallback) -> None:
        self._on_change = on_change
        self._thread: threading.Thread | None = None
        self._thread_id: int | None = None
        self._ready = threading.Event()
        self._last_process: str = ""
        self._callback_ref: object | None = None

    def start(self) -> None:
        self._thread = threading.Thread(
            target=self._run,
            name="gizmo-win-watcher",
            daemon=True,
        )
        self._thread.start()
        self._ready.wait(timeout=THREAD_START_TIMEOUT_S)

    def stop(self) -> None:
        """Signal the Win32 message loop to exit and join the watcher thread."""
        if self._thread_id is not None:
            win32api.PostThreadMessage(self._thread_id, win32con.WM_QUIT, 0, 0)
        if self._thread is not None:
            self._thread.join(timeout=THREAD_STOP_TIMEOUT_S)

    def _emit_if_changed(self, hwnd: int) -> None:
        process_name = resolve_process_name(hwnd)
        if process_name and process_name != self._last_process:
            self._last_process = process_name
            self._on_change(process_name)

    def _run(self) -> None:
        self._thread_id = win32api.GetCurrentThreadId()
        user32 = ctypes.windll.user32

        def _on_win_event(
            _hook: int,
            _event: int,
            hwnd: int,
            _id_obj: int,
            _id_child: int,
            _thread: int,
            _time: int,
        ) -> None:
            self._emit_if_changed(hwnd)

        # Keep ctypes callback reference alive for the lifetime of the hook.
        win_event_callback = WIN_EVENT_PROC(_on_win_event)
        self._callback_ref = win_event_callback
        hook = user32.SetWinEventHook(
            EVENT_SYSTEM_FOREGROUND,
            EVENT_SYSTEM_FOREGROUND,
            0,
            win_event_callback,
            0,
            0,
            # The dashboard asks which app was used last, so opening it must not be the answer.
            WINEVENT_OUTOFCONTEXT | WINEVENT_SKIPOWNPROCESS,
        )
        self._ready.set()

        if not hook:
            logger.error("Failed to install SetWinEventHook")
            return

        # SetWinEventHook requires an active Win32 message pump on the registering thread.
        self._emit_if_changed(win32gui.GetForegroundWindow())
        try:
            win32gui.PumpMessages()
        finally:
            user32.UnhookWinEvent(hook)
