import argparse
import json
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Annotated, TypeAlias

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from pc_daemon.paths import default_config_path, default_db_path, default_log_path
from pc_daemon.version import APP_NAME, get_app_version
from shared.mqtt_client import DEFAULT_BROKER_HOST, DEFAULT_BROKER_PORT

NetworkPort: TypeAlias = Annotated[int, Field(ge=1, le=65535)]


class _BrokerSection(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    host: str = Field(min_length=1)
    port: NetworkPort = DEFAULT_BROKER_PORT


class _GizmoTomlConfig(BaseModel):
    broker: _BrokerSection | None = None


@dataclass(frozen=True, slots=True)
class DaemonConfig:
    broker_host: str = DEFAULT_BROKER_HOST
    broker_port: int = DEFAULT_BROKER_PORT
    api_host: str = "127.0.0.1"
    api_port: int = 8765
    db_path: Path = field(default_factory=default_db_path)
    config_path: Path = field(default_factory=default_config_path)
    log_path: Path = field(default_factory=default_log_path)
    headless: bool = False
    browser: bool = False
    start_minimized: bool = False
    log_level: str = "INFO"

    @property
    def database_url(self) -> str:
        return f"sqlite:///{self.db_path.resolve().as_posix()}"

    @property
    def dashboard_url(self) -> str:
        return f"http://{self.api_host}:{self.api_port}"


def load_broker_config(path: Path) -> tuple[str, int] | None:
    """Read saved MQTT broker host/port from gizmo.toml, if present."""
    if not path.is_file():
        return None
    try:
        with path.open("rb") as fh:
            broker = _GizmoTomlConfig.model_validate(tomllib.load(fh)).broker
    except (tomllib.TOMLDecodeError, ValidationError):
        return None
    return (broker.host, broker.port) if broker is not None else None


def save_broker_config(path: Path, host: str, port: int) -> None:
    """Persist MQTT broker host/port to gizmo.toml."""
    clean_host = host.strip()
    if not clean_host:
        raise ValueError("Broker host cannot be empty")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        f"[broker]\nhost = {json.dumps(clean_host)}\nport = {port}\n", encoding="utf-8"
    )


def parse_args(argv: list[str] | None = None) -> DaemonConfig:
    """Parse CLI flags, overriding saved gizmo.toml settings when provided."""
    defaults = DaemonConfig()
    parser = argparse.ArgumentParser(description="Gizmo PC daemon")
    parser.add_argument(
        "--version",
        action="version",
        version=f"{APP_NAME} {get_app_version()}",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=defaults.config_path,
        help="Config TOML path",
    )
    parser.add_argument(
        "--broker", default=None, help="MQTT broker IP/host (overrides config file)"
    )
    parser.add_argument("--port", type=int, default=None, help="MQTT broker port")
    parser.add_argument(
        "--api-port", type=int, default=defaults.api_port, help="Local Web UI / OpenAPI port"
    )
    parser.add_argument(
        "--db",
        type=Path,
        default=defaults.db_path,
        help="SQLite database path",
    )
    parser.add_argument(
        "--log-file",
        type=Path,
        default=defaults.log_path,
        help="Log file path",
    )
    parser.add_argument(
        "--headless", action="store_true", help="Run without desktop window or system tray icon"
    )
    parser.add_argument(
        "--browser",
        action="store_true",
        help="Open dashboard in default web browser instead of native desktop window",
    )
    parser.add_argument(
        "--start-minimized",
        action="store_true",
        help="Start hidden in the system tray (for Windows startup)",
    )
    parser.add_argument("--log-level", default=defaults.log_level, help="Logging level")
    args = parser.parse_args(argv)

    saved_host, saved_port = load_broker_config(args.config) or (
        defaults.broker_host,
        defaults.broker_port,
    )
    return DaemonConfig(
        broker_host=args.broker if args.broker is not None else saved_host,
        broker_port=args.port if args.port is not None else saved_port,
        api_port=args.api_port,
        db_path=args.db,
        config_path=args.config,
        log_path=args.log_file,
        headless=args.headless,
        browser=args.browser,
        start_minimized=args.start_minimized,
        log_level=args.log_level.upper(),
    )
