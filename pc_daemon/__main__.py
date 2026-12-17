from __future__ import annotations

import json
import logging
import os
import signal
import socket
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path

from pc_daemon.api import ApiServer, WsHub, create_app
from pc_daemon.api.routes import ApiDeps, build_status_dto
from pc_daemon.api.schemas import RfidEventDTO, RfidWsMessage, StatusWsMessage
from pc_daemon.config import DaemonConfig, parse_args, save_broker_config
from pc_daemon.dispatcher import ActionDispatcher
from pc_daemon.engine import (
    ActiveWindowEvent,
    CallbackEvent,
    DaemonEngine,
    MqttConnectionEvent,
    ReloadDbEvent,
    RuntimeStatus,
)
from pc_daemon.plugins import AudioPlugin, KeyboardPlugin, PluginRegistry
from pc_daemon.services import ConfigServices
from pc_daemon.spotify import (
    MockSpotifyClient,
    SpotifyClient,
    SpotifyContext,
    SpotifyService,
)
from pc_daemon.storage import Database
from pc_daemon.tray import TrayController
from pc_daemon.version import APP_NAME, get_app_version
from pc_daemon.window import DesktopWindow, is_pywebview_available
from pc_daemon.window_watcher import WindowWatcher
from shared.mqtt_client import MqttBrokerConfig, MqttClient, MqttRouter
from shared.mqtt_topics import PcOwner, PcTopics
from shared.protocol import FeedbackPayload

logger = logging.getLogger(__name__)


def _configure_logging(level_name: str, log_path: Path) -> None:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    handlers: list[logging.Handler] = [logging.FileHandler(log_path, encoding="utf-8")]
    if sys.stderr is not None:
        handlers.append(logging.StreamHandler(sys.stderr))
    logging.basicConfig(
        level=getattr(logging, level_name, logging.INFO),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=handlers,
    )


def _is_port_open(host: str, port: int, timeout_s: float = 0.25) -> bool:
    """Probe a local TCP port to check whether the daemon API is listening."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(timeout_s)
        return sock.connect_ex((host, port)) == 0


def _wait_for_port(host: str, port: int, timeout_s: float = 5.0) -> bool:
    """Wait briefly until the local API server accepts connections."""
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if _is_port_open(host, port, timeout_s=0.1):
            return True
        time.sleep(0.05)
    return False


def _activate_running_instance(dashboard_url: str) -> None:
    """Bring the existing desktop window to front, falling back to the system browser."""
    req = urllib.request.Request(
        f"{dashboard_url}/api/window/show",
        data=b"",
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=1.5) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
            if isinstance(payload, dict) and payload.get("shown") is True:
                return
    except (OSError, ValueError, urllib.error.URLError):
        pass
    webbrowser.open(dashboard_url)


def to_spotify_context(status: RuntimeStatus) -> SpotifyContext:
    return SpotifyContext(
        mqtt_connected=status.mqtt_connected,
        pi_online=status.pi_online,
        pi_mode=status.pi_mode,
        profile_id=status.active_profile_id,
        environment=status.environment,
        mood=status.vibe.mood if status.vibe is not None else None,
    )


class DaemonApplication:
    """Composes and manages the lifecycle of all PC daemon subsystems."""

    def __init__(self, cfg: DaemonConfig) -> None:
        self._cfg = cfg
        self._shutdown = threading.Event()
        cfg.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._database = Database(cfg.database_url)
        snapshot = self._database.initialize()

        self._plugins = PluginRegistry()
        self._plugins.register(KeyboardPlugin())
        self._plugins.register(AudioPlugin())

        self._ws_hub = WsHub()
        self._dispatcher = ActionDispatcher(
            registry=self._plugins,
            on_feedback=self._publish_feedback,
        )
        self._mqtt: MqttClient[PcOwner] = MqttClient(
            config=MqttBrokerConfig(
                host=cfg.broker_host,
                port=cfg.broker_port,
                client_id=f"gizmo-pc-daemon-{os.getpid()}",
                status_topic=PcTopics.STATUS,
            ),
            on_message=self._on_mqtt_message,
            on_connection_change=self._on_mqtt_connection,
        )

        use_desktop_window = not cfg.headless and not cfg.browser and is_pywebview_available()
        self._window: DesktopWindow | None = (
            DesktopWindow(
                url=cfg.dashboard_url,
                title=f"{APP_NAME} {get_app_version()}",
                start_hidden=cfg.start_minimized,
            )
            if use_desktop_window
            else None
        )
        self._tray: TrayController | None = (
            None
            if cfg.headless
            else TrayController(
                on_open_ui=self._open_dashboard,
                on_quit=self._request_shutdown,
            )
        )

        self._engine = DaemonEngine(
            snapshot=snapshot,
            reload_snapshot=self._database.reload_snapshot,
            dispatcher=self._dispatcher,
            publisher=self._mqtt,
            on_status_change=self._on_status_change,
            on_rfid_scan=self._on_rfid_scan,
        )
        spotify_client: SpotifyClient | None = None
        launch_pc_app = None
        on_login_request = None
        if cfg.spotify_mock is not None:
            mock_client = MockSpotifyClient.for_scenario(cfg.spotify_mock)
            spotify_client = mock_client

            def _launch_mock_pc() -> bool:
                mock_client.spawn_pc_device()
                return True

            def _link_mock_account() -> None:
                mock_client.set_authenticated(True)

            launch_pc_app = _launch_mock_pc
            on_login_request = _link_mock_account
        self._spotify = SpotifyService(
            client=spotify_client,
            database=self._database,
            publisher=self._mqtt,
            on_feedback=self._publish_feedback,
            on_login_request=on_login_request,
            launch_pc_app=launch_pc_app,
        )
        self._spotify.update_context(to_spotify_context(self._engine.get_status()))
        self._router = MqttRouter((*self._engine.routes(), *self._spotify.routes()))
        self._api_deps = ApiDeps(
            config=ConfigServices.create(
                self._database, on_changed=lambda: self._engine.post(ReloadDbEvent())
            ),
            engine=self._engine,
            ws_hub=self._ws_hub,
            get_broker=lambda: (self._mqtt.host, self._mqtt.port),
            set_broker=self._set_broker,
            on_show_window=self._open_dashboard if not cfg.headless else None,
        )
        self._api_server = ApiServer(create_app(self._api_deps), cfg.api_host, cfg.api_port)
        self._watcher = WindowWatcher(on_change=lambda p: self._engine.post(ActiveWindowEvent(p)))

    def run(self) -> None:
        self._engine.start()
        self._spotify.start()
        self._api_server.start()
        self._mqtt.start(self._router.topics)
        self._watcher.start()
        logger.info("%s %s started — dashboard at %s", APP_NAME, get_app_version(), self._cfg.dashboard_url)

        signal.signal(signal.SIGINT, lambda *_: self._request_shutdown())
        signal.signal(signal.SIGTERM, lambda *_: self._request_shutdown())

        try:
            if self._window is not None:
                _wait_for_port(self._cfg.api_host, self._cfg.api_port)
                if self._tray is not None:
                    self._tray.run_detached()
                self._window.run()
            elif self._tray is not None:
                self._tray.run()
            else:
                while not self._shutdown.wait(timeout=0.5):
                    pass
        finally:
            if self._tray is not None:
                self._tray.stop()
            # Stop producers first, then drain engine/workers before closing SQLite.
            self._watcher.stop()
            self._api_server.stop()
            self._mqtt.stop()
            self._spotify.stop()
            self._engine.stop()
            self._dispatcher.close()
            self._plugins.close_all()
            self._database.close()

    def _request_shutdown(self) -> None:
        self._shutdown.set()
        if self._window is not None:
            self._window.close()
        elif self._tray is not None:
            self._tray.stop()

    def _open_dashboard(self) -> None:
        if self._window is not None:
            self._window.show()
        else:
            webbrowser.open(self._cfg.dashboard_url)

    def _publish_feedback(self, feedback: FeedbackPayload) -> None:
        self._mqtt.publish(PcTopics.FEEDBACK, feedback)

    def _on_mqtt_message(self, topic: str, payload: str) -> None:
        self._engine.post(CallbackEvent(lambda: self._router.dispatch(topic, payload)))

    def _on_mqtt_connection(self, connected: bool) -> None:
        self._engine.post(MqttConnectionEvent(connected))

    def _on_status_change(self, status: RuntimeStatus) -> None:
        self._spotify.update_context(to_spotify_context(status))
        if self._tray is not None:
            self._tray.update_status(status)
        self._ws_hub.publish_threadsafe(StatusWsMessage(data=build_status_dto(self._api_deps)))

    def _on_rfid_scan(self, uid: str) -> None:
        self._ws_hub.publish_threadsafe(RfidWsMessage(data=RfidEventDTO(uid=uid)))

    def _set_broker(self, host: str, port: int) -> None:
        save_broker_config(self._cfg.config_path, host, port)
        self._mqtt.reconnect_broker(host, port)


def main() -> None:
    cfg = parse_args()
    if _is_port_open(cfg.api_host, cfg.api_port):
        if not cfg.headless and not cfg.start_minimized:
            _activate_running_instance(cfg.dashboard_url)
        return
    _configure_logging(cfg.log_level, cfg.log_path)
    DaemonApplication(cfg).run()


if __name__ == "__main__":
    main()
    sys.exit(0)
