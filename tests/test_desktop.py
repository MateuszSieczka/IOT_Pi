import sys
from collections.abc import Callable
from pathlib import Path

import pytest

from pc_daemon import paths
from pc_daemon.window import DesktopWindow


class _FakeWebviewWindow:
    def __init__(self) -> None:
        self.hidden = False
        self.shown = 0
        self.restored = 0
        self.destroyed = False

    def hide(self) -> None:
        self.hidden = True

    def show(self) -> None:
        self.hidden = False
        self.shown += 1

    def restore(self) -> None:
        self.restored += 1

    def destroy(self) -> None:
        self.destroyed = True


class _FakeWindowBackend:
    def __init__(
        self, on_started: Callable[[_FakeWebviewWindow, Callable[[], bool]], None]
    ) -> None:
        self._on_started = on_started
        self._window = _FakeWebviewWindow()
        self._on_closing: Callable[[], bool] | None = None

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
    ) -> _FakeWebviewWindow:
        self._on_closing = on_closing
        return self._window

    def start(self, *, storage_path: Path, icon_path: Path | None) -> None:
        assert self._on_closing is not None
        self._on_started(self._window, self._on_closing)


def test_installed_program_reads_its_own_folder_and_writes_to_the_users(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    installed, user = tmp_path / "installed", tmp_path / "user"
    monkeypatch.setattr(paths, "is_frozen", lambda: True)
    monkeypatch.setattr(sys, "_MEIPASS", str(installed), raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(user))

    assert paths.web_ui_dist_dir() == installed / "web_ui" / "dist"
    assert paths.default_data_dir() == user / "Gizmo"
    assert (user / "Gizmo").is_dir()


def test_desktop_window_hides_on_close_and_destroys_on_quit() -> None:
    ran = False

    def interact(fake: _FakeWebviewWindow, click_x: Callable[[], bool]) -> None:
        nonlocal ran
        ran = True
        # Clicking X hides to tray and cancels destruction.
        assert click_x() is False
        assert fake.hidden is True
        assert fake.destroyed is False

        # Tray "Open Dashboard" restores the window.
        win.show()
        assert fake.hidden is False
        assert fake.shown == 1
        assert fake.restored == 1

        # Explicit Quit destroys the window and allows closing.
        win.close()
        assert fake.destroyed is True
        assert click_x() is True

    win = DesktopWindow(url="http://127.0.0.1:8765", backend=_FakeWindowBackend(interact))
    win.run()
    assert ran is True
