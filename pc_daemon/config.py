import argparse
import json
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from pc_daemon.models import SpotifyMockScenario
from pc_daemon.paths import default_config_path, default_db_path, default_log_path
from pc_daemon.version import APP_NAME, get_app_version


class _BrokerSection(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    host: str = Field(min_length=1)
    port: int = Field(default=1883, ge=1, le=65535)


class _SpotifySection(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    client_id: str | None = None
    mock: bool = False

    @field_validator("client_id")
    @classmethod
    def _empty_to_none(cls, value: str | None) -> str | None:
        return value or None


class _GizmoTomlConfig(BaseModel):
    broker: _BrokerSection | None = None
    spotify: _SpotifySection | None = None


@dataclass(frozen=True, slots=True)
class SpotifyConfig:
    client_id: str | None = None
    mock: bool = False


@dataclass(frozen=True, slots=True)
class DaemonConfig:
    broker_host: str = "127.0.0.1"
    broker_port: int = 1883
    api_host: str = "127.0.0.1"
    api_port: int = 8765
    db_path: Path = field(default_factory=default_db_path)
    config_path: Path = field(default_factory=default_config_path)
    log_path: Path = field(default_factory=default_log_path)
    headless: bool = False
    browser: bool = False
    start_minimized: bool = False
    spotify_client_id: str | None = None
    spotify_mock: SpotifyMockScenario | None = None
    log_level: str = "INFO"

    @property
    def database_url(self) -> str:
        return f"sqlite:///{self.db_path.resolve().as_posix()}"

    @property
    def dashboard_url(self) -> str:
        return f"http://{self.api_host}:{self.api_port}"


def _load_toml_config(path: Path) -> _GizmoTomlConfig:
    if not path.is_file():
        return _GizmoTomlConfig()
    try:
        with path.open("rb") as fh:
            return _GizmoTomlConfig.model_validate(tomllib.load(fh))
    except (tomllib.TOMLDecodeError, ValidationError):
        return _GizmoTomlConfig()


def _write_toml_config(path: Path, cfg: _GizmoTomlConfig) -> None:
    sections: list[str] = []
    if cfg.broker is not None:
        sections.append(
            f"[broker]\nhost = {json.dumps(cfg.broker.host)}\nport = {cfg.broker.port}"
        )
    if cfg.spotify is not None:
        lines = ["[spotify]"]
        if cfg.spotify.client_id is not None:
            lines.append(f"client_id = {json.dumps(cfg.spotify.client_id)}")
        lines.append(f"mock = {'true' if cfg.spotify.mock else 'false'}")
        sections.append("\n".join(lines))

    path.parent.mkdir(parents=True, exist_ok=True)
    content = "\n\n".join(sections) + ("\n" if sections else "")
    path.write_text(content, encoding="utf-8")


def load_broker_config(path: Path) -> tuple[str, int] | None:
    """Read saved MQTT broker host/port from gizmo.toml, if present."""
    cfg = _load_toml_config(path)
    if cfg.broker is None:
        return None
    return cfg.broker.host, cfg.broker.port


def save_broker_config(path: Path, host: str, port: int) -> None:
    """Persist MQTT broker host/port to gizmo.toml while preserving other sections."""
    clean_host = host.strip()
    if not clean_host:
        raise ValueError("Broker host cannot be empty")
    existing = _load_toml_config(path)
    updated = existing.model_copy(update={"broker": _BrokerSection(host=clean_host, port=port)})
    _write_toml_config(path, updated)


def load_spotify_config(path: Path) -> SpotifyConfig:
    """Read saved Spotify settings from gizmo.toml, defaulting when absent."""
    cfg = _load_toml_config(path)
    if cfg.spotify is None:
        return SpotifyConfig()
    return SpotifyConfig(client_id=cfg.spotify.client_id, mock=cfg.spotify.mock)


def save_spotify_config(path: Path, config: SpotifyConfig) -> None:
    """Persist the whole [spotify] section to gizmo.toml while preserving other sections.

    To change a single setting, apply dataclasses.replace() to load_spotify_config().
    """
    existing = _load_toml_config(path)
    updated = existing.model_copy(
        update={"spotify": _SpotifySection(client_id=config.client_id, mock=config.mock)}
    )
    _write_toml_config(path, updated)


def parse_args(argv: list[str] | None = None) -> DaemonConfig:
    """Parse CLI flags, overriding saved gizmo.toml settings when provided."""
    parser = argparse.ArgumentParser(description="Gizmo PC daemon")
    parser.add_argument(
        "--version",
        action="version",
        version=f"{APP_NAME} {get_app_version()}",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=default_config_path(),
        help="Config TOML path",
    )
    parser.add_argument(
        "--broker", default=None, help="MQTT broker IP/host (overrides config file)"
    )
    parser.add_argument("--port", type=int, default=None, help="MQTT broker port")
    parser.add_argument("--api-port", type=int, default=8765, help="Local Web UI / OpenAPI port")
    parser.add_argument(
        "--db",
        type=Path,
        default=default_db_path(),
        help="SQLite database path",
    )
    parser.add_argument(
        "--log-file",
        type=Path,
        default=default_log_path(),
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
    parser.add_argument(
        "--spotify-mock",
        choices=[scenario.value for scenario in SpotifyMockScenario],
        nargs="?",
        const=SpotifyMockScenario.READY.value,
        help="Use an in-memory Spotify account instead of the real one, in the given scenario",
    )
    parser.add_argument("--log-level", default="INFO", help="Logging level")
    args = parser.parse_args(argv)

    saved_broker = load_broker_config(args.config)
    saved_spotify = load_spotify_config(args.config)
    broker_host = (
        args.broker if args.broker is not None else (saved_broker[0] if saved_broker else "127.0.0.1")
    )
    broker_port = (
        args.port if args.port is not None else (saved_broker[1] if saved_broker else 1883)
    )
    spotify_mock = SpotifyMockScenario.READY if saved_spotify.mock else None
    if args.spotify_mock is not None:
        spotify_mock = SpotifyMockScenario(args.spotify_mock)

    return DaemonConfig(
        broker_host=broker_host,
        broker_port=broker_port,
        api_port=args.api_port,
        db_path=args.db,
        config_path=args.config,
        log_path=args.log_file,
        headless=args.headless,
        browser=args.browser,
        start_minimized=args.start_minimized,
        spotify_client_id=saved_spotify.client_id,
        spotify_mock=spotify_mock,
        log_level=args.log_level.upper(),
    )
