import threading
from typing import Protocol

from pi_device.hardware.base import EnvironmentSensorBackend
from shared.protocol import EnvironmentPayload


class _Bme280Sample(Protocol):
    @property
    def temperature(self) -> float: ...

    @property
    def pressure(self) -> float: ...

    @property
    def humidity(self) -> float: ...


class _ClosableBus(Protocol):
    def close(self) -> None: ...


class _Bme280Driver(Protocol):
    def load_calibration_params(self, bus: _ClosableBus, address: int) -> object: ...

    def sample(
        self, bus: _ClosableBus, address: int, compensation_params: object
    ) -> _Bme280Sample: ...


class Bme280Sensor(EnvironmentSensorBackend):
    """I2C BME280 ambient sensor backend powered by RPi.bme280 + smbus2."""

    def __init__(
        self,
        bus: int,
        address: int,
        *,
        i2c: _ClosableBus | None = None,
        driver: _Bme280Driver | None = None,
    ) -> None:
        self._bus_number = bus
        self._address = address
        self._i2c: _ClosableBus | None = i2c
        self._owns_bus = i2c is None
        self._driver: _Bme280Driver | None = driver
        self._calibration: object | None = None
        self._lock = threading.Lock()

    def read(self) -> EnvironmentPayload:
        with self._lock:
            try:
                bus, driver, cal = self._ensure_initialized()
                sample = driver.sample(bus, self._address, cal)
            except OSError:
                self._reset_locked()
                raise
            return EnvironmentPayload(
                temperature_c=round(float(sample.temperature), 2),
                pressure_hpa=round(float(sample.pressure), 2),
                humidity_pct=round(float(sample.humidity), 2),
            )

    def close(self) -> None:
        with self._lock:
            self._reset_locked()

    def _ensure_initialized(self) -> tuple[_ClosableBus, _Bme280Driver, object]:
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
