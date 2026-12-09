import time

import numpy as np
from PIL import Image

from pi_device.config import PinMap
from pi_device.hardware.base import DisplayBackend

OLED_WIDTH = 96
OLED_HEIGHT = 64
SPI_CHUNK_SIZE = 4096

_INIT_COMMANDS: tuple[int, ...] = (
    0xAE,  # Display off
    0x81,
    0xFF,  # Contrast A
    0x82,
    0xFF,  # Contrast B
    0x83,
    0xFF,  # Contrast C
    0x87,
    0x06,  # Master current
    0x8A,
    0x64,  # Precharge speed A
    0x8B,
    0x78,  # Precharge speed B
    0x8C,
    0x64,  # Precharge speed C
    0xA0,
    0x72,  # Remap & RGB565 format
    0xA1,
    0x00,  # Start line
    0xA2,
    0x00,  # Display offset
    0xA4,  # Normal display
    0xA8,
    0x3F,  # Multiplex ratio
    0xAD,
    0x8E,  # Master config
    0xB0,
    0x00,  # Power save off
    0xB1,
    0x31,  # Phase period
    0xB3,
    0xF0,  # Clock divider
    0xBB,
    0x3A,  # Precharge voltage
    0xBE,
    0x3E,  # VCOMH voltage
    0x2E,  # Deactivate scrolling
    0xAF,  # Display on
)


class SSD1331Display(DisplayBackend):
    """Fast local SSD1331 96x64 SPI OLED driver without BL_PIN (GPIO 18) conflict."""

    def __init__(self, pins: PinMap, spi_speed_hz: int = 4_000_000) -> None:
        import spidev
        from RPi import GPIO

        self._gpio = GPIO
        self._pins = pins
        self._spi = spidev.SpiDev()
        self._spi.open(pins.oled_spi_bus, pins.oled_spi_device)
        self._spi.max_speed_hz = spi_speed_hz
        self._spi.mode = 0b00

        GPIO.setmode(GPIO.BCM)
        GPIO.setwarnings(False)
        GPIO.setup(pins.oled_rst, GPIO.OUT)
        GPIO.setup(pins.oled_dc, GPIO.OUT)
        GPIO.setup(pins.oled_cs, GPIO.OUT)
        GPIO.output(pins.oled_cs, GPIO.LOW)

        self._reset()
        self._write_commands(_INIT_COMMANDS)

    def show(self, image: Image.Image) -> None:
        """Convert 96x64 RGB image to RGB565 and stream to OLED in 4KB SPI chunks."""
        if image.size != (OLED_WIDTH, OLED_HEIGHT):
            raise ValueError(f"Expected {OLED_WIDTH}x{OLED_HEIGHT} image, got {image.size}")

        rgb = np.asarray(image.convert("RGB"), dtype=np.uint8)
        high = (rgb[..., 0] & 0xF8) | (rgb[..., 1] >> 5)
        low = ((rgb[..., 1] << 3) & 0xE0) | (rgb[..., 2] >> 3)
        payload = np.dstack((high, low)).ravel().tobytes()

        self._write_commands((0x15, 0, OLED_WIDTH - 1, 0x75, 0, OLED_HEIGHT - 1))
        self._gpio.output(self._pins.oled_dc, self._gpio.HIGH)
        for offset in range(0, len(payload), SPI_CHUNK_SIZE):
            self._spi.writebytes2(payload[offset : offset + SPI_CHUNK_SIZE])

    def close(self) -> None:
        try:
            self._write_commands((0xAE,))
        finally:
            self._spi.close()

    def _reset(self) -> None:
        self._gpio.output(self._pins.oled_rst, self._gpio.HIGH)
        time.sleep(0.05)
        self._gpio.output(self._pins.oled_rst, self._gpio.LOW)
        time.sleep(0.05)
        self._gpio.output(self._pins.oled_rst, self._gpio.HIGH)
        time.sleep(0.05)

    def _write_commands(self, cmds: tuple[int, ...]) -> None:
        self._gpio.output(self._pins.oled_dc, self._gpio.LOW)
        self._spi.writebytes(list(cmds))
