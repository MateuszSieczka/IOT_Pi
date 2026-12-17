import logging
import threading
from collections.abc import Callable

from pi_device.hardware.base import EnvironmentSensorBackend
from shared.protocol import EnvironmentPayload
from shared.threads import THREAD_STOP_TIMEOUT_S

logger = logging.getLogger(__name__)


class EnvironmentPoller:
    """Periodically reads ambient sensors on a background thread."""

    def __init__(
        self,
        sensor: EnvironmentSensorBackend,
        on_reading: Callable[[EnvironmentPayload], None],
        interval_s: float,
    ) -> None:
        self._sensor = sensor
        self._on_reading = on_reading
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
            self._thread.join(timeout=THREAD_STOP_TIMEOUT_S)

    def trigger(self) -> None:
        """Wake the poller thread immediately to perform a fresh read."""
        self._wake_event.set()

    def poll_once(self) -> None:
        """Read the sensor once; a failed reading is skipped."""
        try:
            reading = self._sensor.read()
        except (OSError, ValueError) as exc:
            logger.warning("Environment sensor read failed: %s", exc)
            return
        except Exception:
            logger.exception("Unexpected environment sensor error")
            return

        self._on_reading(reading)

    def _run(self) -> None:
        while not self._stop_event.is_set():
            self._wake_event.clear()
            self.poll_once()
            self._wake_event.wait(timeout=self._interval_s)
