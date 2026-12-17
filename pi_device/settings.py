import logging
from pathlib import Path

from pydantic import BaseModel, ConfigDict, ValidationError

from pi_device.files import write_private_file

logger = logging.getLogger(__name__)


class PiSettings(BaseModel):
    """Choices of the user that Gizmo keeps between restarts."""

    model_config = ConfigDict(frozen=True)

    spotify_client_id: str | None = None


class SettingsFile:
    def __init__(self, path: Path) -> None:
        self._path = path

    def load(self) -> PiSettings:
        try:
            return PiSettings.model_validate_json(self._path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return PiSettings()
        except ValidationError:
            logger.warning("Ignoring damaged settings in %s", self._path)
            return PiSettings()

    def save(self, settings: PiSettings) -> None:
        write_private_file(self._path, settings.model_dump_json(indent=2))
