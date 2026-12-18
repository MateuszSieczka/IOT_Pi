"""PC program without Windows: real configuration, engine and API, with recorded output."""

from pathlib import Path
from typing import Any, Final

from fake_mqtt import RecordingPublisher
from fastapi.testclient import TestClient

from pc_daemon.api import WsHub, create_app
from pc_daemon.api.deps import ApiDeps
from pc_daemon.api.routes import build_status_dto
from pc_daemon.api.schemas import StatusWsMessage
from pc_daemon.dispatcher import ActionDispatcher
from pc_daemon.engine import (
    BrokerChangedEvent,
    CallbackEvent,
    DaemonEngine,
    ReloadDbEvent,
    RuntimeStatus,
)
from pc_daemon.plugins.base import ActionPlugin, ExecutionContext, PluginRegistry
from pc_daemon.profiles import RemoteProfiles
from pc_daemon.services import ConfigServices
from pc_daemon.spotify.account import RemoteSpotifyAccount
from pc_daemon.steps import ActionStep, PluginName
from pc_daemon.storage import Database
from shared.mqtt_client import MqttRoute, MqttRouter
from shared.mqtt_topics import PayloadT, PcOwner, PiOwner, TopicSpec
from shared.protocol import FeedbackPayload

API_URL: Final[str] = "http://127.0.0.1"
# The test client ignores its base address when it opens a WebSocket.
EVENTS_URL: Final[str] = "ws://127.0.0.1/api/ws"


class RecordingPlugin(ActionPlugin[ActionStep]):
    """Remembers the steps it was told to execute."""

    def __init__(self, name: PluginName) -> None:
        self.name = name
        self.steps: list[ActionStep] = []

    def execute(self, step: ActionStep, ctx: ExecutionContext) -> FeedbackPayload | None:
        self.steps.append(step)
        return None


class Pc:
    """PC with the configuration from the first run; Gizmo has not been heard yet."""

    def __init__(self, data_dir: Path, publisher: RecordingPublisher[PcOwner]) -> None:
        self.database = Database(f"sqlite:///{(data_dir / 'pc.db').as_posix()}")
        self.publisher = publisher
        self.keyboard = RecordingPlugin(PluginName.KEYBOARD)
        self.audio = RecordingPlugin(PluginName.AUDIO)
        plugins = PluginRegistry()
        plugins.register(self.keyboard)
        plugins.register(self.audio)
        self.dispatcher = ActionDispatcher(plugins, on_feedback=lambda _feedback: None)
        self.ws_hub = WsHub()
        self.engine = DaemonEngine(
            snapshot=self.database.initialize(),
            reload_snapshot=self.database.reload_snapshot,
            dispatcher=self.dispatcher,
            publisher=self.publisher,
            on_status_change=self._on_status_change,
        )
        self.profiles = RemoteProfiles(
            publisher=self.publisher,
            is_gizmo_online=self._is_gizmo_online,
            on_change=self.engine.follow_profiles,
            answer_timeout_s=0.05,
        )
        self._router = MqttRouter(self.routes())

        self.broker = ("127.0.0.1", 1883)
        self.windows_shown = 0
        self._config_changes = 0
        self.config = ConfigServices.create(
            self.database, self.profiles, on_changed=self._count_change
        )
        self._deps = ApiDeps(
            config=self.config,
            engine=self.engine,
            spotify=RemoteSpotifyAccount(
                publisher=self.publisher,
                is_gizmo_online=self._is_gizmo_online,
                redirect_uri="",
                open_browser=lambda _url: None,
                launch_spotify=lambda: None,
                on_change=lambda _account: None,
            ),
            ws_hub=self.ws_hub,
            get_broker=lambda: self.broker,
            set_broker=self._set_broker,
            on_show_window=self._count_window,
        )
        self.api = TestClient(create_app(self._deps, static_dir=None), base_url=API_URL)

    def routes(self) -> tuple[MqttRoute[Any], ...]:
        return (*self.engine.routes(), *self.profiles.routes())

    def _is_gizmo_online(self) -> bool:
        return self.engine.get_status().pi_online

    def _count_change(self) -> None:
        self._config_changes += 1

    def _count_window(self) -> None:
        self.windows_shown += 1

    def _on_status_change(self, _status: RuntimeStatus) -> None:
        self.ws_hub.publish_threadsafe(StatusWsMessage(data=build_status_dto(self._deps)))

    def _set_broker(self, host: str, port: int) -> None:
        self.broker = (host, port)
        self.engine.handle_event(BrokerChangedEvent())

    def receive(self, topic: TopicSpec[PiOwner, PayloadT], payload: PayloadT) -> None:
        """Handle a message from Gizmo as it comes from MQTT, and finish the macros it started."""
        raw = payload.model_dump_json()
        self.engine.handle_event(CallbackEvent(lambda: self._router.dispatch(topic.name, raw)))
        self.dispatcher.wait_idle()

    def reload(self) -> None:
        """Use the changed configuration, as the program does after every change."""
        self.engine.handle_event(ReloadDbEvent())

    def get(self, path: str) -> Any:
        response = self.api.get(path)
        assert response.status_code == 200
        return response.json()

    def take_config_changes(self) -> int:
        """Return how many configuration changes were announced since the last call."""
        count, self._config_changes = self._config_changes, 0
        return count

    def close(self) -> None:
        self.dispatcher.close()
        self.database.close()
