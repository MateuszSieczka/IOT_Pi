from abc import ABC, abstractmethod
from collections.abc import Callable
from typing import Final, TypeAlias

from PIL import Image

from pi_device.input_events import InputEvent
from shared.protocol import EnvironmentPayload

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


class EnvironmentSensorBackend(ABC):
    @abstractmethod
    def read(self) -> EnvironmentPayload:
        """Return the current conditions; raise OSError or ValueError when that fails."""

    def close(self) -> None:
        """Release any underlying hardware resources."""
