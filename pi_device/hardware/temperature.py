import logging
from pathlib import Path

from pi_device.hardware.base import EnvironmentReading, EnvironmentSensorBackend

logger = logging.getLogger(__name__)

DEFAULT_W1_ROOT = Path("/sys/bus/w1/devices")
DS18B20_MIN_C = -55.0
DS18B20_MAX_C = 125.0


def read_ds18b20_temperature(root: Path = DEFAULT_W1_ROOT) -> float:
    """Read ambient temperature in Celsius from the first DS18B20 1-Wire sysfs device."""
    sensor = next(iter(sorted(root.glob("28-*/w1_slave"))), None)
    if sensor is None:
        raise OSError("DS18B20 sensor not found")

    lines = sensor.read_text(encoding="utf-8").splitlines()
    if len(lines) < 2 or not lines[0].strip().endswith("YES"):
        raise ValueError("Invalid DS18B20 CRC reading")

    _, marker, value = lines[1].partition("t=")
    if not marker:
        raise ValueError("DS18B20 temperature field unavailable")

    temperature_c = int(value.strip()) / 1000.0
    if not (DS18B20_MIN_C <= temperature_c <= DS18B20_MAX_C):
        raise ValueError(f"DS18B20 reading out of range: {temperature_c}")
    return temperature_c


class Ds18b20Sensor(EnvironmentSensorBackend):
    """Environment sensor backend backed by a 1-Wire DS18B20 probe."""

    def __init__(self, root: Path = DEFAULT_W1_ROOT) -> None:
        self._root = root

    def read(self) -> EnvironmentReading:
        try:
            temp_c = read_ds18b20_temperature(self._root)
        except (OSError, ValueError) as exc:
            logger.warning("DS18B20 read failed: %s", exc)
            return EnvironmentReading()
        return EnvironmentReading(temperature_c=temp_c)
