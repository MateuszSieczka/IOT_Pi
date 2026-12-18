from __future__ import annotations

import logging
import os
import signal
import sys
import threading
from functools import partial
from typing import TYPE_CHECKING

from pi_device.apps import SpotifyApp, create_registry
from pi_device.climate import ClimateMonitor
from pi_device.config import PiConfig, parse_args
from pi_device.device import CallbackEvent, GizmoDevice, MqttLinkEvent
from pi_device.environment import EnvironmentPoller
from pi_device.hardware import DisplayBackend, EnvironmentSensorBackend, InputBackend
from pi_device.profiles import ProfileManager
from pi_device.services import ProfileService, SpotifyPlayService
from pi_device.spotify.models import SpotifyUpdate
from pi_device.spotify.system import create_spotify
from pi_device.storage import PiDatabase
from shared.mqtt_client import MqttBrokerConfig, MqttClient, MqttRouter
from shared.mqtt_topics import PiOwner, PiTopics
from shared.protocol import FeedbackPayload
from shared.threads import block_until

if TYPE_CHECKING:
    from pi_device.hardware.sim_backend import SimulatorHost


class PiApplication:
    """Composes and runs the Raspberry Pi terminal or desktop simulator."""

    def __init__(self, cfg: PiConfig) -> None:
        self._sim: SimulatorHost | None = None
        display: DisplayBackend
        inputs: InputBackend
        env_sensor: EnvironmentSensorBackend

        if cfg.sim:
            from pi_device.hardware.sim_backend import SimulatorHost as _SimulatorHost

            self._sim = _SimulatorHost()
            display = self._sim
            inputs = self._sim
            env_sensor = self._sim
        else:
            from pi_device.hardware.bme280 import Bme280Sensor
            from pi_device.hardware.rpi_backend import RpiInputBackend
            from pi_device.hardware.ssd1331 import SSD1331Display

            display = SSD1331Display(cfg.pins)
            inputs = RpiInputBackend(cfg.pins)
            env_sensor = Bme280Sensor.on_i2c(bus=cfg.bme280_bus, address=cfg.bme280_address)

        self._display = display
        self._env_sensor = env_sensor
        client_prefix = "gizmo-pi-sim" if cfg.sim else "gizmo-pi-device"
        self._mqtt: MqttClient[PiOwner] = MqttClient(
            config=MqttBrokerConfig(
                host=cfg.broker_host,
                port=cfg.broker_port,
                client_id=f"{client_prefix}-{os.getpid()}",
                status_topic=PiTopics.STATUS,
            ),
            on_message=self._on_mqtt_message,
            on_connection_change=self._on_mqtt_connection,
        )
        self._database = PiDatabase(cfg.database_path)
        self._database.migrate()
        self._spotify = create_spotify(
            cfg,
            plays=SpotifyPlayService(self._database),
            publisher=self._mqtt,
            is_pc_online=lambda: self._device.context.pc_online,
            on_update=self._show_spotify,
            on_feedback=self._show_feedback,
        )
        self._spotify_app = SpotifyApp(self._spotify)
        self._device = GizmoDevice(
            registry=create_registry(self._spotify_app),
            display=display,
            inputs=inputs,
            publisher=self._mqtt,
            profiles=ProfileManager(ProfileService(self._database), self._mqtt),
        )
        climate = ClimateMonitor(self._mqtt, on_change=self._spotify.set_climate)
        self._env_poller = EnvironmentPoller(
            sensor=env_sensor, on_reading=climate.update, interval_s=cfg.sensor_interval_s
        )
        if self._sim is not None:
            self._sim.set_env_change_callback(self._env_poller.trigger)
        self._router = MqttRouter((*self._device.routes(), *self._spotify.routes()))

    def run(self) -> None:
        self._device.start()
        self._spotify.start()
        self._mqtt.start(self._router.topics)
        self._env_poller.start()
        try:
            if self._sim is not None:
                self._sim.run_mainloop()
            else:
                stop_event = threading.Event()
                signal.signal(signal.SIGINT, lambda *_: stop_event.set())
                signal.signal(signal.SIGTERM, lambda *_: stop_event.set())
                block_until(stop_event)
        finally:
            self._env_poller.stop()
            self._env_sensor.close()
            self._mqtt.stop()
            self._spotify.stop()
            self._device.stop()
            self._database.close()
            self._display.close()

    def _on_mqtt_message(self, topic: str, payload: str) -> None:
        self._device.post(CallbackEvent(lambda: self._router.dispatch(topic, payload)))

    def _on_mqtt_connection(self, connected: bool) -> None:
        self._device.post(MqttLinkEvent(connected))
        if connected:
            # What was published while disconnected never reached the PC.
            self._spotify.announce_account()
            self._env_poller.trigger()

    def _show_spotify(self, update: SpotifyUpdate) -> None:
        show = partial(self._spotify_app.show, update, self._device.context)
        self._device.post(CallbackEvent(show))

    def _show_feedback(self, feedback: FeedbackPayload) -> None:
        self._device.post(CallbackEvent(partial(self._device.show_feedback, feedback)))


def main() -> None:
    cfg = parse_args()
    logging.basicConfig(
        level=getattr(logging, cfg.log_level, logging.INFO),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    # One line per request would drown everything else: Spotify is asked every few seconds.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    cfg.data_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    PiApplication(cfg).run()


def main_sim() -> None:
    sys.argv = [sys.argv[0], "--sim", *sys.argv[1:]]
    main()


if __name__ == "__main__":
    main()
    sys.exit(0)
