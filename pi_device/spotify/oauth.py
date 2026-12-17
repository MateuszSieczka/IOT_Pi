"""Spotify login: Authorization Code flow with PKCE, which needs no client secret."""

import base64
import hashlib
import secrets
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Final, TypeAlias

import httpx
from pydantic import BaseModel, Field, ValidationError

from pi_device.spotify.client import SpotifyClientError, SpotifyUnreachableError
from shared.spotify_protocol import SpotifyLoginPagePayload

# Gizmo in the Spotify Developer Dashboard. It is public: every login page has it in its address.
# Logins made with another Client ID stop working.
CLIENT_ID: Final[str] = "e986b6c3400d4736b18946cd3140a9a4"
TOKEN_URL: Final[str] = "https://accounts.spotify.com/api/token"
SCOPES: Final[tuple[str, ...]] = (
    "user-read-playback-state",
    "user-modify-playback-state",
    # Names of private playlists, needed to recommend them after the user played them.
    "playlist-read-private",
)
# Counted from the login; renewing access does not extend it.
LOGIN_LIFETIME: Final[timedelta] = timedelta(days=180)


@dataclass(frozen=True, slots=True)
class LoginAttempt:
    """One-time secrets tying a login in the browser to the Gizmo that started it."""

    state: str = field(default_factory=lambda: secrets.token_urlsafe(32), repr=False)
    verifier: str = field(default_factory=lambda: secrets.token_urlsafe(64), repr=False)

    def page(self) -> SpotifyLoginPagePayload:
        """Return what may leave Gizmo: everything except the verifier."""
        digest = hashlib.sha256(self.verifier.encode("ascii")).digest()
        return SpotifyLoginPagePayload(
            client_id=CLIENT_ID,
            state=self.state,
            code_challenge=base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii"),
            scopes=SCOPES,
        )


class AccessGrant(BaseModel):
    """Access token with its lifetime; a new refresh token comes only sometimes."""

    access_token: str = Field(min_length=1, repr=False)
    expires_in: int
    refresh_token: str | None = Field(default=None, repr=False)


@dataclass(frozen=True, slots=True)
class LoginRequired:
    """The refresh token expired or was revoked; only the user can log in again."""


@dataclass(frozen=True, slots=True)
class TryLater:
    """Spotify could not answer now; the refresh token is still good."""

    error: SpotifyClientError


RefreshResult: TypeAlias = AccessGrant | LoginRequired | TryLater


class _TokenError(BaseModel):
    error: str = ""


class SpotifyAuthApi:
    """Token endpoint of Spotify Accounts."""

    def __init__(self, http: httpx.Client) -> None:
        self._http = http

    def exchange_code(self, attempt: LoginAttempt, code: str, redirect_uri: str) -> AccessGrant:
        """Trade the code from the login redirect for tokens."""
        result = self._request(
            {
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": redirect_uri,
                "client_id": CLIENT_ID,
                "code_verifier": attempt.verifier,
            }
        )
        match result:
            case AccessGrant():
                return result
            case LoginRequired():
                raise SpotifyClientError("Spotify did not accept the login code")
            case TryLater(error=error):
                raise error

    def refresh(self, refresh_token: str) -> RefreshResult:
        return self._request(
            {
                "grant_type": "refresh_token",
                "refresh_token": refresh_token,
                "client_id": CLIENT_ID,
            }
        )

    def _request(self, form: dict[str, str]) -> RefreshResult:
        try:
            response = self._http.post(TOKEN_URL, data=form)
            if response.is_success:
                return AccessGrant.model_validate_json(response.content)
        except httpx.HTTPError as exc:
            name = type(exc).__name__
            return TryLater(SpotifyUnreachableError(f"Spotify login is unreachable ({name})"))
        except ValidationError:
            return TryLater(SpotifyClientError("Spotify login returned an unexpected answer"))

        error = _read_error(response)
        if error == "invalid_grant":
            return LoginRequired()
        reason = error or response.status_code
        return TryLater(SpotifyClientError(f"Spotify login failed: {reason}"))


def _read_error(response: httpx.Response) -> str:
    try:
        return _TokenError.model_validate_json(response.content).error
    except ValidationError:
        return ""
