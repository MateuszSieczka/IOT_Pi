from collections.abc import Sequence
from dataclasses import dataclass, replace
from enum import StrEnum
from typing import Final, Self

from pi_device.spotify.client import (
    SpotifyClientError,
    SpotifyPlayback,
    SpotifyUnreachableError,
    SpotifyUser,
)
from pi_device.spotify.models import SpotifyDevice, SpotifyPlaylist


@dataclass(frozen=True, slots=True)
class _MockPlaylistSpec:
    uri: str
    name: str
    tags: tuple[str, ...]
    tracks: tuple[tuple[str, str], ...]


_DEFAULT_MOCK_CATALOG: Final[tuple[_MockPlaylistSpec, ...]] = (
    _MockPlaylistSpec(
        uri="spotify:playlist:mock-cozy-1",
        name="Cozy Rain Acoustic",
        tags=("cozy", "rainy", "acoustic", "autumn", "indie", "jazz", "folk"),
        tracks=(
            ("Bon Iver", "Holocene"),
            ("Novo Amor", "Anchor"),
            ("Iron & Wine", "Flightless Bird"),
        ),
    ),
    _MockPlaylistSpec(
        uri="spotify:playlist:mock-cozy-2",
        name="Fireplace Lo-Fi Jazz",
        tags=("cozy", "rainy", "jazz", "lofi", "warm", "autumn"),
        tracks=(
            ("Nujabes", "Feather"),
            ("Bill Evans", "Peace Piece"),
            ("Jinsang", "Affection"),
        ),
    ),
    _MockPlaylistSpec(
        uri="spotify:playlist:mock-cozy-3",
        name="Warm Autumn Folk",
        tags=("cozy", "autumn", "folk", "warm", "acoustic"),
        tracks=(("Fleet Foxes", "Helplessness Blues"), ("Jose Gonzalez", "Heartbeats")),
    ),
    _MockPlaylistSpec(
        uri="spotify:playlist:mock-focus-1",
        name="Deep Focus Coding",
        tags=("focus", "coding", "instrumental", "lofi", "ambient", "concentration"),
        tracks=(("Tycho", "Awake"), ("Nils Frahm", "Says"), ("Rival Consoles", "Recovery")),
    ),
    _MockPlaylistSpec(
        uri="spotify:playlist:mock-focus-2",
        name="Lo-Fi Study Beats",
        tags=("focus", "coding", "lofi", "beats", "concentration"),
        tracks=(("Kupla", "Kingdom in Blue"), ("Idealism", "Controlla"), ("SwuM", "Show Me")),
    ),
    _MockPlaylistSpec(
        uri="spotify:playlist:mock-focus-3",
        name="Ambient Concentration",
        tags=("focus", "ambient", "instrumental", "concentration"),
        tracks=(("Brian Eno", "An Ending"), ("Stars of the Lid", "Requiem")),
    ),
    _MockPlaylistSpec(
        uri="spotify:playlist:mock-chill-1",
        name="Downtempo Chillout",
        tags=("chill", "downtempo", "electronic", "afternoon", "chillhop"),
        tracks=(("Bonobo", "Cirrus"), ("Khruangbin", "Time"), ("Four Tet", "Lush")),
    ),
    _MockPlaylistSpec(
        uri="spotify:playlist:mock-chill-2",
        name="Mellow Indie Soul",
        tags=("chill", "mellow", "indie", "soul", "afternoon"),
        tracks=(("Men I Trust", "Show Me How"), ("Tame Impala", "Yes I'm Changing")),
    ),
    _MockPlaylistSpec(
        uri="spotify:playlist:mock-upbeat-1",
        name="Sunny Feel Good Indie",
        tags=("upbeat", "indie", "feel", "good", "sunny", "morning", "energy"),
        tracks=(
            ("Parcels", "Tieduprightnow"),
            ("Phoenix", "Lisztomania"),
            ("Two Door Cinema Club", "What You Know"),
        ),
    ),
    _MockPlaylistSpec(
        uri="spotify:playlist:mock-upbeat-2",
        name="Morning Groove & Funk",
        tags=("upbeat", "sunny", "groove", "funk", "house", "morning", "energy"),
        tracks=(
            ("Daft Punk", "Around the World"),
            ("Jungle", "Busy Earnin'"),
            ("Kaytranada", "10%"),
        ),
    ),
    _MockPlaylistSpec(
        uri="spotify:playlist:mock-night-1",
        name="Midnight Synthwave Drive",
        tags=("night", "late", "midnight", "drive", "synthwave", "electronic", "ambient"),
        tracks=(
            ("Kavinsky", "Nightcall"),
            ("The Midnight", "Sunset"),
            ("Timecop1983", "On the Run"),
        ),
    ),
    _MockPlaylistSpec(
        uri="spotify:playlist:mock-night-2",
        name="Late Night Ambient",
        tags=("night", "late", "midnight", "ambient", "lofi", "chill"),
        tracks=(("Burial", "Archangel"), ("Aphex Twin", "Rhubarb"), ("Bicep", "Glue")),
    ),
)


class SpotifyMockScenario(StrEnum):
    """Starting situation of the simulated Spotify."""

    READY = "ready"
    IDLE_DEVICES = "idle-devices"
    NO_DEVICES = "no-devices"
    UNLINKED = "unlinked"
    NO_INTERNET = "no-internet"


class MockSpotifyClient:
    """In-memory Spotify for development and tests without an account."""

    def __init__(
        self,
        *,
        user_id: str = "mock",
        display_name: str = "Mock User",
        devices: Sequence[SpotifyDevice] | None = None,
        initial_volume: int = 55,
        is_reachable: bool = True,
    ) -> None:
        self._user = SpotifyUser(id=user_id, display_name=display_name)
        self._devices: tuple[SpotifyDevice, ...] = (
            tuple(devices)
            if devices is not None
            else (
                SpotifyDevice(id="mock-pc", name="Desktop PC", is_active=True),
                SpotifyDevice(id="mock-phone", name="Phone"),
            )
        )
        self._catalog = {spec.uri: spec for spec in _DEFAULT_MOCK_CATALOG}
        self._volume = initial_volume
        self._is_playing = False
        self._playlist_uri: str | None = None
        self._track_index = 0
        self.is_reachable = is_reachable

    @classmethod
    def for_scenario(cls, scenario: SpotifyMockScenario) -> Self:
        match scenario:
            case SpotifyMockScenario.READY | SpotifyMockScenario.UNLINKED:
                return cls()
            case SpotifyMockScenario.IDLE_DEVICES:
                return cls(
                    devices=(
                        SpotifyDevice(id="mock-pc", name="Desktop PC"),
                        SpotifyDevice(id="mock-phone", name="Phone"),
                    )
                )
            case SpotifyMockScenario.NO_DEVICES:
                return cls(devices=())
            case SpotifyMockScenario.NO_INTERNET:
                return cls(is_reachable=False)

    def launch_on_pc(self) -> bool:
        """Simulate starting the Spotify app on the PC, which adds it to the devices."""
        if not any(device.id == "mock-pc" for device in self._devices):
            self._devices = (SpotifyDevice(id="mock-pc", name="Desktop PC"), *self._devices)
            self._activate("mock-pc")
        return True

    def get_user(self) -> SpotifyUser:
        return self._user

    def get_playback(self) -> SpotifyPlayback | None:
        self._require_connection()
        active = next((d for d in self._devices if d.is_active), None)
        if active is None or self._playlist_uri is None:
            return None
        spec = self._catalog[self._playlist_uri]
        artist, track = spec.tracks[self._track_index % len(spec.tracks)]
        return SpotifyPlayback(
            is_playing=self._is_playing,
            track_name=track,
            artist_name=artist,
            volume_percent=self._volume,
            device_id=active.id,
            device_name=active.name,
            playlist_uri=spec.uri,
            playlist_name=spec.name,
        )

    def get_devices(self) -> tuple[SpotifyDevice, ...]:
        self._require_connection()
        return self._devices

    def search_playlists(self, query: str, limit: int = 10) -> tuple[SpotifyPlaylist, ...]:
        self._require_connection()
        words = query.lower().split()
        scored: list[tuple[int, _MockPlaylistSpec]] = []
        for spec in _DEFAULT_MOCK_CATALOG:
            score = sum(1 for word in words if word in spec.tags or word in spec.name.lower())
            if score > 0:
                scored.append((score, spec))
        scored.sort(key=lambda pair: (-pair[0], pair[1].uri))
        return tuple(SpotifyPlaylist(spec.uri, spec.name) for _score, spec in scored[:limit])

    def play(self, device_id: str, context_uri: str | None = None) -> None:
        self._require_connection()
        self._activate(device_id)
        if context_uri is not None:
            if context_uri not in self._catalog:
                raise SpotifyClientError(f"Unknown playlist URI: {context_uri}", status_code=404)
            self._playlist_uri = context_uri
            self._track_index = 0
        elif self._playlist_uri is None:
            self._playlist_uri = _DEFAULT_MOCK_CATALOG[0].uri
        self._is_playing = True

    def pause(self, device_id: str | None = None) -> None:
        self._require_connection()
        self._is_playing = False

    def next_track(self, device_id: str | None = None) -> None:
        self._require_connection()
        self._track_index += 1

    def previous_track(self, device_id: str | None = None) -> None:
        self._require_connection()
        self._track_index -= 1

    def set_volume(self, volume_percent: int, device_id: str | None = None) -> None:
        self._require_connection()
        self._volume = volume_percent

    def transfer_playback(self, device_id: str, *, play: bool = False) -> None:
        self._require_connection()
        self._activate(device_id)
        self._is_playing = play and self._playlist_uri is not None

    def _require_connection(self) -> None:
        if not self.is_reachable:
            raise SpotifyUnreachableError("Simulated lack of internet")

    def _activate(self, device_id: str) -> None:
        if all(device.id != device_id for device in self._devices):
            raise SpotifyClientError(f"Unknown Spotify device: {device_id}", status_code=404)
        self._devices = tuple(
            replace(device, is_active=device.id == device_id) for device in self._devices
        )
