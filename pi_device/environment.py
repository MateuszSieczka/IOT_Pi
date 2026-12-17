import logging
import threading
from typing import Final

from pi_device.hardware.base import EnvironmentReading, EnvironmentSensorBackend
from shared.mqtt_client import MqttPublisher
from shared.mqtt_topics import PiOwner, PiTopics
from shared.protocol import EnvironmentPayload

logger = logging.getLogger(__name__)

DEFAULT_POLL_INTERVAL_S: Final[float] = 30.0


class EnvironmentPoller:
    """Periodically reads ambient sensors on a background thread and publishes MQTT telemetry."""

    def __init__(
        self,
        sensor: EnvironmentSensorBackend,
        publisher: MqttPublisher[PiOwner],
        interval_s: float = DEFAULT_POLL_INTERVAL_S,
    ) -> None:
        self._sensor = sensor
        self._publisher = publisher
        self._interval_s = max(1.0, interval_s)

        self._stop_event = threading.Event()
        self._wake_event = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._stop_event.clear()
        self._wake_event.clear()
        self._thread = threading.Thread(
            target=self._run,
            name="gizmo-env-sensor",
            daemon=True,
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        self._wake_event.set()
        if self._thread is not None:
            self._thread.join(timeout=2.0)

    def trigger(self) -> None:
        """Wake the poller thread immediately to perform a fresh read."""
        self._wake_event.set()

    def poll_once(self) -> EnvironmentReading | None:
        """Read the environment sensor once and publish all three measurements over MQTT."""
        try:
            reading = self._sensor.read()
        except (OSError, ValueError) as exc:
            logger.warning("Environment sensor read failed: %s", exc)
            return None
        except Exception:
            logger.exception("Unexpected environment sensor error")
            return None

        payload = EnvironmentPayload(
            temperature_c=reading.temperature_c,
            pressure_hpa=reading.pressure_hpa,
            humidity_pct=reading.humidity_pct,
        )
        self._publisher.publish(PiTopics.ENVIRONMENT, payload)
        return reading

    def _run(self) -> None:
        while not self._stop_event.is_set():
            self._wake_event.clear()
            self.poll_once()
            self._wake_event.wait(timeout=self._interval_s)
