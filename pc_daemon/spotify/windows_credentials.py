import logging
from typing import Final

import pywintypes
import win32cred
from pydantic import ValidationError

from pc_daemon.spotify.credentials import SpotifyCredentials

logger = logging.getLogger(__name__)

DEFAULT_TARGET_NAME: Final[str] = "Gizmo/Spotify"
_ERROR_NOT_FOUND: Final[int] = 1168


class WindowsCredentialStore:
    """Keeps the login in Windows Credential Manager, encrypted for the current user.

    An entry holds at most 1280 characters, which is why access tokens are not stored here.
    """

    def __init__(self, target_name: str = DEFAULT_TARGET_NAME) -> None:
        self._target_name = target_name

    def load(self) -> SpotifyCredentials | None:
        try:
            entry = win32cred.CredRead(self._target_name, win32cred.CRED_TYPE_GENERIC)
        except pywintypes.error as exc:
            if exc.winerror != _ERROR_NOT_FOUND:
                logger.warning("Cannot read Spotify login: %s", exc.strerror)
            return None
        try:
            return SpotifyCredentials.model_validate_json(
                entry["CredentialBlob"].decode("utf-16-le")
            )
        except (UnicodeDecodeError, ValidationError):
            logger.warning("Ignoring damaged Spotify login in Credential Manager")
            return None

    def save(self, credentials: SpotifyCredentials) -> None:
        win32cred.CredWrite(
            {
                "Type": win32cred.CRED_TYPE_GENERIC,
                "TargetName": self._target_name,
                "UserName": credentials.display_name,
                "CredentialBlob": credentials.model_dump_json(),
                "Persist": win32cred.CRED_PERSIST_LOCAL_MACHINE,
                "Comment": "Spotify account linked to Gizmo",
            },
            0,
        )

    def delete(self) -> None:
        try:
            win32cred.CredDelete(self._target_name, win32cred.CRED_TYPE_GENERIC)
        except pywintypes.error as exc:
            if exc.winerror != _ERROR_NOT_FOUND:
                raise
