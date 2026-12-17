"""The account on Gizmo managed from the PC, linked by serialized MQTT payloads."""

import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any, cast
from urllib.parse import urlsplit

import httpx
import pytest
from fake_gizmo import RecordingPublisher
from fake_spotify import FakeSpotify
from fastapi.testclient import TestClient

from pc_daemon.api import WsHub, create_app
from pc_daemon.api.deps import ApiDeps
from pc_daemon.services import ConfigServices
from pc_daemon.spotify.account import CALLBACK_PATH, RemoteSpotifyAccount, SpotifyAccountError
from pi_device.config import PiConfig
from pi_device.spotify import system
from pi_device.spotify.mock_client import SpotifyMockScenario
from pi_device.spotify.models import (
    SpotifyCommand,
    SpotifyLaunchOnPcCmd,
    SpotifyRequestLoginCmd,
    SpotifyState,
    SpotifyStatus,
    SpotifyUpdate,
)
from pi_device.spotify.system import SpotifySystem, create_spotify
from pi_device.storage import PiDatabase
from shared.mqtt_client import MqttPublisher, MqttRoute, MqttRouter
from shared.mqtt_topics import OwnerT, PayloadT, PiTopics, TopicSpec
from shared.protocol import FeedbackPayload
from shared.spotify_protocol import SpotifyAccountPayload, SpotifyAccountState

REDIRECT_URI = f"http://127.0.0.1:9000{CALLBACK_PATH}"


class Wire(MqttPublisher[OwnerT]):
    """Delivers messages of one device to the routes of the other."""

    def __init__(self, routes: Callable[[], tuple[MqttRoute[Any], ...]]) -> None:
        self._routes = routes
        self.sent: list[str] = []

    def publish(self, topic: TopicSpec[OwnerT, PayloadT], payload: PayloadT) -> None:
        raw = payload.model_dump_json()
        self.sent.append(raw)
        assert MqttRouter(self._routes()).dispatch(topic.name, raw)


def eventually(condition: Callable[[], bool]) -> None:
    deadline = time.monotonic() + 5.0
    while not condition():
        assert time.monotonic() < deadline, "It did not happen"
        time.sleep(0.01)


class Devices:
    """Gizmo and the PC; only Spotify itself and the browser are replaced."""

    def __init__(
        self,
        data_dir: Path,
        monkeypatch: pytest.MonkeyPatch,
        mock: SpotifyMockScenario | None = None,
    ) -> None:
        self.spotify = FakeSpotify()
        self.spotify.answer("GET", "/me/player", status=204)
        self.spotify.answer("GET", "/me/player/devices", {"devices": []})
        monkeypatch.setattr(system, "create_http", lambda: self.spotify.http)
        self.opened: list[str] = []
        self.launched = 0
        self.toasts: list[FeedbackPayload] = []
        self.status = SpotifyStatus.CONNECTING
        self.is_pc_online = True
        self.is_gizmo_online = True

        self.to_pc = Wire[Any](lambda: self.pc.routes())
        self.to_gizmo = Wire[Any](lambda: self.gizmo.routes())
        self._database = PiDatabase(data_dir / "gizmo.db")
        self._database.migrate()
        self.gizmo: SpotifySystem = create_spotify(
            PiConfig(data_dir=data_dir, spotify_mock=mock),
            database=self._database,
            publisher=self.to_pc,
            is_pc_online=lambda: self.is_pc_online,
            on_update=self._show,
            on_feedback=self.toasts.append,
        )
        self.pc = RemoteSpotifyAccount(
            publisher=self.to_gizmo,
            is_gizmo_online=lambda: self.is_gizmo_online,
            redirect_uri=REDIRECT_URI,
            open_browser=self.opened.append,
            launch_spotify=self._launch,
            on_change=lambda _account: None,
            login_result_timeout_s=5.0,
        )
        self.http = TestClient(create_app(self._deps(), static_dir=None))
        self.gizmo.start()
        self.gizmo.announce_account()

    def _show(self, update: SpotifyUpdate) -> None:
        if isinstance(update, SpotifyState):
            self.status = update.status

    def _launch(self) -> None:
        self.launched += 1

    def _deps(self) -> ApiDeps:
        return ApiDeps(
            config=cast(ConfigServices, None),
            engine=cast(Any, None),
            spotify=self.pc,
            ws_hub=WsHub(),
            get_broker=lambda: ("127.0.0.1", 1883),
            set_broker=lambda _host, _port: None,
        )

    def account(self) -> dict[str, Any]:
        body: dict[str, Any] | None = self.http.get("/api/spotify/account").json()
        return body if body is not None else {"state": None}

    def wait_for_state(self, state: str) -> None:
        eventually(lambda: self.account()["state"] == state)

    def open_login_page(self) -> None:
        self.http.put("/api/spotify/client-id", json={"client_id": "app1"})
        self.wait_for_state("disconnected")
        self.http.post("/api/spotify/login")
        eventually(lambda: len(self.opened) == 1)

    def log_in(self) -> httpx.Response:
        """Finish in the browser the login page that was opened last."""
        redirect = self.spotify.approve_login(self.opened[-1])
        response: httpx.Response = self.http.get(CALLBACK_PATH, params=redirect)
        return response

    def execute(self, command: SpotifyCommand) -> None:
        self.gizmo.execute(command)

    def close(self) -> None:
        self.gizmo.stop()
        self._database.close()


@pytest.fixture
def devices(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Devices]:
    pair = Devices(tmp_path, monkeypatch)
    pair.wait_for_state("not_configured")
    yield pair
    pair.close()


def test_account_from_client_id_to_removal(
    devices: Devices, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert devices.account()["redirect_uri"] == REDIRECT_URI
    refused = devices.http.post("/api/spotify/login")
    assert (refused.status_code, refused.json()["detail"]) == (409, "Enter the Client ID first")

    saved = devices.http.put("/api/spotify/client-id", json={"client_id": "  app1 "})
    assert saved.status_code == 204
    devices.wait_for_state("disconnected")
    assert devices.account()["client_id"] == "app1"

    assert devices.http.post("/api/spotify/login").status_code == 204
    eventually(lambda: len(devices.opened) == 1)
    page = devices.log_in()
    assert page.status_code == 200 and "Spotify connected" in page.text
    devices.wait_for_state("connected")
    assert devices.account()["display_name"] == "Ola"
    eventually(lambda: devices.status == SpotifyStatus.NO_DEVICES)

    # Gizmo stays logged in after a restart, also without the PC
    restarted = Devices(tmp_path, monkeypatch)
    restarted.spotify.refresh_token = devices.spotify.refresh_token
    restarted.is_pc_online = False
    eventually(lambda: restarted.status == SpotifyStatus.NO_DEVICES)
    restarted.close()

    assert devices.http.delete("/api/spotify/login").status_code == 204
    devices.wait_for_state("disconnected")
    eventually(lambda: devices.status == SpotifyStatus.UNLINKED)
    assert devices.http.delete("/api/spotify/account").status_code == 204
    assert devices.account()["client_id"] == "app1"


def test_tokens_and_the_login_secret_never_go_through_mqtt(devices: Devices) -> None:
    devices.open_login_page()
    assert devices.log_in().status_code == 200

    (exchange,) = devices.spotify.calls("/api/token")
    form = dict(httpx.QueryParams(exchange.content.decode()))
    traffic = " ".join(devices.to_pc.sent + devices.to_gizmo.sent)
    assert form["code"] in traffic
    for secret in (form["code_verifier"], "refresh-1", "access-1"):
        assert secret not in traffic


def test_login_page_opens_only_at_spotify(devices: Devices) -> None:
    devices.open_login_page()
    address = urlsplit(devices.opened[0])
    assert (address.scheme, address.netloc) == ("https", "accounts.spotify.com")


def test_refused_login_is_explained_in_the_browser(devices: Devices) -> None:
    devices.open_login_page()
    devices.spotify.answer("GET", "/me", {"error": {"message": "not registered"}}, status=403)
    page = devices.log_in()
    assert page.status_code == 409
    assert "User Management" in page.text


def test_callback_never_echoes_markup(devices: Devices) -> None:
    page = devices.http.get(CALLBACK_PATH, params={"state": "<script>", "error": "<b>"})
    assert page.status_code == 409
    assert "Spotify is not connected" in page.text
    assert "<script>" not in page.text and "<b>" not in page.text


@pytest.mark.parametrize("client_id", ["with space inside", "a/b", "x" * 129])
def test_malformed_client_id_is_rejected(devices: Devices, client_id: str) -> None:
    response = devices.http.put("/api/spotify/client-id", json={"client_id": client_id})
    assert response.status_code == 422
    assert devices.account()["client_id"] is None


def test_empty_client_id_clears_the_setting(devices: Devices) -> None:
    devices.http.put("/api/spotify/client-id", json={"client_id": "app1"})
    devices.wait_for_state("disconnected")
    devices.http.put("/api/spotify/client-id", json={"client_id": ""})
    devices.wait_for_state("not_configured")


def test_account_cannot_be_managed_while_gizmo_is_offline(devices: Devices) -> None:
    devices.is_gizmo_online = False
    for response in (
        devices.http.put("/api/spotify/client-id", json={"client_id": "app1"}),
        devices.http.post("/api/spotify/login"),
        devices.http.delete("/api/spotify/login"),
        devices.http.delete("/api/spotify/account"),
    ):
        assert (response.status_code, response.json()["detail"]) == (409, "Gizmo is offline")
    assert devices.http.get(CALLBACK_PATH, params={"state": "s"}).status_code == 409


def test_login_from_gizmo_needs_client_id_and_the_pc(devices: Devices) -> None:
    devices.execute(SpotifyRequestLoginCmd())
    eventually(lambda: [t.text for t in devices.toasts] == ["Set up on PC"])
    devices.http.put("/api/spotify/client-id", json={"client_id": "app1"})
    devices.is_pc_online = False
    devices.execute(SpotifyRequestLoginCmd())
    eventually(lambda: devices.toasts[-1].text == "PC offline")
    assert devices.opened == []

    devices.is_pc_online = True
    devices.execute(SpotifyRequestLoginCmd())
    eventually(lambda: devices.toasts[-1].text == "See PC browser")
    assert devices.log_in().status_code == 200


def test_gizmo_starts_spotify_on_the_pc(devices: Devices) -> None:
    devices.open_login_page()
    devices.log_in()
    devices.execute(SpotifyLaunchOnPcCmd())
    eventually(lambda: devices.launched == 1)


def test_simulated_account(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    devices = Devices(tmp_path, monkeypatch, mock=SpotifyMockScenario.UNLINKED)
    devices.wait_for_state("disconnected")
    assert devices.account()["simulated"] is True
    assert devices.http.put("/api/spotify/client-id", json={"client_id": "a"}).status_code == 409

    devices.is_pc_online = False
    devices.execute(SpotifyRequestLoginCmd())
    eventually(lambda: [t.text for t in devices.toasts] == ["PC offline"])
    assert devices.account()["state"] == "disconnected"

    devices.is_pc_online = True
    assert devices.http.post("/api/spotify/login").status_code == 204
    devices.wait_for_state("connected")
    assert devices.account()["display_name"] == "Mock User"
    eventually(lambda: devices.status == SpotifyStatus.IDLE)
    assert devices.http.delete("/api/spotify/account").status_code == 204
    devices.wait_for_state("disconnected")
    assert (devices.opened, devices.spotify.requests) == ([], [])
    devices.close()


def test_simulated_spotify_starts_only_on_a_pc_that_is_on(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    devices = Devices(tmp_path, monkeypatch, mock=SpotifyMockScenario.NO_DEVICES)
    devices.is_pc_online = False
    devices.execute(SpotifyLaunchOnPcCmd())
    eventually(lambda: [t.text for t in devices.toasts] == ["PC offline"])
    assert devices.status == SpotifyStatus.NO_DEVICES

    devices.is_pc_online = True
    devices.execute(SpotifyLaunchOnPcCmd())
    eventually(lambda: devices.status == SpotifyStatus.IDLE)
    devices.close()


def test_silent_gizmo_does_not_block_the_browser_forever() -> None:
    account = RemoteSpotifyAccount(
        publisher=RecordingPublisher(),
        is_gizmo_online=lambda: True,
        redirect_uri=REDIRECT_URI,
        open_browser=lambda _url: None,
        launch_spotify=lambda: None,
        on_change=lambda _account: None,
        login_result_timeout_s=0.05,
    )
    announced = SpotifyAccountPayload(state=SpotifyAccountState.DISCONNECTED, client_id="app1")
    MqttRouter(account.routes()).dispatch(
        PiTopics.SPOTIFY_ACCOUNT.name, announced.model_dump_json()
    )
    with pytest.raises(SpotifyAccountError, match="did not answer"):
        account.finish_login(state="s", code="c", error=None)
