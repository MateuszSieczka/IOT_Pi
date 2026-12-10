import argparse
import json
import tomllib
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError


class _BrokerSection(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    host: str = Field(min_length=1)
    port: int = Field(default=1883, ge=1, le=65535)


class _GizmoTomlConfig(BaseModel):
    broker: _BrokerSection | None = None


@dataclass(frozen=True, slots=True)
class DaemonConfig:
    broker_host: str = "127.0.0.1"
    broker_port: int = 1883
    api_host: str = "127.0.0.1"
    api_port: int = 8765
    db_path: Path = Path("gizmo.db")
    config_path: Path = Path("gizmo.toml")
    headless: bool = False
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
            cfg = _GizmoTomlConfig.model_validate(tomllib.load(fh))
    except (tomllib.TOMLDecodeError, ValidationError):
        return None
    if cfg.broker is None:
        return None
    return cfg.broker.host, cfg.broker.port


def save_broker_config(path: Path, host: str, port: int) -> None:
    """Persist MQTT broker host/port to gizmo.toml."""
    clean_host = host.strip()
    if not clean_host:
        raise ValueError("Broker host cannot be empty")
    content = f"[broker]\nhost = {json.dumps(clean_host)}\nport = {port}\n"
    path.write_text(content, encoding="utf-8")


def parse_args(argv: list[str] | None = None) -> DaemonConfig:
    """Parse CLI flags, overriding saved gizmo.toml broker settings when provided."""
    parser = argparse.ArgumentParser(description="Gizmo PC daemon")
    parser.add_argument("--config", type=Path, default=Path("gizmo.toml"), help="Config TOML path")
    parser.add_argument(
        "--broker", default=None, help="MQTT broker IP/host (overrides config file)"
    )
    parser.add_argument("--port", type=int, default=None, help="MQTT broker port")
    parser.add_argument("--api-port", type=int, default=8765, help="Local Web UI / OpenAPI port")
    parser.add_argument("--db", type=Path, default=Path("gizmo.db"), help="SQLite database path")
    parser.add_argument("--headless", action="store_true", help="Run without system tray icon")
    parser.add_argument("--log-level", default="INFO", help="Logging level")
    args = parser.parse_args(argv)

    saved = load_broker_config(args.config)
    broker_host = args.broker if args.broker is not None else (saved[0] if saved else "127.0.0.1")
    broker_port = args.port if args.port is not None else (saved[1] if saved else 1883)

    return DaemonConfig(
        broker_host=broker_host,
        broker_port=broker_port,
        api_port=args.api_port,
        db_path=args.db,
        config_path=args.config,
        headless=args.headless,
        log_level=args.log_level.upper(),
    )
