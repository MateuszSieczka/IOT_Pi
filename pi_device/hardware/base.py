from abc import ABC, abstractmethod
from collections.abc import Callable, Sequence
from typing import TypeAlias

from PIL import Image

from pi_device.input_events import InputEvent

InputCallback: TypeAlias = Callable[[InputEvent], None]
RgbColor: TypeAlias = tuple[int, int, int]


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
