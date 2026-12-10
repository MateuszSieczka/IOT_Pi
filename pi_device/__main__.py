from __future__ import annotations

import logging
import os
import signal
import sys
import threading
from typing import TYPE_CHECKING

from pi_device.apps import create_default_registry
from pi_device.config import PiConfig, parse_args
from pi_device.device import GizmoDevice, MqttInboundEvent, MqttLinkEvent
from pi_device.hardware import DisplayBackend, InputBackend, NullLedBackend
from shared.mqtt_client import MqttBrokerConfig, MqttClient, MqttRouter
from shared.mqtt_topics import PcToPiDir, PiToPc, PiToPcDir

if TYPE_CHECKING:
    from pi_device.hardware.sim_backend import SimulatorHost


class PiApplication:
    """Composes and runs the Raspberry Pi terminal or desktop simulator."""

    def __init__(self, cfg: PiConfig) -> None:
        self._sim: SimulatorHost | None = None
        display: DisplayBackend
        inputs: InputBackend

        if cfg.sim:
            from pi_device.hardware.sim_backend import SimulatorHost as _SimulatorHost

            self._sim = _SimulatorHost()
            display = self._sim
            inputs = self._sim
        else:
            from pi_device.hardware.rpi_backend import RpiInputBackend
            from pi_device.hardware.ssd1331 import SSD1331Display

            display = SSD1331Display(cfg.pins)
            inputs = RpiInputBackend(
                cfg.pins, encoder_steps_per_detent=cfg.encoder_steps_per_detent
            )

        self._display = display
        client_prefix = "gizmo-pi-sim" if cfg.sim else "gizmo-pi-device"
        self._router: MqttRouter[PcToPiDir] = MqttRouter()
        self._mqtt: MqttClient[PiToPcDir, PcToPiDir] = MqttClient(
            config=MqttBrokerConfig(
                host=cfg.broker_host,
                port=cfg.broker_port,
                client_id=f"{client_prefix}-{os.getpid()}",
                status_topic=PiToPc.STATUS,
            ),
            router=self._router,
            on_message=self._on_mqtt_message,
            on_connection_change=self._on_mqtt_connection,
        )
        self._device = GizmoDevice(
            registry=create_default_registry(),
            display=display,
            inputs=inputs,
            leds=NullLedBackend(),
            publisher=self._mqtt,
            mqtt_router=self._router,
        )

    def run(self) -> None:
        self._device.start()
        self._mqtt.start()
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
            self._mqtt.stop()
            self._device.stop()
            self._display.close()

    def _on_mqtt_message(self, topic: str, payload: str) -> None:
        self._device.post(MqttInboundEvent(topic, payload))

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
