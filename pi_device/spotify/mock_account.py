from collections.abc import Callable

from pi_device.services import SpotifyPlayService
from pi_device.spotify.account import PcOfflineError, SpotifyAccountError
from pi_device.spotify.client import SpotifyClient
from pi_device.spotify.mock_client import MockSpotifyClient
from shared.spotify_protocol import (
    SpotifyAccountPayload,
    SpotifyAccountState,
    SpotifyFinishLoginCmd,
)


class MockSpotifyAccount:
    """Simulated account; like the real one, it can be logged in only with the PC around."""

    def __init__(
        self,
        client: MockSpotifyClient,
        *,
        is_linked: bool,
        is_pc_online: Callable[[], bool],
        plays: SpotifyPlayService,
        set_client: Callable[[SpotifyClient | None], None],
        on_change: Callable[[], None],
    ) -> None:
        self._client = client
        self._is_linked = is_linked
        self._is_pc_online = is_pc_online
        self._plays = plays
        self._set_client = set_client
        self._on_change = on_change

    def status(self) -> SpotifyAccountPayload:
        linked = self._is_linked
        return SpotifyAccountPayload(
            state=SpotifyAccountState.CONNECTED if linked else SpotifyAccountState.DISCONNECTED,
            display_name=self._client.get_user().display_name if linked else None,
            simulated=True,
        )

    def restore(self) -> None:
        self._set_client(self._client if self._is_linked else None)

    def connect(self) -> None:
        if not self._is_pc_online():
            raise PcOfflineError
        self._link(True)

    def finish_login(self, answer: SpotifyFinishLoginCmd) -> None:
        raise SpotifyAccountError("The simulated account has no login page")

    def disconnect(self) -> None:
        self._link(False)

    def remove(self) -> None:
        self._link(False)
        self._plays.delete_for_user(user_id=self._client.get_user().id)

    def _link(self, is_linked: bool) -> None:
        self._is_linked = is_linked
        self.restore()
        self._on_change()
