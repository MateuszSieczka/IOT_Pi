"""Spotify login: Authorization Code flow with PKCE, which needs no client secret."""

import base64
import hashlib
import secrets
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Final, TypeAlias
from urllib.parse import urlencode

import httpx
from pydantic import BaseModel, Field, ValidationError

from pc_daemon.spotify.client import SpotifyClientError

AUTHORIZE_URL: Final[str] = "https://accounts.spotify.com/authorize"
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
    """One-time secrets tying a login in the browser to the daemon that started it."""

    client_id: str
    redirect_uri: str
    state: str = field(default_factory=lambda: secrets.token_urlsafe(32), repr=False)
    verifier: str = field(default_factory=lambda: secrets.token_urlsafe(64), repr=False)

    @property
    def authorize_url(self) -> str:
        digest = hashlib.sha256(self.verifier.encode("ascii")).digest()
        challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
        query = {
            "client_id": self.client_id,
            "response_type": "code",
            "redirect_uri": self.redirect_uri,
            "state": self.state,
            "scope": " ".join(SCOPES),
            "code_challenge_method": "S256",
            "code_challenge": challenge,
        }
        return f"{AUTHORIZE_URL}?{urlencode(query)}"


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

    reason: str


RefreshResult: TypeAlias = AccessGrant | LoginRequired | TryLater


class _TokenError(BaseModel):
    error: str = ""


class SpotifyAuthApi:
    """Token endpoint of Spotify Accounts."""

    def __init__(self, http: httpx.Client) -> None:
        self._http = http

    def exchange_code(self, attempt: LoginAttempt, code: str) -> AccessGrant:
        """Trade the code from the login redirect for tokens."""
        result = self._request(
            {
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": attempt.redirect_uri,
                "client_id": attempt.client_id,
                "code_verifier": attempt.verifier,
            }
        )
        match result:
            case AccessGrant():
                return result
            case LoginRequired():
                raise SpotifyClientError("Spotify did not accept the login code")
            case TryLater(reason=reason):
                raise SpotifyClientError(reason)

    def refresh(self, client_id: str, refresh_token: str) -> RefreshResult:
        return self._request(
            {
                "grant_type": "refresh_token",
                "refresh_token": refresh_token,
                "client_id": client_id,
            }
        )

    def _request(self, form: dict[str, str]) -> RefreshResult:
        try:
            response = self._http.post(TOKEN_URL, data=form)
            if response.is_success:
                return AccessGrant.model_validate_json(response.content)
        except httpx.HTTPError as exc:
            return TryLater(f"Spotify login is unreachable ({type(exc).__name__})")
        except ValidationError:
            return TryLater("Spotify login returned an unexpected answer")

        error = _read_error(response)
        if error == "invalid_grant":
            return LoginRequired()
        return TryLater(f"Spotify login failed: {error or response.status_code}")


def _read_error(response: httpx.Response) -> str:
    try:
        return _TokenError.model_validate_json(response.content).error
    except ValidationError:
        return ""
