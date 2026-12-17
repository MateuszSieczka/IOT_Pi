from collections.abc import Callable

from pc_daemon.spotify.account import (
    SpotifyAccountError,
    SpotifyAccountState,
    SpotifyAccountStatus,
)
from pc_daemon.spotify.mock_client import MockSpotifyClient
from pc_daemon.storage import Database, delete_spotify_play_history


class MockSpotifyAccount:
    """Account of the in-memory Spotify backend; logging in needs no browser."""

    def __init__(
        self,
        client: MockSpotifyClient,
        *,
        redirect_uri: str,
        database: Database,
        on_change: Callable[[], None],
    ) -> None:
        self._client = client
        self._redirect_uri = redirect_uri
        self._database = database
        self._on_change = on_change

    def get_status(self) -> SpotifyAccountStatus:
        connected = self._client.is_authenticated()
        return SpotifyAccountStatus(
            state=SpotifyAccountState.CONNECTED if connected else SpotifyAccountState.DISCONNECTED,
            redirect_uri=self._redirect_uri,
            display_name=self._client.user.display_name if connected else None,
            simulated=True,
        )

    def set_client_id(self, client_id: str | None) -> None:
        raise SpotifyAccountError("The simulated account does not use a Client ID")

    def connect(self) -> None:
        self._client.set_authenticated(True)
        self._on_change()

    def complete_login(self, *, state: str, code: str | None, error: str | None) -> None:
        raise SpotifyAccountError("The simulated account has no login page")

    def disconnect(self) -> None:
        self._client.set_authenticated(False)
        self._on_change()

    def remove(self) -> None:
        self.disconnect()
        with self._database.transaction() as session:
            delete_spotify_play_history(session, spotify_user_id=self._client.user.id)
