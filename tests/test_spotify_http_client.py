import json
from typing import Any, Final

import httpx
import pytest
from fake_spotify import FakeSpotify, MemoryCredentialStore
from test_spotify_account import STORED

from pi_device.spotify.client import (
    SpotifyClientError,
    SpotifyPlayback,
    SpotifyPremiumRequiredError,
    SpotifyUnreachableError,
    SpotifyUser,
)
from pi_device.spotify.http_client import UNKNOWN_PLAYLIST_NAME, HttpSpotifyClient
from pi_device.spotify.models import SpotifyDevice, SpotifyPlaylist
from pi_device.spotify.oauth import SpotifyAuthApi
from pi_device.spotify.session import RETRY_AFTER_FAILURE_S, SpotifySession

PLAYLIST_URI: Final[str] = "spotify:playlist:abc"
DEVICE: Final[dict[str, Any]] = {
    "id": "pc",
    "name": "Desktop PC",
    "is_active": True,
    "is_restricted": False,
    "supports_volume": True,
    "volume_percent": 59,
}
PLAYBACK: Final[dict[str, Any]] = {
    "is_playing": True,
    "device": DEVICE,
    "item": {"name": "Cirrus", "type": "track", "artists": [{"name": "Bonobo"}, {"name": "X"}]},
    "context": {"type": "playlist", "uri": PLAYLIST_URI},
    "repeat_state": "off",
}


class ClientHarness:
    def __init__(self) -> None:
        self.now = 1000.0
        self.spotify = FakeSpotify()
        self.store = MemoryCredentialStore(STORED)
        self.session = SpotifySession(
            auth=SpotifyAuthApi(self.spotify.http),
            store=self.store,
            credentials=STORED,
            on_login_expired=lambda: None,
            clock=lambda: self.now,
        )
        user = SpotifyUser("acc-1", "Ola")
        self.client = HttpSpotifyClient(
            self.spotify.http, self.session, user, clock=lambda: self.now
        )


@pytest.fixture
def api() -> ClientHarness:
    return ClientHarness()


def test_playback_is_normalized_and_playlist_name_is_asked_once(api: ClientHarness) -> None:
    api.spotify.answer("GET", "/me/player", PLAYBACK)
    api.spotify.answer("GET", "/playlists/abc", {"name": "Deep Focus"})
    expected = SpotifyPlayback(
        is_playing=True,
        track_name="Cirrus",
        artist_name="Bonobo, X",
        volume_percent=59,
        device_id="pc",
        device_name="Desktop PC",
        playlist_uri=PLAYLIST_URI,
        playlist_name="Deep Focus",
    )
    assert [api.client.get_playback(), api.client.get_playback()] == [expected, expected]
    assert len(api.spotify.calls("/playlists/abc")) == 1
    assert api.spotify.calls("/playlists/abc")[0].url.params["fields"] == "name"


def test_playlist_without_available_name_still_plays(api: ClientHarness) -> None:
    api.spotify.answer("GET", "/me/player", PLAYBACK)
    api.spotify.answer("GET", "/playlists/abc", {"error": {"message": "Not found"}}, status=404)
    playback = api.client.get_playback()
    assert playback is not None and playback.playlist_name == UNKNOWN_PLAYLIST_NAME


def test_playback_gaps(api: ClientHarness) -> None:
    api.spotify.answer("GET", "/me/player", status=204)
    assert api.client.get_playback() is None

    phone = {**DEVICE, "id": None, "supports_volume": False}
    advert = {"is_playing": True, "device": phone, "item": None, "context": None}
    api.spotify.answer("GET", "/me/player", advert)
    playback = api.client.get_playback()
    assert playback is not None
    assert (playback.track_name, playback.artist_name) == ("", "")
    assert (playback.device_id, playback.volume_percent) == (None, None)
    assert playback.playlist_uri is None


def test_devices_that_cannot_be_controlled_are_skipped(api: ClientHarness) -> None:
    devices = [DEVICE, {**DEVICE, "id": None}, {**DEVICE, "id": "tv", "is_restricted": True}]
    api.spotify.answer("GET", "/me/player/devices", {"devices": devices})
    assert api.client.get_devices() == (
        SpotifyDevice(id="pc", name="Desktop PC", is_active=True),
    )


def test_playlists_skip_empty_entries(api: ClientHarness) -> None:
    items = [{"uri": PLAYLIST_URI, "name": "Jazz"}, None, {"uri": "spotify:playlist:y", "name": ""}]
    api.spotify.answer("GET", "/search", {"playlists": {"items": items}})

    found = api.client.search_playlists("late jazz", limit=10)
    assert found == (SpotifyPlaylist(uri=PLAYLIST_URI, name="Jazz"),)
    query = dict(api.spotify.calls("/search")[0].url.params)
    assert query == {"q": "late jazz", "type": "playlist", "limit": "10"}


def test_player_commands(api: ClientHarness) -> None:
    for method, path in (
        ("PUT", "/me/player/play"),
        ("PUT", "/me/player/pause"),
        ("POST", "/me/player/next"),
        ("POST", "/me/player/previous"),
        ("PUT", "/me/player/volume"),
        ("PUT", "/me/player"),
    ):
        api.spotify.answer(method, path, status=204)
    api.client.play("pc", PLAYLIST_URI)
    api.client.play("pc")
    api.client.pause("pc")
    api.client.next_track()
    api.client.previous_track("pc")
    api.client.set_volume(40, "pc")
    api.client.transfer_playback("phone", play=True)

    sent = [
        (r.method, r.url.path.removeprefix("/v1/me/player"), dict(r.url.params), r.content)
        for r in api.spotify.requests
        if "/me/player" in r.url.path
    ]
    assert [(*call, json.loads(body) if body else None) for *call, body in sent] == [
        ("PUT", "/play", {"device_id": "pc"}, {"context_uri": PLAYLIST_URI}),
        ("PUT", "/play", {"device_id": "pc"}, None),
        ("PUT", "/pause", {"device_id": "pc"}, None),
        ("POST", "/next", {}, None),
        ("POST", "/previous", {"device_id": "pc"}, None),
        ("PUT", "/volume", {"volume_percent": "40", "device_id": "pc"}, None),
        ("PUT", "", {}, {"device_ids": ["phone"], "play": True}),
    ]


def test_access_token_is_reused_and_renewed_before_it_expires(api: ClientHarness) -> None:
    api.spotify.answer("GET", "/me/player", status=204)
    api.client.get_playback()
    api.now += 3000
    api.client.get_playback()
    assert api.spotify.issued == 1
    api.now += 600
    api.client.get_playback()
    assert api.spotify.issued == 2


def test_rejected_token_is_renewed_once_and_request_repeated(api: ClientHarness) -> None:
    api.spotify.answer("GET", "/me/player", status=204)
    api.client.get_playback()
    api.spotify.issued += 1  # Spotify no longer accepts the token it gave before
    assert api.client.get_playback() is None

    api.spotify.answer("GET", "/me/player", {"error": {"message": "no"}}, status=401)
    before = len(api.spotify.calls("/me/player"))
    with pytest.raises(SpotifyClientError, match="401"):
        api.client.get_playback()
    assert len(api.spotify.calls("/me/player")) == before + 2


def test_new_refresh_token_replaces_the_stored_one(api: ClientHarness) -> None:
    api.spotify.rotates_refresh_token = True
    api.spotify.answer("GET", "/me/player", status=204)
    api.client.get_playback()
    assert api.store.credentials is not None
    assert api.store.credentials.refresh_token == "refresh-1"
    api.now += 4000
    api.client.get_playback()
    assert api.store.credentials.refresh_token == "refresh-2"


@pytest.mark.parametrize(
    "failure",
    [
        httpx.Response(503),
        httpx.Response(429, json={"error": {"message": "slow down"}}),
        httpx.Response(200, json={"unexpected": True}),
    ],
)
def test_login_is_kept_when_renewal_fails_for_a_moment(
    api: ClientHarness, failure: httpx.Response
) -> None:
    api.spotify.answer("GET", "/me/player", status=204)
    api.spotify.token_failure = failure
    for _ in range(3):
        with pytest.raises(SpotifyClientError):
            api.client.get_playback()
    assert len(api.spotify.calls("/api/token")) == 1
    assert api.store.credentials == STORED

    api.spotify.token_failure = None
    api.now += RETRY_AFTER_FAILURE_S
    assert api.client.get_playback() is None


def test_lack_of_internet_is_recognized_and_tried_again_at_once(api: ClientHarness) -> None:
    api.spotify.answer("GET", "/me/player", status=204)
    api.spotify.token_failure = httpx.ConnectError("offline")
    with pytest.raises(SpotifyUnreachableError):
        api.client.get_playback()
    assert api.store.credentials == STORED

    api.spotify.token_failure = None
    assert api.client.get_playback() is None
    api.spotify.answers[("GET", "/me/player")] = _fail_to_connect
    with pytest.raises(SpotifyUnreachableError):
        api.client.get_playback()


def _fail_to_connect(_request: httpx.Request) -> httpx.Response:
    raise httpx.ConnectTimeout("offline")


def test_request_limit_pauses_all_requests_without_blocking(api: ClientHarness) -> None:
    limit = {"error": {"status": 429, "message": "Too many requests", "reason": "QUOTA_EXCEEDED"}}
    api.spotify.answer("GET", "/me/player", limit, status=429, Retry_After="120")
    with pytest.raises(SpotifyClientError, match="QUOTA_EXCEEDED"):
        api.client.get_playback()
    api.spotify.answer("GET", "/me/player", status=204)
    api.now += 119
    with pytest.raises(SpotifyClientError, match="limit"):
        api.client.get_devices()
    assert len(api.spotify.calls("/devices")) == 0
    api.now += 1
    assert api.client.get_playback() is None


def test_missing_premium_is_recognized(api: ClientHarness) -> None:
    refusal = {"error": {"message": "Player command failed", "reason": "PREMIUM_REQUIRED"}}
    api.spotify.answer("POST", "/me/player/next", refusal, status=403)
    with pytest.raises(SpotifyPremiumRequiredError):
        api.client.next_track()
    api.spotify.answer("POST", "/me/player/next", {"error": {"message": "Restricted"}}, status=403)
    with pytest.raises(SpotifyClientError) as refused:
        api.client.next_track()
    assert not isinstance(refused.value, SpotifyPremiumRequiredError)


@pytest.mark.parametrize("body", [{"device": DEVICE}, [], "text"])
def test_unexpected_answers_become_client_errors(api: ClientHarness, body: Any) -> None:
    api.spotify.answer("GET", "/me/player", body)
    with pytest.raises(SpotifyClientError, match="Unexpected"):
        api.client.get_playback()
