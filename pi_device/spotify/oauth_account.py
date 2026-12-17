import logging
import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Final

import httpx

from pi_device.spotify.account import PcOfflineError, SpotifyAccountError
from pi_device.spotify.client import (
    SpotifyClient,
    SpotifyClientError,
    SpotifyUnreachableError,
    SpotifyUser,
)
from pi_device.spotify.credentials import CredentialStore, SpotifyCredentials
from pi_device.spotify.http_client import HttpSpotifyClient, fetch_user
from pi_device.spotify.oauth import LOGIN_LIFETIME, AccessGrant, LoginAttempt, SpotifyAuthApi
from pi_device.spotify.session import SpotifySession
from pi_device.storage import PiDatabase, delete_spotify_plays
from shared.spotify_protocol import (
    SpotifyAccountPayload,
    SpotifyAccountState,
    SpotifyFinishLoginCmd,
    SpotifyLoginPagePayload,
)

logger = logging.getLogger(__name__)

LOGIN_TIMEOUT_S: Final[float] = 600.0


@dataclass(frozen=True, slots=True)
class _PendingLogin:
    attempt: LoginAttempt
    expires_at: float


@dataclass(frozen=True, slots=True)
class _ActiveLogin:
    credentials: SpotifyCredentials
    session: SpotifySession


class OAuthSpotifyAccount:
    """Real Spotify account; gives the player a client for as long as the login works."""

    def __init__(
        self,
        *,
        client_id: str | None,
        http: httpx.Client,
        store: CredentialStore,
        database: PiDatabase,
        save_client_id: Callable[[str | None], None],
        set_client: Callable[[SpotifyClient | None], None],
        open_login_page: Callable[[SpotifyLoginPagePayload], bool],
        on_change: Callable[[], None],
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._client_id = client_id
        self._http = http
        self._auth = SpotifyAuthApi(http)
        self._store = store
        self._database = database
        self._save_client_id = save_client_id
        self._set_client = set_client
        self._open_login_page = open_login_page
        self._on_change = on_change
        self._clock = clock

        self._pending: _PendingLogin | None = None
        self._active: _ActiveLogin | None = None
        self._login_expired = False

    def status(self) -> SpotifyAccountPayload:
        login = self._active.credentials if self._active is not None else None
        return SpotifyAccountPayload(
            state=self._state(),
            client_id=self._client_id,
            display_name=login.display_name if login is not None else None,
            login_valid_until=login.authorized_at + LOGIN_LIFETIME if login is not None else None,
        )

    def _state(self) -> SpotifyAccountState:
        if self._active is not None:
            return SpotifyAccountState.CONNECTED
        if self._client_id is None:
            return SpotifyAccountState.NOT_CONFIGURED
        if self._login_expired:
            return SpotifyAccountState.LOGIN_EXPIRED
        return SpotifyAccountState.DISCONNECTED

    def restore(self) -> None:
        credentials = self._store.load()
        if credentials is not None and credentials.client_id == self._client_id:
            self._activate(credentials, grant=None)

    def set_client_id(self, client_id: str | None) -> None:
        if client_id == self._client_id:
            return
        self._log_out()
        self._save_client_id(client_id)
        self._client_id = client_id
        self._on_change()

    def connect(self) -> None:
        if self._client_id is None:
            raise SpotifyAccountError("Set up on PC")
        attempt = LoginAttempt(self._client_id)
        self._pending = _PendingLogin(attempt, expires_at=self._clock() + LOGIN_TIMEOUT_S)
        if not self._open_login_page(attempt.page()):
            raise PcOfflineError

    def finish_login(self, answer: SpotifyFinishLoginCmd) -> None:
        attempt = self._take_attempt(answer.state)
        if answer.error is not None or answer.code is None:
            refused = answer.error == "access_denied"
            raise SpotifyAccountError(
                "Access was not granted" if refused else "Spotify login failed"
            )
        try:
            grant = self._auth.exchange_code(attempt, answer.code, answer.redirect_uri)
            user = fetch_user(self._http, grant.access_token)
        except SpotifyClientError as exc:
            logger.warning("Spotify login failed: %s", exc)
            raise SpotifyAccountError(_explain_login_error(exc)) from exc
        self._log_in(attempt.client_id, grant, user)

    def disconnect(self) -> None:
        self._log_out()
        self._on_change()

    def remove(self) -> None:
        credentials = self._log_out()
        if credentials is not None:
            with self._database.transaction() as session:
                deleted = delete_spotify_plays(session, user_id=credentials.user_id)
            logger.info("Removed Spotify account with %d learned plays", deleted)
        self._on_change()

    def _take_attempt(self, state: str) -> LoginAttempt:
        """Return the login that this answer belongs to; each one can be finished only once."""
        pending = self._pending
        if (
            pending is None
            or not secrets.compare_digest(pending.attempt.state.encode(), state.encode())
            or self._clock() >= pending.expires_at
        ):
            raise SpotifyAccountError("This login link is no longer valid, connect again")
        self._pending = None
        return pending.attempt

    def _log_in(self, client_id: str, grant: AccessGrant, user: SpotifyUser) -> None:
        if grant.refresh_token is None:
            raise SpotifyAccountError("Spotify login failed")
        credentials = SpotifyCredentials(
            client_id=client_id,
            refresh_token=grant.refresh_token,
            authorized_at=datetime.now(UTC),
            user_id=user.id,
            display_name=user.display_name,
        )
        self._log_out()
        self._store.save(credentials)
        self._activate(credentials, grant)
        logger.info("Connected Spotify account")
        self._on_change()

    def _activate(self, credentials: SpotifyCredentials, grant: AccessGrant | None) -> None:
        session = SpotifySession(
            auth=self._auth,
            store=self._store,
            credentials=credentials,
            on_login_expired=self._handle_login_expired,
            grant=grant,
            clock=self._clock,
        )
        self._active = _ActiveLogin(credentials, session)
        self._login_expired = False
        user = SpotifyUser(credentials.user_id, credentials.display_name)
        self._set_client(HttpSpotifyClient(self._http, session, user, clock=self._clock))

    def _log_out(self) -> SpotifyCredentials | None:
        """Forget the login; return what was known about the account."""
        active, self._active = self._active, None
        self._pending = None
        self._login_expired = False
        if active is not None:
            active.session.close()
        self._store.delete()
        self._set_client(None)
        return active.credentials if active is not None else None

    def _handle_login_expired(self) -> None:
        logger.warning("Spotify login expired, the user has to connect again")
        self._active = None
        self._login_expired = True
        self._set_client(None)
        self._on_change()


def _explain_login_error(error: SpotifyClientError) -> str:
    if isinstance(error, SpotifyUnreachableError):
        return "Gizmo has no internet connection"
    if error.status_code == httpx.codes.FORBIDDEN:
        return "Spotify refused this account; add it in User Management of the application"
    return "Spotify login failed, try again"
