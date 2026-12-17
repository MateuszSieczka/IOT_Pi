import argparse
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path

from pi_device.spotify.mock_client import SpotifyMockScenario
from shared.mqtt_client import DEFAULT_BROKER_HOST, DEFAULT_BROKER_PORT


def default_data_dir() -> Path:
    """Return the per-user directory for what Gizmo remembers."""
    if sys.platform == "win32":
        # The simulator; the PC app uses the parent directory.
        return Path(os.environ["LOCALAPPDATA"]) / "Gizmo" / "simulator"
    base = os.environ.get("XDG_DATA_HOME")
    return (Path(base) if base else Path.home() / ".local" / "share") / "gizmo"


@dataclass(frozen=True, slots=True)
class PinMap:
    button_red: int = 5
    button_green: int = 6
    encoder_left: int = 17
    encoder_right: int = 27
    oled_rst: int = 24
    oled_dc: int = 7
    oled_spi_bus: int = 1
    oled_spi_device: int = 2


@dataclass(frozen=True, slots=True)
class PiConfig:
    broker_host: str = DEFAULT_BROKER_HOST
    broker_port: int = DEFAULT_BROKER_PORT
    sim: bool = False
    log_level: str = "INFO"
    sensor_interval_s: float = 30.0
    bme280_bus: int = 1
    bme280_address: int = 0x76
    pins: PinMap = PinMap()
    data_dir: Path = field(default_factory=default_data_dir)
    spotify_mock: SpotifyMockScenario | None = None

    @property
    def database_path(self) -> Path:
        return self.data_dir / "gizmo.db"

    @property
    def spotify_login_path(self) -> Path:
        return self.data_dir / "spotify_login.json"


def parse_args(argv: list[str] | None = None) -> PiConfig:
    defaults = PiConfig()
    parser = argparse.ArgumentParser(description="Gizmo Raspberry Pi device")
    parser.add_argument("--broker", default=defaults.broker_host, help="MQTT broker host")
    parser.add_argument("--port", type=int, default=defaults.broker_port, help="MQTT broker port")
    parser.add_argument("--sim", action="store_true", help="Run desktop Tkinter simulator")
    parser.add_argument("--log-level", default=defaults.log_level, help="Logging level")
    parser.add_argument(
        "--sensor-interval",
        type=float,
        default=defaults.sensor_interval_s,
        help="Environment sensor publish interval in seconds",
    )
    parser.add_argument(
        "--i2c-bus", type=int, default=defaults.bme280_bus, help="I2C bus number for BME280"
    )
    parser.add_argument(
        "--bme280-address",
        type=lambda value: int(value, 0),
        default=defaults.bme280_address,
        help="BME280 I2C address (e.g. 0x76 or 0x77)",
    )
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=defaults.data_dir,
        help="Directory for the database and the Spotify login",
    )
    parser.add_argument(
        "--spotify-mock",
        type=SpotifyMockScenario,
        choices=list(SpotifyMockScenario),
        nargs="?",
        const=SpotifyMockScenario.READY,
        help="Use a simulated Spotify instead of the real one, in the given scenario",
    )
    args = parser.parse_args(argv)
    return PiConfig(
        broker_host=args.broker,
        broker_port=args.port,
        sim=args.sim,
        log_level=args.log_level.upper(),
        sensor_interval_s=args.sensor_interval,
        bme280_bus=args.i2c_bus,
        bme280_address=args.bme280_address,
        data_dir=args.data_dir,
        spotify_mock=args.spotify_mock,
    )
