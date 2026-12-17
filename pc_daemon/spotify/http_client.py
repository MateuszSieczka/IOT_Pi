import logging
import time
from collections.abc import Callable
from typing import Annotated, Any, Final, TypeVar

import httpx
from pydantic import BaseModel, BeforeValidator, ValidationError

from pc_daemon.spotify.client import (
    SpotifyClientError,
    SpotifyPlayback,
    SpotifyPremiumRequiredError,
    SpotifyUser,
)
from pc_daemon.spotify.session import SpotifySession
from shared.protocol import SpotifyDeviceItem, SpotifyPlaylistItem, SpotifyPlaylistSource

logger = logging.getLogger(__name__)

API_URL: Final[str] = "https://api.spotify.com/v1"
REQUEST_TIMEOUT_S: Final[float] = 8.0
DEFAULT_RETRY_AFTER_S: Final[float] = 30.0
USER_PLAYLISTS_LIMIT: Final[int] = 50
UNKNOWN_PLAYLIST_NAME: Final[str] = "Spotify playlist"

ModelT = TypeVar("ModelT", bound=BaseModel)

# Spotify sends null for texts it does not have.
_Text = Annotated[str, BeforeValidator(lambda value: value or "")]


class _Profile(BaseModel):
    id: str
    account_id: str | None = None
    display_name: _Text = ""


class _Device(BaseModel):
    id: str | None = None
    name: _Text = ""
    is_active: bool = False
    is_restricted: bool = False
    supports_volume: bool = True
    volume_percent: int | None = None


class _Devices(BaseModel):
    devices: list[_Device]


class _Artist(BaseModel):
    name: _Text = ""


class _PlayedItem(BaseModel):
    name: _Text = ""
    artists: list[_Artist] = []


class _Context(BaseModel):
    type: _Text = ""
    uri: _Text = ""


class _PlaybackState(BaseModel):
    is_playing: bool
    device: _Device
    item: _PlayedItem | None = None
    context: _Context | None = None


class _Playlist(BaseModel):
    uri: _Text = ""
    name: _Text = ""


class _PlaylistPage(BaseModel):
    items: list[_Playlist | None]


class _SearchResult(BaseModel):
    playlists: _PlaylistPage


class _ErrorDetails(BaseModel):
    message: _Text = ""
    reason: _Text = ""


class _ErrorBody(BaseModel):
    error: _ErrorDetails


def create_http() -> httpx.Client:
    return httpx.Client(timeout=REQUEST_TIMEOUT_S)


def fetch_user(http: httpx.Client, access_token: str) -> SpotifyUser:
    """Return the account an access token belongs to."""
    response = _send(http, "GET", "/me", access_token)
    if not response.is_success:
        raise _to_error(response)
    profile = _parse(_Profile, response)
    # account_id never changes; id is only a fallback for older answers.
    user_id = profile.account_id or profile.id
    return SpotifyUser(id=user_id, display_name=profile.display_name or profile.id)


class HttpSpotifyClient:
    """SpotifyClient talking to the Spotify Web API."""

    def __init__(
        self,
        http: httpx.Client,
        session: SpotifySession,
        user: SpotifyUser,
        *,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._http = http
        self._session = session
        self._user = user
        self._clock = clock
        self._blocked_until = 0.0
        self._playlist_names: dict[str, str] = {}

    def is_authenticated(self) -> bool:
        return self._session.is_open

    def get_user(self) -> SpotifyUser:
        return self._user

    def get_playback(self) -> SpotifyPlayback | None:
        response = self._request("GET", "/me/player")
        if not response.content:
            return None
        state = _parse(_PlaybackState, response)
        device, item, context = state.device, state.item, state.context
        playlist_uri = context.uri if context is not None and context.type == "playlist" else None
        return SpotifyPlayback(
            is_playing=state.is_playing,
            track_name=item.name if item is not None else "",
            artist_name=", ".join(a.name for a in item.artists) if item is not None else "",
            volume_percent=device.volume_percent if device.supports_volume else None,
            device_id=device.id,
            device_name=device.name,
            playlist_uri=playlist_uri,
            playlist_name=self._playlist_name(playlist_uri) if playlist_uri else "",
        )

    def get_devices(self) -> tuple[SpotifyDeviceItem, ...]:
        devices = _parse(_Devices, self._request("GET", "/me/player/devices")).devices
        return tuple(
            SpotifyDeviceItem(id=d.id, name=d.name or "Device", is_active=d.is_active)
            for d in devices
            if d.id and not d.is_restricted
        )

    def get_user_playlists(self) -> tuple[SpotifyPlaylistItem, ...]:
        response = self._request("GET", "/me/playlists", params={"limit": USER_PLAYLISTS_LIMIT})
        return self._to_items(_parse(_PlaylistPage, response), SpotifyPlaylistSource.USER)

    def search_playlists(self, query: str, limit: int = 10) -> tuple[SpotifyPlaylistItem, ...]:
        params = {"q": query, "type": "playlist", "limit": limit}
        page = _parse(_SearchResult, self._request("GET", "/search", params=params)).playlists
        return self._to_items(page, SpotifyPlaylistSource.DISCOVERED)

    def play(self, device_id: str, context_uri: str | None = None) -> None:
        body = {"context_uri": context_uri} if context_uri is not None else None
        self._request("PUT", "/me/player/play", params={"device_id": device_id}, body=body)

    def pause(self, device_id: str | None = None) -> None:
        self._request("PUT", "/me/player/pause", params=_on_device(device_id))

    def next_track(self, device_id: str | None = None) -> None:
        self._request("POST", "/me/player/next", params=_on_device(device_id))

    def previous_track(self, device_id: str | None = None) -> None:
        self._request("POST", "/me/player/previous", params=_on_device(device_id))

    def set_volume(self, volume_percent: int, device_id: str | None = None) -> None:
        params = {"volume_percent": volume_percent, **_on_device(device_id)}
        self._request("PUT", "/me/player/volume", params=params)

    def transfer_playback(self, device_id: str, *, play: bool = False) -> None:
        self._request("PUT", "/me/player", body={"device_ids": [device_id], "play": play})

    def _to_items(
        self, page: _PlaylistPage, source: SpotifyPlaylistSource
    ) -> tuple[SpotifyPlaylistItem, ...]:
        playlists = [p for p in page.items if p is not None and p.uri and p.name]
        self._playlist_names.update((p.uri, p.name) for p in playlists)
        return tuple(SpotifyPlaylistItem(uri=p.uri, name=p.name, source=source) for p in playlists)

    def _playlist_name(self, uri: str) -> str:
        """Return the name of a playing playlist, asking Spotify about each one only once."""
        if uri not in self._playlist_names:
            path = f"/playlists/{uri.rsplit(':', 1)[-1]}"
            try:
                found = _parse(_Playlist, self._request("GET", path, params={"fields": "name"}))
            except SpotifyClientError as exc:
                if exc.status_code is None:
                    raise
                # E.g. playlists made by Spotify itself are not available to apps.
                logger.info("Playlist name is not available: %s", exc)
                found = _Playlist()
            self._playlist_names[uri] = found.name or UNKNOWN_PLAYLIST_NAME
        return self._playlist_names[uri]

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        body: dict[str, Any] | None = None,
    ) -> httpx.Response:
        if self._clock() < self._blocked_until:
            raise SpotifyClientError("Waiting for the Spotify request limit to reset")

        token = self._session.access_token()
        response = _send(self._http, method, path, token, params=params, body=body)
        if response.status_code == httpx.codes.UNAUTHORIZED:
            token = self._session.renew(rejected_token=token)
            response = _send(self._http, method, path, token, params=params, body=body)
        if response.is_success:
            return response
        if response.status_code == httpx.codes.TOO_MANY_REQUESTS:
            # Never sleep here: the caller also handles commands from the Pi.
            self._blocked_until = self._clock() + _retry_after(response)
        raise _to_error(response)


def _on_device(device_id: str | None) -> dict[str, Any]:
    return {"device_id": device_id} if device_id is not None else {}


def _send(
    http: httpx.Client,
    method: str,
    path: str,
    access_token: str,
    *,
    params: dict[str, Any] | None = None,
    body: dict[str, Any] | None = None,
) -> httpx.Response:
    headers = {"Authorization": f"Bearer {access_token}"}
    try:
        return http.request(method, f"{API_URL}{path}", params=params, json=body, headers=headers)
    except httpx.HTTPError as exc:
        raise SpotifyClientError(f"Spotify is unreachable ({type(exc).__name__})") from exc


def _parse(model: type[ModelT], response: httpx.Response) -> ModelT:
    try:
        return model.model_validate_json(response.content)
    except ValidationError as exc:
        fields = ", ".join(".".join(map(str, error["loc"])) for error in exc.errors())
        raise SpotifyClientError(f"Unexpected Spotify answer, check: {fields}") from exc


def _retry_after(response: httpx.Response) -> float:
    value = response.headers.get("Retry-After", "")
    return float(value) if value.isdigit() else DEFAULT_RETRY_AFTER_S


def _to_error(response: httpx.Response) -> SpotifyClientError:
    status = response.status_code
    try:
        details = _ErrorBody.model_validate_json(response.content).error
    except ValidationError:
        details = _ErrorDetails()
    description = details.reason or details.message or "no details"
    message = f"Spotify answered {status}: {description}"
    needs_premium = "premium" in f"{details.reason} {details.message}".lower()
    if status == httpx.codes.FORBIDDEN and needs_premium:
        return SpotifyPremiumRequiredError(message, status_code=status)
    return SpotifyClientError(message, status_code=status)
