import math
import threading
from typing import Any, Final, Protocol

from pi_device.hardware.base import EnvironmentReading, EnvironmentSensorBackend

DEFAULT_BME280_BUS: Final[int] = 1
DEFAULT_BME280_ADDRESS: Final[int] = 0x76

BME280_MIN_TEMP_C: Final[float] = -40.0
BME280_MAX_TEMP_C: Final[float] = 85.0
BME280_MIN_PRESSURE_HPA: Final[float] = 300.0
BME280_MAX_PRESSURE_HPA: Final[float] = 1100.0
BME280_MIN_HUMIDITY_PCT: Final[float] = 0.0
BME280_MAX_HUMIDITY_PCT: Final[float] = 100.0


class _Bme280Sample(Protocol):
    @property
    def temperature(self) -> float: ...

    @property
    def pressure(self) -> float: ...

    @property
    def humidity(self) -> float: ...


class _Bme280Driver(Protocol):
    def load_calibration_params(self, bus: Any, address: int) -> Any: ...

    def sample(self, bus: Any, address: int, compensation_params: Any) -> _Bme280Sample: ...


class _ClosableBus(Protocol):
    def close(self) -> None: ...


def _validate_reading(temperature_c: float, pressure_hpa: float, humidity_pct: float) -> EnvironmentReading:
    if not (
        math.isfinite(temperature_c)
        and math.isfinite(pressure_hpa)
        and math.isfinite(humidity_pct)
    ):
        raise ValueError("BME280 produced non-finite measurement")
    if not (BME280_MIN_TEMP_C <= temperature_c <= BME280_MAX_TEMP_C):
        raise ValueError(f"BME280 temperature out of range: {temperature_c:.2f}C")
    if not (BME280_MIN_PRESSURE_HPA <= pressure_hpa <= BME280_MAX_PRESSURE_HPA):
        raise ValueError(f"BME280 pressure out of range: {pressure_hpa:.2f} hPa")
    if not (BME280_MIN_HUMIDITY_PCT <= humidity_pct <= BME280_MAX_HUMIDITY_PCT):
        raise ValueError(f"BME280 humidity out of range: {humidity_pct:.2f}%")

    return EnvironmentReading(
        temperature_c=round(temperature_c, 2),
        pressure_hpa=round(pressure_hpa, 2),
        humidity_pct=round(humidity_pct, 2),
    )


class Bme280Sensor(EnvironmentSensorBackend):
    """I2C BME280 ambient sensor backend powered by RPi.bme280 + smbus2."""

    def __init__(
        self,
        bus: int = DEFAULT_BME280_BUS,
        address: int = DEFAULT_BME280_ADDRESS,
        *,
        i2c: _ClosableBus | None = None,
        driver: _Bme280Driver | None = None,
    ) -> None:
        self._bus_number = bus
        self._address = address
        self._i2c: _ClosableBus | None = i2c
        self._owns_bus = i2c is None
        self._driver: _Bme280Driver | None = driver
        self._calibration: Any | None = None
        self._lock = threading.Lock()

    def get_temperature(self) -> float:
        return self.read().temperature_c

    def get_pressure(self) -> float:
        return self.read().pressure_hpa

    def get_humidity(self) -> float:
        return self.read().humidity_pct

    def read(self) -> EnvironmentReading:
        with self._lock:
            try:
                bus, driver, cal = self._ensure_initialized()
                sample = driver.sample(bus, self._address, cal)
            except OSError:
                self._reset_locked()
                raise
            return _validate_reading(
                float(sample.temperature),
                float(sample.pressure),
                float(sample.humidity),
            )

    def close(self) -> None:
        with self._lock:
            self._reset_locked()

    def _ensure_initialized(self) -> tuple[_ClosableBus, _Bme280Driver, Any]:
        if self._driver is None:
            import bme280

            self._driver = bme280
        if self._i2c is None:
            from smbus2 import SMBus

            self._i2c = SMBus(self._bus_number)
        if self._calibration is None:
            self._calibration = self._driver.load_calibration_params(self._i2c, self._address)
        return self._i2c, self._driver, self._calibration

    def _reset_locked(self) -> None:
        self._calibration = None
        if self._owns_bus and self._i2c is not None:
            try:
                self._i2c.close()
            finally:
                self._i2c = None
