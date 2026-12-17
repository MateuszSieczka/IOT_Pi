from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Protocol

from pc_daemon.errors import ConflictError


class SpotifyAccountError(ConflictError):
    """The account operation is not possible now."""


class SpotifyAccountState(StrEnum):
    NOT_CONFIGURED = "not_configured"
    DISCONNECTED = "disconnected"
    LOGIN_EXPIRED = "login_expired"
    CONNECTED = "connected"


@dataclass(frozen=True, slots=True)
class SpotifyAccountStatus:
    state: SpotifyAccountState
    redirect_uri: str
    client_id: str | None = None
    display_name: str | None = None
    login_valid_until: datetime | None = None
    simulated: bool = False


class SpotifyAccount(Protocol):
    """Spotify account linked to this daemon."""

    def get_status(self) -> SpotifyAccountStatus: ...

    def set_client_id(self, client_id: str | None) -> None:
        """Use another Spotify application; the current login does not work with it."""

    def connect(self) -> None:
        """Open the Spotify login page in the system browser."""

    def complete_login(self, *, state: str, code: str | None, error: str | None) -> None:
        """Finish the login with what Spotify put in the redirect address."""

    def disconnect(self) -> None:
        """Log out, keeping what Gizmo has learned about the account."""

    def remove(self) -> None:
        """Log out and delete everything stored about the account."""
