from typing import Protocol

from shared.spotify_protocol import SpotifyAccountPayload, SpotifyFinishLoginCmd


class SpotifyAccountError(RuntimeError):
    """The account operation is not possible now; the message is meant for the user."""


class PcOfflineError(SpotifyAccountError):
    """There is no computer to log in on."""

    def __init__(self) -> None:
        super().__init__("PC offline")


class SpotifyAccount(Protocol):
    """Spotify account linked to Gizmo. It is used only on the Spotify worker thread."""

    def status(self) -> SpotifyAccountPayload: ...

    def restore(self) -> None:
        """Log in with what was stored before the restart, if anything."""

    def set_client_id(self, client_id: str | None) -> None:
        """Use another Spotify application; the current login does not work with it."""

    def connect(self) -> None:
        """Start a login, which the user finishes in the browser on the PC."""

    def finish_login(self, answer: SpotifyFinishLoginCmd) -> None:
        """Finish the login with what Spotify answered to the browser."""

    def disconnect(self) -> None:
        """Log out, keeping what Gizmo has learned about the account."""

    def remove(self) -> None:
        """Log out and delete everything stored about the account."""
