import threading
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol, Self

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


@dataclass(frozen=True, slots=True)
class _Connection:
    bus: _ClosableBus
    calibration: object


class Bme280Sensor(EnvironmentSensorBackend):
    """I2C BME280 ambient sensor backend powered by RPi.bme280 + smbus2."""

    def __init__(
        self,
        address: int,
        open_bus: Callable[[], _ClosableBus],
        driver: _Bme280Driver,
    ) -> None:
        self._address = address
        self._open_bus = open_bus
        self._driver = driver
        self._connection: _Connection | None = None
        self._lock = threading.Lock()

    @classmethod
    def on_i2c(cls, bus: int, address: int) -> Self:
        import bme280
        from smbus2 import SMBus

        return cls(address=address, open_bus=lambda: SMBus(bus), driver=bme280)

    def read(self) -> EnvironmentPayload:
        with self._lock:
            try:
                conn = self._connect()
                sample = self._driver.sample(conn.bus, self._address, conn.calibration)
            except OSError:
                self._disconnect()
                raise
            return EnvironmentPayload(
                temperature_c=round(float(sample.temperature), 2),
                pressure_hpa=round(float(sample.pressure), 2),
                humidity_pct=round(float(sample.humidity), 2),
            )

    def close(self) -> None:
        with self._lock:
            self._disconnect()

    def _connect(self) -> _Connection:
        if self._connection is None:
            bus = self._open_bus()
            try:
                calibration = self._driver.load_calibration_params(bus, self._address)
            except BaseException:
                bus.close()
                raise
            self._connection = _Connection(bus, calibration)
        return self._connection

    def _disconnect(self) -> None:
        if self._connection is not None:
            try:
                self._connection.bus.close()
            finally:
                self._connection = None
