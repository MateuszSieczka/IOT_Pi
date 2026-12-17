import time
from collections.abc import Callable
from typing import Final

from pi_device.spotify.client import SpotifyClientError, SpotifyUnreachableError
from pi_device.spotify.credentials import CredentialStore, SpotifyCredentials
from pi_device.spotify.oauth import AccessGrant, LoginRequired, SpotifyAuthApi, TryLater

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
        self._closed = False
        self._access_token: str | None = None
        self._renew_at = 0.0
        self._retry_at = 0.0
        if grant is not None:
            self._keep(grant)

    def access_token(self) -> str:
        """Return a valid access token, renewing it first when it is about to expire."""
        return self._token(rejected=None)

    def renew(self, rejected_token: str) -> str:
        """Return a new access token after Spotify rejected the given one."""
        return self._token(rejected=rejected_token)

    def close(self) -> None:
        self._closed = True
        self._access_token = None

    def _token(self, rejected: str | None) -> str:
        if self._closed:
            raise SpotifyClientError("Spotify account is disconnected")
        token = self._access_token
        if token is not None and token != rejected and self._clock() < self._renew_at:
            return token
        return self._renew()

    def _renew(self) -> str:
        if self._clock() < self._retry_at:
            raise SpotifyClientError("Waiting before the next Spotify login renewal")
        match self._auth.refresh(self._credentials.client_id, self._credentials.refresh_token):
            case AccessGrant() as grant:
                return self._keep(grant)
            case LoginRequired():
                self.close()
                self._store.delete()
                self._on_login_expired()
                raise SpotifyClientError("Spotify login expired")
            case TryLater(error=error):
                if not isinstance(error, SpotifyUnreachableError):
                    self._retry_at = self._clock() + RETRY_AFTER_FAILURE_S
                raise error

    def _keep(self, grant: AccessGrant) -> str:
        self._access_token = grant.access_token
        self._renew_at = self._clock() + grant.expires_in - RENEW_BEFORE_EXPIRY_S
        if grant.refresh_token not in (None, self._credentials.refresh_token):
            # The previous refresh token stops working as soon as a new one is issued.
            update = {"refresh_token": grant.refresh_token}
            self._credentials = self._credentials.model_copy(update=update)
            self._store.save(self._credentials)
        return grant.access_token
