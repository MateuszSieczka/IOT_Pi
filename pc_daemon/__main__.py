import json
import logging
import os
import signal
import socket
import sys
import threading
import urllib.request
import webbrowser
from pathlib import Path
from typing import Final

from pc_daemon.api import ApiServer, WsHub, create_app
from pc_daemon.api.deps import ApiDeps
from pc_daemon.api.routes import build_status_dto
from pc_daemon.api.schemas import (
    ProfilesWsMessage,
    RfidEventDTO,
    RfidWsMessage,
    SpotifyAccountWsMessage,
    StatusWsMessage,
)
from pc_daemon.config import DaemonConfig, parse_args, save_broker_config
from pc_daemon.dispatcher import ActionDispatcher
from pc_daemon.engine import (
    ActiveWindowEvent,
    BrokerChangedEvent,
    CallbackEvent,
    DaemonEngine,
    MqttConnectionEvent,
    ReloadDbEvent,
    RuntimeStatus,
)
from pc_daemon.plugins import AudioPlugin, KeyboardPlugin, PluginRegistry
from pc_daemon.profiles import RemoteProfiles
from pc_daemon.services import ConfigServices
from pc_daemon.spotify.account import CALLBACK_PATH, RemoteSpotifyAccount
from pc_daemon.spotify.desktop_app import launch_spotify
from pc_daemon.storage import Database
from pc_daemon.tray import TrayController
from pc_daemon.version import APP_NAME, get_app_version
from pc_daemon.window import DesktopWindow, is_pywebview_available
from pc_daemon.window_watcher import WindowWatcher
from shared.mqtt_client import MqttBrokerConfig, MqttClient, MqttRouter
from shared.mqtt_topics import PcOwner, PcTopics
from shared.profile_protocol import ProfilesPayload
from shared.protocol import FeedbackPayload
from shared.spotify_protocol import SpotifyAccountPayload
from shared.threads import block_until

logger = logging.getLogger(__name__)

# The other program may have just started and still be getting ready to answer.
SHOW_WINDOW_TIMEOUT_S: Final[float] = 10.0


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


def _log_crashes() -> None:
    """Write fatal errors to the log file; the installed program has no console to show them."""
    sys.excepthook = lambda _kind, error, _trace: logger.critical(
        "The program crashed", exc_info=error
    )
    threading.excepthook = lambda args: logger.critical("A thread crashed", exc_info=args.exc_value)


def _show_running_program(dashboard_url: str) -> bool:
    """Open the dashboard of the program already running; return False if it is not Gizmo."""
    request = urllib.request.Request(f"{dashboard_url}/api/window/show", data=b"", method="POST")
    try:
        with urllib.request.urlopen(request, timeout=SHOW_WINDOW_TIMEOUT_S) as response:
            answer = json.loads(response.read())
    except (OSError, ValueError):
        return False
    if not isinstance(answer, dict) or "shown" not in answer:
        return False
    if not answer["shown"]:
        webbrowser.open(dashboard_url)
    return True


class DaemonApplication:
    """Composes and manages the lifecycle of all PC daemon subsystems."""

    def __init__(self, cfg: DaemonConfig, listener: socket.socket) -> None:
        self._cfg = cfg
        self._broker: tuple[str, int] = (cfg.broker_host, cfg.broker_port)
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
                client_id=f"gizmo-pc-{socket.gethostname()}-{os.getpid()}",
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
        self._profiles = RemoteProfiles(
            publisher=self._mqtt,
            is_gizmo_online=lambda: self._engine.get_status().pi_online,
            on_change=self._on_profiles_change,
        )
        self._spotify = RemoteSpotifyAccount(
            publisher=self._mqtt,
            is_gizmo_online=lambda: self._engine.get_status().pi_online,
            redirect_uri=f"{cfg.dashboard_url}{CALLBACK_PATH}",
            open_browser=webbrowser.open,
            launch_spotify=launch_spotify,
            on_change=self._on_spotify_account_change,
        )
        self._router = MqttRouter(
            (*self._engine.routes(), *self._profiles.routes(), *self._spotify.routes())
        )
        self._api_deps = ApiDeps(
            config=ConfigServices.create(
                self._database,
                self._profiles,
                on_changed=lambda: self._engine.post(ReloadDbEvent()),
            ),
            engine=self._engine,
            spotify=self._spotify,
            ws_hub=self._ws_hub,
            get_broker=lambda: self._broker,
            set_broker=self._set_broker,
            on_show_window=self._open_dashboard if not cfg.headless else None,
        )
        self._api_server = ApiServer(create_app(self._api_deps), listener)
        self._watcher = WindowWatcher(on_change=lambda p: self._engine.post(ActiveWindowEvent(p)))

    def run(self) -> None:
        self._engine.start()
        self._api_server.start()
        self._mqtt.start(self._router.topics)
        self._watcher.start()
        logger.info(
            "%s %s started — dashboard at %s",
            APP_NAME,
            get_app_version(),
            self._cfg.dashboard_url,
        )

        signal.signal(signal.SIGINT, lambda *_: self._request_shutdown())
        signal.signal(signal.SIGTERM, lambda *_: self._request_shutdown())

        try:
            if self._window is not None:
                if self._tray is not None:
                    self._tray.run_detached()
                self._window.run()
            elif self._tray is not None:
                self._tray.run()
            else:
                block_until(self._shutdown)
        finally:
            if self._tray is not None:
                self._tray.stop()
            # Leave MQTT while still holding the API port, so a restarted copy cannot
            # announce itself online before this one has finished announcing offline.
            self._watcher.stop()
            self._mqtt.stop()
            self._api_server.stop()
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
        if self._tray is not None:
            self._tray.update_status(status)
        self._ws_hub.publish_threadsafe(StatusWsMessage(data=build_status_dto(self._api_deps)))

    def _on_profiles_change(self, profiles: ProfilesPayload) -> None:
        self._engine.follow_profiles(profiles)
        self._ws_hub.publish_threadsafe(ProfilesWsMessage(data=profiles))

    def _on_spotify_account_change(self, account: SpotifyAccountPayload) -> None:
        self._ws_hub.publish_threadsafe(SpotifyAccountWsMessage(data=account))

    def _on_rfid_scan(self, uid: str) -> None:
        self._ws_hub.publish_threadsafe(RfidWsMessage(data=RfidEventDTO(uid=uid)))

    def _set_broker(self, host: str, port: int) -> None:
        save_broker_config(self._cfg.config_path, host, port)
        self._broker = (host, port)
        self._engine.post(BrokerChangedEvent())
        self._mqtt.reconnect_broker(host, port)


def main() -> None:
    cfg = parse_args()
    _configure_logging(cfg.log_level, cfg.log_path)
    _log_crashes()
    # Only one program can listen on the port, so this also tells whether Gizmo already runs.
    try:
        listener = socket.create_server((cfg.api_host, cfg.api_port))
    except OSError as exc:
        wants_dashboard = not cfg.headless and not cfg.start_minimized
        if wants_dashboard and _show_running_program(cfg.dashboard_url):
            return
        logger.error("Gizmo is already running or port %d is taken: %s", cfg.api_port, exc)
        sys.exit(1)
    DaemonApplication(cfg, listener).run()


if __name__ == "__main__":
    main()
