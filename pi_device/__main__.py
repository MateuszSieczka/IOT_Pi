from __future__ import annotations

import logging
import os
import signal
import sys
import threading
from typing import TYPE_CHECKING

from pi_device.apps import create_default_registry
from pi_device.config import PiConfig, parse_args
from pi_device.device import CallbackEvent, GizmoDevice, MqttLinkEvent
from pi_device.environment import EnvironmentPoller
from pi_device.hardware import (
    DisplayBackend,
    EnvironmentSensorBackend,
    InputBackend,
    NullLedBackend,
)
from shared.mqtt_client import MqttBrokerConfig, MqttClient, MqttRouter
from shared.mqtt_topics import PiOwner, PiTopics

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
            env_sensor = Bme280Sensor(bus=cfg.bme280_bus, address=cfg.bme280_address)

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
        self._device = GizmoDevice(
            registry=create_default_registry(),
            display=display,
            inputs=inputs,
            leds=NullLedBackend(),
            publisher=self._mqtt,
        )
        self._env_poller = EnvironmentPoller(
            sensor=env_sensor,
            publisher=self._mqtt,
            interval_s=cfg.sensor_interval_s,
        )
        if self._sim is not None:
            self._sim.set_env_change_callback(self._env_poller.trigger)
        self._router = MqttRouter(self._device.routes())

    def run(self) -> None:
        self._device.start()
        self._mqtt.start(self._router.topics)
        self._env_poller.start()
        try:
            if self._sim is not None:
                self._sim.run_mainloop(on_close=lambda: None)
            else:
                stop_event = threading.Event()
                signal.signal(signal.SIGINT, lambda *_: stop_event.set())
                signal.signal(signal.SIGTERM, lambda *_: stop_event.set())
                while not stop_event.wait(timeout=0.5):
                    pass
        finally:
            self._env_poller.stop()
            self._env_sensor.close()
            self._mqtt.stop()
            self._device.stop()
            self._display.close()

    def _on_mqtt_message(self, topic: str, payload: str) -> None:
        self._device.post(CallbackEvent(lambda: self._router.dispatch(topic, payload)))

    def _on_mqtt_connection(self, connected: bool) -> None:
        self._device.post(MqttLinkEvent(connected))


def main() -> None:
    cfg = parse_args()
    logging.basicConfig(
        level=getattr(logging, cfg.log_level, logging.INFO),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    PiApplication(cfg).run()


def main_sim() -> None:
    sys.argv = [sys.argv[0], "--sim", *sys.argv[1:]]
    main()


if __name__ == "__main__":
    main()
    sys.exit(0)
