from abc import ABC, abstractmethod
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Final, Protocol, TypeAlias

from PIL import Image

from pi_device.color import RgbColor
from pi_device.input_events import InputEvent

InputCallback: TypeAlias = Callable[[InputEvent], None]

OLED_WIDTH: Final[int] = 96
OLED_HEIGHT: Final[int] = 64


class DisplayBackend(ABC):
    @abstractmethod
    def show(self, image: Image.Image) -> None: ...

    @abstractmethod
    def close(self) -> None: ...


class InputBackend(ABC):
    @abstractmethod
    def start(self, on_event: InputCallback) -> None: ...

    @abstractmethod
    def stop(self) -> None: ...


class LedBackend(ABC):
    @abstractmethod
    def set_blue(self, index: int, brightness: float) -> None: ...

    @abstractmethod
    def set_strip(self, colors: Sequence[RgbColor]) -> None: ...

    @abstractmethod
    def clear(self) -> None: ...


class NullLedBackend(LedBackend):
    """No-op LED stub for MVP (avoids sudo requirement for WS2812)."""

    def set_blue(self, index: int, brightness: float) -> None:
        pass

    def set_strip(self, colors: Sequence[RgbColor]) -> None:
        pass

    def clear(self) -> None:
        pass


@dataclass(frozen=True, slots=True)
class EnvironmentReading:
    """Atomic snapshot of ambient environment measurements."""

    temperature_c: float
    pressure_hpa: float
    humidity_pct: float


class TemperatureSensor(Protocol):
    def get_temperature(self) -> float: ...


class PressureSensor(Protocol):
    def get_pressure(self) -> float: ...


class HumiditySensor(Protocol):
    def get_humidity(self) -> float: ...


class EnvironmentSensorBackend(ABC):
    @abstractmethod
    def get_temperature(self) -> float: ...

    @abstractmethod
    def get_pressure(self) -> float: ...

    @abstractmethod
    def get_humidity(self) -> float: ...

    @abstractmethod
    def read(self) -> EnvironmentReading: ...

    def close(self) -> None:
        """Release any underlying hardware resources."""


class CompositeEnvironmentSensor(EnvironmentSensorBackend):
    """Composes separate temperature, pressure, and humidity sensors into one backend."""

    def __init__(
        self,
        *,
        temperature: TemperatureSensor,
        pressure: PressureSensor,
        humidity: HumiditySensor,
    ) -> None:
        self._temperature = temperature
        self._pressure = pressure
        self._humidity = humidity

    def get_temperature(self) -> float:
        return self._temperature.get_temperature()

    def get_pressure(self) -> float:
        return self._pressure.get_pressure()

    def get_humidity(self) -> float:
        return self._humidity.get_humidity()

    def read(self) -> EnvironmentReading:
        return EnvironmentReading(
            temperature_c=self.get_temperature(),
            pressure_hpa=self.get_pressure(),
            humidity_pct=self.get_humidity(),
        )

    def close(self) -> None:
        seen: set[int] = set()
        for sensor in (self._temperature, self._pressure, self._humidity):
            if id(sensor) in seen:
                continue
            seen.add(id(sensor))
            close_fn = getattr(sensor, "close", None)
            if callable(close_fn):
                close_fn()
