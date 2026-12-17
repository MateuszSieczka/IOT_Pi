import threading
from collections.abc import Callable
from concurrent.futures import Future
from typing import Any, Final

from pc_daemon.errors import ConflictError
from pc_daemon.spotify.login_page import login_page_url
from shared.mqtt_client import MqttPublisher, MqttRoute
from shared.mqtt_topics import PcOwner, PcTopics, PiTopics
from shared.spotify_protocol import (
    SpotifyAccountCommand,
    SpotifyAccountPayload,
    SpotifyAccountState,
    SpotifyConnectCmd,
    SpotifyDisconnectCmd,
    SpotifyFinishLoginCmd,
    SpotifyLaunchPayload,
    SpotifyLoginPagePayload,
    SpotifyLoginResultPayload,
    SpotifyRemoveAccountCmd,
    SpotifySetClientIdCmd,
)

CALLBACK_PATH: Final[str] = "/api/spotify/callback"
LOGIN_RESULT_TIMEOUT_S: Final[float] = 20.0


class SpotifyAccountError(ConflictError):
    """The account operation is not possible now."""


class RemoteSpotifyAccount:
    """The Spotify account, which lives on Gizmo, as seen and managed from this computer.

    Commands only ask Gizmo for a change; it answers by announcing the new account.
    """

    def __init__(
        self,
        *,
        publisher: MqttPublisher[PcOwner],
        is_gizmo_online: Callable[[], bool],
        redirect_uri: str,
        open_browser: Callable[[str], object],
        launch_spotify: Callable[[], None],
        on_change: Callable[[SpotifyAccountPayload], None],
        login_result_timeout_s: float = LOGIN_RESULT_TIMEOUT_S,
    ) -> None:
        self._publisher = publisher
        self._is_gizmo_online = is_gizmo_online
        self._open_browser = open_browser
        self._launch_spotify = launch_spotify
        self._on_change = on_change
        self._login_result_timeout_s = login_result_timeout_s
        self.redirect_uri = redirect_uri

        self._lock = threading.Lock()
        self._account: SpotifyAccountPayload | None = None
        self._finishing: dict[str, Future[str | None]] = {}

    def routes(self) -> tuple[MqttRoute[Any], ...]:
        """Return what Gizmo tells this computer and asks it for."""
        return (
            MqttRoute(PiTopics.SPOTIFY_ACCOUNT, self._handle_account),
            MqttRoute(PiTopics.SPOTIFY_LOGIN_PAGE, self._handle_login_page),
            MqttRoute(PiTopics.SPOTIFY_LOGIN_RESULT, self._handle_login_result),
            MqttRoute(PiTopics.SPOTIFY_LAUNCH, self._handle_launch),
        )

    def get(self) -> SpotifyAccountPayload | None:
        """Return what Gizmo announced last, or None if it has not been heard yet."""
        with self._lock:
            return self._account

    def set_client_id(self, client_id: str | None) -> None:
        if self._require_account().simulated:
            raise SpotifyAccountError("The simulated account does not use a Client ID")
        self._send(SpotifySetClientIdCmd(client_id=client_id))

    def connect(self) -> None:
        if self._require_account().state == SpotifyAccountState.NOT_CONFIGURED:
            raise SpotifyAccountError("Enter the Client ID first")
        self._send(SpotifyConnectCmd())

    def finish_login(self, *, state: str, code: str | None, error: str | None) -> None:
        """Pass Spotify's answer to Gizmo and wait until it has logged in."""
        self._require_account()
        result: Future[str | None] = Future()
        with self._lock:
            self._finishing[state] = result
        try:
            self._send(
                SpotifyFinishLoginCmd(
                    state=state, redirect_uri=self.redirect_uri, code=code, error=error
                )
            )
            refusal = result.result(timeout=self._login_result_timeout_s)
        except TimeoutError:
            raise SpotifyAccountError("Gizmo did not answer, connect again") from None
        finally:
            with self._lock:
                self._finishing.pop(state, None)
        if refusal is not None:
            raise SpotifyAccountError(refusal)

    def disconnect(self) -> None:
        self._require_account()
        self._send(SpotifyDisconnectCmd())

    def remove(self) -> None:
        self._require_account()
        self._send(SpotifyRemoveAccountCmd())

    def _require_account(self) -> SpotifyAccountPayload:
        account = self.get()
        if account is None or not self._is_gizmo_online():
            raise SpotifyAccountError("Gizmo is offline")
        return account

    def _send(self, command: SpotifyAccountCommand) -> None:
        self._publisher.publish(PcTopics.SPOTIFY_ACCOUNT_CMD, command)

    def _handle_account(self, account: SpotifyAccountPayload) -> None:
        with self._lock:
            self._account = account
        self._on_change(account)

    def _handle_login_page(self, page: SpotifyLoginPagePayload) -> None:
        self._open_browser(login_page_url(page, self.redirect_uri))

    def _handle_login_result(self, message: SpotifyLoginResultPayload) -> None:
        with self._lock:
            waiting = self._finishing.pop(message.state, None)
        if waiting is not None:
            waiting.set_result(message.error)

    def _handle_launch(self, _request: SpotifyLaunchPayload) -> None:
        self._launch_spotify()
