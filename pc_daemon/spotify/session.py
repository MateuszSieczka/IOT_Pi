import threading
import time
from collections.abc import Callable
from typing import Final

from pc_daemon.spotify.client import SpotifyClientError
from pc_daemon.spotify.credentials import CredentialStore, SpotifyCredentials
from pc_daemon.spotify.oauth import AccessGrant, LoginRequired, SpotifyAuthApi, TryLater

RENEW_BEFORE_EXPIRY_S: Final[float] = 60.0
RETRY_AFTER_FAILURE_S: Final[float] = 30.0


class SpotifySession:
    """Login of one account: hands out access tokens and renews them in time."""

    def __init__(
        self,
        *,
        auth: SpotifyAuthApi,
        store: CredentialStore,
        credentials: SpotifyCredentials,
        on_login_expired: Callable[[], None],
        grant: AccessGrant | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._auth = auth
        self._store = store
        self._credentials = credentials
        self._on_login_expired = on_login_expired
        self._clock = clock
        # Held while renewing, so a closed session can never write its login back.
        self._lock = threading.Lock()
        self._closed = False
        self._access_token: str | None = None
        self._renew_at = 0.0
        self._retry_at = 0.0
        if grant is not None:
            self._keep(grant)

    @property
    def is_open(self) -> bool:
        return not self._closed

    def access_token(self) -> str:
        """Return a valid access token, renewing it first when it is about to expire."""
        return self._token(rejected=None)

    def renew(self, rejected_token: str) -> str:
        """Return a new access token after Spotify rejected the given one."""
        return self._token(rejected=rejected_token)

    def close(self) -> None:
        with self._lock:
            self._closed = True
            self._access_token = None

    def _token(self, rejected: str | None) -> str:
        with self._lock:
            if self._closed:
                raise SpotifyClientError("Spotify account is disconnected")
            token = self._access_token
            if token is not None and token != rejected and self._clock() < self._renew_at:
                return token
            token = self._renew()
        if token is None:
            # Outside the lock: the listener may want to close this session.
            self._on_login_expired()
            raise SpotifyClientError("Spotify login expired")
        return token

    def _renew(self) -> str | None:
        """Fetch a new access token; return None when the user has to log in again."""
        if self._clock() < self._retry_at:
            raise SpotifyClientError("Waiting before the next Spotify login renewal")
        match self._auth.refresh(self._credentials.client_id, self._credentials.refresh_token):
            case AccessGrant() as grant:
                return self._keep(grant)
            case LoginRequired():
                self._closed = True
                self._access_token = None
                self._store.delete()
                return None
            case TryLater(reason=reason):
                self._retry_at = self._clock() + RETRY_AFTER_FAILURE_S
                raise SpotifyClientError(reason)

    def _keep(self, grant: AccessGrant) -> str:
        self._access_token = grant.access_token
        self._renew_at = self._clock() + grant.expires_in - RENEW_BEFORE_EXPIRY_S
        if grant.refresh_token not in (None, self._credentials.refresh_token):
            # The previous refresh token stops working as soon as a new one is issued.
            update = {"refresh_token": grant.refresh_token}
            self._credentials = self._credentials.model_copy(update=update)
            self._store.save(self._credentials)
        return grant.access_token
