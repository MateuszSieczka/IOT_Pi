from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

import pytest
from fastapi.testclient import TestClient

from pc_daemon import paths, version
from pc_daemon.api import WsHub, create_app
from pc_daemon.api.deps import ApiDeps
from pc_daemon.config import parse_args
from pc_daemon.dispatcher import ActionDispatcher
from pc_daemon.engine import DaemonEngine, ReloadDbEvent
from pc_daemon.plugins import PluginRegistry
from pc_daemon.services import ConfigServices
from pc_daemon.spotify import MockSpotifyClient
from pc_daemon.spotify.mock_account import MockSpotifyAccount
from pc_daemon.storage import Database
from pc_daemon.window import DesktopWindow
from shared.mqtt_client import MqttPublisher
from shared.mqtt_topics import PayloadT, PcOwner, TopicSpec


class _NullPublisher(MqttPublisher[PcOwner]):
    def publish(self, topic: TopicSpec[PcOwner, PayloadT], payload: PayloadT) -> None:
        pass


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


def test_default_data_dir_uses_localappdata_when_frozen(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(paths, "is_frozen", lambda: True)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))

    data_dir = paths.default_data_dir()
    assert data_dir == tmp_path / "Gizmo"
    assert data_dir.is_dir()


def test_resource_root_uses_meipass_when_frozen(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(paths, "is_frozen", lambda: True)
    monkeypatch.setattr(paths.sys, "_MEIPASS", str(tmp_path), raising=False)

    assert paths.resource_root() == tmp_path
    assert paths.web_ui_dist_dir() == tmp_path / "web_ui" / "dist"
    assert paths.alembic_ini_path() == tmp_path / "pc_daemon" / "alembic.ini"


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


def test_window_show_endpoint_triggers_callback(tmp_path: Path) -> None:
    db = Database(f"sqlite:///{(tmp_path / 'test.db').as_posix()}")
    snapshot = db.initialize()
    pub = _NullPublisher()
    dispatcher = ActionDispatcher(PluginRegistry(), lambda _fb: None)
    engine = DaemonEngine(
        snapshot=snapshot,
        reload_snapshot=db.reload_snapshot,
        dispatcher=dispatcher,
        publisher=pub,
    )
    shown_calls: list[bool] = []
    deps = ApiDeps(
        config=ConfigServices.create(db, on_changed=lambda: engine.post(ReloadDbEvent())),
        engine=engine,
        spotify=MockSpotifyAccount(
            MockSpotifyClient(), redirect_uri="", database=db, on_change=lambda: None
        ),
        ws_hub=WsHub(),
        get_broker=lambda: ("127.0.0.1", 1883),
        set_broker=lambda _h, _p: None,
        on_show_window=lambda: shown_calls.append(True),
    )

    try:
        with TestClient(create_app(deps, static_dir=None)) as client:
            resp = client.post("/api/window/show")
            assert resp.status_code == 200
            assert resp.json() == {"shown": True}
            assert shown_calls == [True]
    finally:
        dispatcher.close()
        db.close()


def test_parse_args_desktop_flags(tmp_path: Path) -> None:
    cfg = parse_args(
        [
            "--config",
            str(tmp_path / "gizmo.toml"),
            "--db",
            str(tmp_path / "gizmo.db"),
            "--log-file",
            str(tmp_path / "gizmo.log"),
            "--browser",
            "--start-minimized",
        ]
    )
    assert cfg.browser is True
    assert cfg.start_minimized is True
    assert cfg.headless is False


def _load_build_script() -> ModuleType:
    script_path = Path(__file__).resolve().parent.parent / "packaging" / "build_windows.py"
    spec = importlib.util.spec_from_file_location("gizmo_build_windows", script_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_version_helpers_match_pyproject() -> None:
    build_windows = _load_build_script()
    proj_ver = build_windows.read_project_version()
    assert build_windows.parse_version_quad(proj_ver)[:3] == tuple(
        int(x) for x in proj_ver.split(".")[:3]
    )
    assert build_windows.parse_version_quad("1.2.3-rc1") == (1, 2, 3, 0)
    assert isinstance(version.get_app_version(), str)
    with pytest.raises(ValueError):
        build_windows.parse_version_quad("not-a-version")
