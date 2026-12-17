import logging
from datetime import datetime
from pathlib import Path
from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from pi_device.files import write_private_file

logger = logging.getLogger(__name__)


class SpotifyCredentials(BaseModel):
    """Everything needed to act for a logged-in account after a restart."""

    model_config = ConfigDict(frozen=True)

    client_id: str
    refresh_token: str = Field(repr=False)
    authorized_at: datetime
    user_id: str
    display_name: str


class CredentialStore(Protocol):
    def load(self) -> SpotifyCredentials | None: ...

    def save(self, credentials: SpotifyCredentials) -> None: ...

    def delete(self) -> None: ...


class FileCredentialStore:
    """Keeps the login in a file that only the system user running Gizmo can read.

    It is not encrypted: Gizmo starts without a password, so the key would have to lie next to
    the file.
    """

    def __init__(self, path: Path) -> None:
        self._path = path

    def load(self) -> SpotifyCredentials | None:
        try:
            return SpotifyCredentials.model_validate_json(self._path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return None
        except ValidationError:
            logger.warning("Ignoring damaged Spotify login in %s", self._path)
            return None

    def save(self, credentials: SpotifyCredentials) -> None:
        write_private_file(self._path, credentials.model_dump_json())

    def delete(self) -> None:
        self._path.unlink(missing_ok=True)
