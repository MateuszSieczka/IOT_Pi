"""Stand-in for Spotify Accounts and the Web API, used through httpx.MockTransport."""

import base64
import hashlib
import json
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, Final
from urllib.parse import parse_qs, urlsplit

import httpx

from pi_device.spotify.credentials import SpotifyCredentials
from pi_device.spotify.oauth import CLIENT_ID, TOKEN_URL

LOGIN_CODE: Final[str] = "login-code"
STORED_LOGIN: Final[SpotifyCredentials] = SpotifyCredentials(
    refresh_token="refresh-0",
    authorized_at=datetime(2026, 12, 1, tzinfo=UTC),
    user_id="acc-1",
    display_name="Żaneta",
)
Handler = Callable[[httpx.Request], httpx.Response]


class MemoryCredentialStore:
    def __init__(self, credentials: SpotifyCredentials | None = None) -> None:
        self.credentials = credentials

    def load(self) -> SpotifyCredentials | None:
        return self.credentials

    def save(self, credentials: SpotifyCredentials) -> None:
        self.credentials = credentials

    def delete(self) -> None:
        self.credentials = None


def _first_values(encoded: str) -> dict[str, str]:
    return {name: values[0] for name, values in parse_qs(encoded).items()}


class FakeSpotify:
    """Issues numbered tokens and answers API calls with prepared responses."""

    def __init__(self) -> None:
        self.refresh_token = "refresh-0"
        self.rotates_refresh_token = False
        self.token_failure: httpx.Response | Exception | None = None
        self.challenge: str | None = None
        self.redirect_uri: str | None = None
        self.issued = 0
        self.requests: list[httpx.Request] = []
        self.answers: dict[tuple[str, str], Handler] = {}
        self.answer("GET", "/me", {"id": "old-id", "account_id": "acc-1", "display_name": "Ola"})
        self.http = httpx.Client(transport=httpx.MockTransport(self._handle))

    @property
    def access_token(self) -> str:
        return f"access-{self.issued}"

    def answer(
        self, method: str, path: str, body: Any = None, *, status: int = 200, **headers: str
    ) -> None:
        content = b"" if body is None else json.dumps(body).encode()
        named = {name.replace("_", "-"): value for name, value in headers.items()}
        self.answers[(method, path)] = lambda _request: httpx.Response(
            status, content=content, headers=named
        )

    def approve_login(self, login_url: str) -> dict[str, str]:
        """Act as the user accepting access; return the query of the login redirect."""
        query = _first_values(urlsplit(login_url).query)
        assert query["client_id"] == CLIENT_ID
        self.challenge = query["code_challenge"]
        self.redirect_uri = query["redirect_uri"]
        return {"state": query["state"], "code": LOGIN_CODE}

    def calls(self, path: str) -> list[httpx.Request]:
        return [r for r in self.requests if r.url.path.endswith(path)]

    def _handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if str(request.url) == TOKEN_URL:
            return self._issue_token(request)
        if request.headers["Authorization"] != f"Bearer {self.access_token}":
            return httpx.Response(401, json={"error": {"status": 401, "message": "expired"}})
        path = request.url.path.removeprefix("/v1")
        return self.answers[(request.method, path)](request)

    def _issue_token(self, request: httpx.Request) -> httpx.Response:
        if isinstance(self.token_failure, Exception):
            raise self.token_failure
        if self.token_failure is not None:
            return self.token_failure
        form = _first_values(request.content.decode())
        if form["client_id"] != CLIENT_ID:
            return httpx.Response(400, json={"error": "invalid_client"})
        if not self._is_valid(form):
            return httpx.Response(400, json={"error": "invalid_grant"})
        self.issued += 1
        grant: dict[str, Any] = {"access_token": self.access_token, "expires_in": 3600}
        if form["grant_type"] == "authorization_code" or self.rotates_refresh_token:
            self.refresh_token = f"refresh-{self.issued}"
            grant["refresh_token"] = self.refresh_token
        return httpx.Response(200, json=grant)

    def _is_valid(self, form: dict[str, str]) -> bool:
        if form["grant_type"] == "refresh_token":
            return form["refresh_token"] == self.refresh_token
        digest = hashlib.sha256(form["code_verifier"].encode()).digest()
        challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode()
        return (form["code"], challenge, form["redirect_uri"]) == (
            LOGIN_CODE,
            self.challenge,
            self.redirect_uri,
        )
