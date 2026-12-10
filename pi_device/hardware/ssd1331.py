from luma.core.interface.serial import spi
from luma.oled.device import ssd1331
from PIL import Image

from pi_device.config import PinMap
from pi_device.hardware.base import DisplayBackend


class SSD1331Display(DisplayBackend):
    """SSD1331 96x64 SPI OLED backend powered by luma.oled (without GPIO 18 BL conflict)."""

    def __init__(self, pins: PinMap, spi_speed_hz: int = 4_000_000) -> None:
        serial = spi(
            port=pins.oled_spi_bus,
            device=pins.oled_spi_device,
            bus_speed_hz=spi_speed_hz,
            gpio_DC=pins.oled_dc,
            gpio_RST=pins.oled_rst,
        )
        self._device = ssd1331(serial)

    def show(self, image: Image.Image) -> None:
        """Display a 96x64 RGB Pillow frame on the SSD1331 OLED."""
        if image.size != self._device.size:
            raise ValueError(f"Expected {self._device.size} image, got {image.size}")
        self._device.display(image.convert("RGB"))

    def close(self) -> None:
        self._device.cleanup()
