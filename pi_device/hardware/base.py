from collections.abc import Callable, Sequence
from typing import Protocol

from PIL import Image

from pi_device.input_events import InputEvent

InputCallback = Callable[[InputEvent], None]
RgbColor = tuple[int, int, int]


class DisplayBackend(Protocol):
    def show(self, image: Image.Image) -> None: ...

    def close(self) -> None: ...


class InputBackend(Protocol):
    def start(self, on_event: InputCallback) -> None: ...

    def stop(self) -> None: ...


class LedBackend(Protocol):
    def set_blue(self, index: int, brightness: float) -> None: ...

    def set_strip(self, colors: Sequence[RgbColor]) -> None: ...

    def clear(self) -> None: ...


class NullLedBackend:
    """No-op LED stub for MVP (avoids sudo requirement for WS2812)."""

    def set_blue(self, index: int, brightness: float) -> None:
        pass

    def set_strip(self, colors: Sequence[RgbColor]) -> None:
        pass

    def clear(self) -> None:
        pass
