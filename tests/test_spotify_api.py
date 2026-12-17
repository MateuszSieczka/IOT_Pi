from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any, cast

import pytest
from fake_spotify import FakeSpotify, MemoryCredentialStore
from fastapi.testclient import TestClient

from pc_daemon.api import WsHub, create_app
from pc_daemon.api.deps import ApiDeps
from pc_daemon.config import DaemonConfig, SpotifyConfig, load_spotify_config, save_spotify_config
from pc_daemon.models import SpotifyMockScenario
from pc_daemon.services import ConfigServices
from pc_daemon.spotify import factory
from pc_daemon.spotify.account import SpotifyAccount
from pc_daemon.spotify.factory import SpotifySystem, create_spotify
from pc_daemon.storage import Database
from shared.mqtt_client import MqttPublisher
from shared.mqtt_topics import PayloadT, PcOwner, TopicSpec
from shared.protocol import FeedbackPayload, SpotifyRequestLoginCmd, SpotifyStatus


class NullPublisher(MqttPublisher[PcOwner]):
    def publish(self, topic: TopicSpec[PcOwner, PayloadT], payload: PayloadT) -> None:
        pass


class ApiHarness:
    """Spotify assembled like in the daemon, with Spotify itself and the browser replaced."""

    def __init__(self, cfg: DaemonConfig, monkeypatch: pytest.MonkeyPatch) -> None:
        self.cfg = cfg
        self.spotify = FakeSpotify()
        self.store = MemoryCredentialStore()
        self.opened: list[str] = []
        self.feedbacks: list[FeedbackPayload] = []
        self.changes = 0
        monkeypatch.setattr(factory, "create_http", lambda: self.spotify.http)
        monkeypatch.setattr(factory, "WindowsCredentialStore", lambda: self.store)
        self._database = Database(cfg.database_url)
        self._database.initialize()
        self.system: SpotifySystem = create_spotify(
            cfg,
            database=self._database,
            publisher=NullPublisher(),
            on_feedback=self.feedbacks.append,
            on_account_change=self._count_change,
            open_browser=self.opened.append,
        )
        self.http = TestClient(create_app(self._deps(self.system.account), static_dir=None))

    def _deps(self, account: SpotifyAccount) -> ApiDeps:
        return ApiDeps(
            config=cast(ConfigServices, None),
            engine=cast(Any, None),
            spotify=account,
            ws_hub=WsHub(),
            get_broker=lambda: ("127.0.0.1", 1883),
            set_broker=lambda _host, _port: None,
        )

    def _count_change(self) -> None:
        self.changes += 1

    def account(self) -> dict[str, Any]:
        body: dict[str, Any] = self.http.get("/api/spotify/account").json()
        return body

    def close(self) -> None:
        self.system.stop()
        self._database.close()


@pytest.fixture
def cfg(tmp_path: Path) -> DaemonConfig:
    return DaemonConfig(
        db_path=tmp_path / "api.db", config_path=tmp_path / "gizmo.toml", api_port=9000
    )


@pytest.fixture
def api(cfg: DaemonConfig, monkeypatch: pytest.MonkeyPatch) -> Iterator[ApiHarness]:
    # A setting that must survive saving the Client ID
    save_spotify_config(cfg.config_path, SpotifyConfig(mock=True))
    harness = ApiHarness(cfg, monkeypatch)
    yield harness
    harness.close()


def test_account_from_client_id_to_removal(api: ApiHarness) -> None:
    assert api.account() == {
        "state": "not_configured",
        "redirect_uri": "http://127.0.0.1:9000/api/spotify/callback",
        "client_id": None,
        "display_name": None,
        "login_valid_until": None,
        "simulated": False,
    }
    refused = api.http.post("/api/spotify/login")
    assert (refused.status_code, refused.json()["detail"]) == (409, "Enter the Client ID first")

    saved = api.http.put("/api/spotify/client-id", json={"client_id": "  app1 "})
    assert (saved.json()["state"], saved.json()["client_id"]) == ("disconnected", "app1")
    saved_config = load_spotify_config(api.cfg.config_path)
    assert saved_config == SpotifyConfig(client_id="app1", mock=True)

    assert api.http.post("/api/spotify/login").status_code == 204
    redirect = api.spotify.approve_login(api.opened[-1])
    page = api.http.get("/api/spotify/callback", params=redirect)
    assert page.status_code == 200 and "Spotify connected" in page.text
    assert api.account()["state"] == "connected"
    assert api.account()["display_name"] == "Ola"

    assert api.http.delete("/api/spotify/login").status_code == 204
    assert api.account()["state"] == "disconnected"
    assert api.http.delete("/api/spotify/account").status_code == 204
    assert api.account()["client_id"] == "app1"
    assert api.changes == 4


def test_callback_never_echoes_markup(api: ApiHarness) -> None:
    page = api.http.get("/api/spotify/callback", params={"state": "<script>", "error": "<b>"})
    assert page.status_code == 409
    assert "Spotify is not connected" in page.text
    assert "<script>" not in page.text and "<b>" not in page.text


@pytest.mark.parametrize("client_id", ["with space inside", "a/b", "x" * 129])
def test_malformed_client_id_is_rejected(api: ApiHarness, client_id: str) -> None:
    response = api.http.put("/api/spotify/client-id", json={"client_id": client_id})
    assert response.status_code == 422
    assert api.account()["client_id"] is None


def test_empty_client_id_clears_the_setting(api: ApiHarness) -> None:
    api.http.put("/api/spotify/client-id", json={"client_id": "app1"})
    api.http.put("/api/spotify/client-id", json={"client_id": ""})
    assert api.account()["state"] == "not_configured"


def test_login_from_pi_points_to_the_pc(api: ApiHarness) -> None:
    service = api.system.service
    service.execute_command(SpotifyRequestLoginCmd(), now=1.0)
    assert api.feedbacks[-1] == FeedbackPayload(text="Set up on PC", ok=False)

    api.http.put("/api/spotify/client-id", json={"client_id": "app1"})
    service.execute_command(SpotifyRequestLoginCmd(), now=2.0)
    assert api.feedbacks[-1] == FeedbackPayload(text="See PC browser")
    assert len(api.opened) == 1


def test_simulated_account(cfg: DaemonConfig, monkeypatch: pytest.MonkeyPatch) -> None:
    api = ApiHarness(replace(cfg, spotify_mock=SpotifyMockScenario.UNLINKED), monkeypatch)
    assert (api.account()["state"], api.account()["simulated"]) == ("disconnected", True)
    assert api.http.post("/api/spotify/login").status_code == 204
    assert api.account()["display_name"] == "Mock User"
    api.system.service.poll_once(now=1.0)
    assert api.system.service.get_state().status == SpotifyStatus.IDLE

    assert api.http.put("/api/spotify/client-id", json={"client_id": "a"}).status_code == 409
    assert api.http.delete("/api/spotify/account").status_code == 204
    assert api.account()["state"] == "disconnected"
    assert (api.opened, api.spotify.requests) == ([], [])
    api.close()
