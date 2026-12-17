import sys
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
    win = DesktopWindow(url="http://127.0.0.1:8765")
    fake = _FakeWebviewWindow()
    win._window = fake

    # Clicking X hides to tray and cancels destruction.
    assert win._on_closing() is False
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
    assert win._on_closing() is True
