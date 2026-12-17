import threading
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final, Self

from pc_daemon.models import SpotifyMockScenario
from pc_daemon.spotify.client import SpotifyClientError, SpotifyPlayback, SpotifyUser
from shared.protocol import (
    SpotifyDeviceItem,
    SpotifyPlaylistItem,
    SpotifyPlaylistSource,
)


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

_DEFAULT_USER_PLAYLISTS: Final[tuple[_MockPlaylistSpec, ...]] = (
    _MockPlaylistSpec(
        uri="spotify:playlist:mock-user-fav",
        name="Desk Favorites",
        tags=("user",),
        tracks=(("Daft Punk", "Instant Crush"), ("Radiohead", "Weird Fishes")),
    ),
    _MockPlaylistSpec(
        uri="spotify:playlist:mock-user-work",
        name="My Coding Mix",
        tags=("user",),
        tracks=(("Boards of Canada", "Dayvan Cowboy"), ("C418", "Sweden")),
    ),
)


class MockSpotifyClient:
    """In-memory Spotify backend for full end-to-end development and testing without Premium."""

    def __init__(
        self,
        *,
        user_id: str = "mock",
        display_name: str = "Mock User",
        authenticated: bool = True,
        devices: Sequence[SpotifyDeviceItem] | None = None,
        initial_volume: int = 55,
    ) -> None:
        self._lock = threading.Lock()
        self._user = SpotifyUser(id=user_id, display_name=display_name)
        self._authenticated = authenticated
        self._devices: list[SpotifyDeviceItem] = list(
            devices
            if devices is not None
            else (
                SpotifyDeviceItem(id="mock-pc", name="Desktop PC", is_active=True),
                SpotifyDeviceItem(id="mock-phone", name="Phone", is_active=False),
            )
        )
        self._catalog: dict[str, _MockPlaylistSpec] = {
            spec.uri: spec for spec in (*_DEFAULT_MOCK_CATALOG, *_DEFAULT_USER_PLAYLISTS)
        }
        self._volume = max(0, min(100, initial_volume))
        self._is_playing = False
        self._playlist_uri: str | None = None
        self._track_index = 0

    @classmethod
    def for_scenario(cls, scenario: SpotifyMockScenario) -> Self:
        match scenario:
            case SpotifyMockScenario.READY:
                return cls()
            case SpotifyMockScenario.IDLE_DEVICES:
                return cls(
                    devices=(
                        SpotifyDeviceItem(id="mock-pc", name="Desktop PC"),
                        SpotifyDeviceItem(id="mock-phone", name="Phone"),
                    )
                )
            case SpotifyMockScenario.NO_DEVICES:
                return cls(devices=())
            case SpotifyMockScenario.UNLINKED:
                return cls(authenticated=False)

    def is_authenticated(self) -> bool:
        with self._lock:
            return self._authenticated

    @property
    def user(self) -> SpotifyUser:
        return self._user

    def get_user(self) -> SpotifyUser:
        with self._lock:
            self._require_auth_locked()
            return self._user

    def set_authenticated(self, authenticated: bool) -> None:
        with self._lock:
            self._authenticated = authenticated

    def spawn_pc_device(self) -> SpotifyDeviceItem:
        """Simulate launching the desktop Spotify app so a PC Connect device appears."""
        with self._lock:
            for dev in self._devices:
                if dev.id == "mock-pc":
                    return dev
            pc_dev = SpotifyDeviceItem(id="mock-pc", name="Desktop PC", is_active=True)
            self._devices = [
                SpotifyDeviceItem(id=d.id, name=d.name, is_active=False) for d in self._devices
            ]
            self._devices.insert(0, pc_dev)
            return pc_dev

    def get_playback(self) -> SpotifyPlayback | None:
        with self._lock:
            self._require_auth_locked()
            active = self._active_device_locked()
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

    def get_devices(self) -> tuple[SpotifyDeviceItem, ...]:
        with self._lock:
            self._require_auth_locked()
            return tuple(self._devices)

    def get_user_playlists(self) -> tuple[SpotifyPlaylistItem, ...]:
        with self._lock:
            self._require_auth_locked()
            return tuple(
                SpotifyPlaylistItem(uri=spec.uri, name=spec.name, source=SpotifyPlaylistSource.USER)
                for spec in _DEFAULT_USER_PLAYLISTS
            )

    def search_playlists(self, query: str, limit: int = 10) -> tuple[SpotifyPlaylistItem, ...]:
        with self._lock:
            self._require_auth_locked()
            tokens = {tok.lower() for tok in query.split() if tok.strip()}
            scored: list[tuple[int, _MockPlaylistSpec]] = []
            for spec in _DEFAULT_MOCK_CATALOG:
                overlap = sum(1 for tok in tokens if tok in spec.tags or tok in spec.name.lower())
                if overlap > 0:
                    scored.append((overlap, spec))
            scored.sort(key=lambda pair: (-pair[0], pair[1].uri))
            matches = [spec for _, spec in scored] or list(_DEFAULT_MOCK_CATALOG)
            return tuple(
                SpotifyPlaylistItem(
                    uri=spec.uri,
                    name=spec.name,
                    source=SpotifyPlaylistSource.DISCOVERED,
                )
                for spec in matches[:limit]
            )

    def play(self, device_id: str, context_uri: str | None = None) -> None:
        with self._lock:
            self._require_auth_locked()
            self._activate_device_locked(device_id)
            if context_uri is not None:
                if context_uri not in self._catalog:
                    raise SpotifyClientError(
                        f"Unknown playlist URI: {context_uri}", status_code=404
                    )
                self._playlist_uri = context_uri
                self._track_index = 0
            elif self._playlist_uri is None:
                self._playlist_uri = _DEFAULT_USER_PLAYLISTS[0].uri
                self._track_index = 0
            self._is_playing = True

    def pause(self, device_id: str | None = None) -> None:
        with self._lock:
            self._require_auth_locked()
            if device_id is not None:
                self._activate_device_locked(device_id)
            self._is_playing = False

    def next_track(self, device_id: str | None = None) -> None:
        with self._lock:
            self._require_auth_locked()
            if device_id is not None:
                self._activate_device_locked(device_id)
            self._track_index += 1

    def previous_track(self, device_id: str | None = None) -> None:
        with self._lock:
            self._require_auth_locked()
            if device_id is not None:
                self._activate_device_locked(device_id)
            self._track_index -= 1

    def set_volume(self, volume_percent: int, device_id: str | None = None) -> None:
        with self._lock:
            self._require_auth_locked()
            if device_id is not None:
                self._activate_device_locked(device_id)
            self._volume = max(0, min(100, volume_percent))

    def transfer_playback(self, device_id: str, *, play: bool = False) -> None:
        with self._lock:
            self._require_auth_locked()
            self._activate_device_locked(device_id)
            if play:
                if self._playlist_uri is None:
                    self._playlist_uri = _DEFAULT_USER_PLAYLISTS[0].uri
                self._is_playing = True

    def _require_auth_locked(self) -> None:
        if not self._authenticated:
            raise SpotifyClientError("Spotify account not linked", status_code=401)

    def _active_device_locked(self) -> SpotifyDeviceItem | None:
        return next((d for d in self._devices if d.is_active), None)

    def _activate_device_locked(self, device_id: str) -> SpotifyDeviceItem:
        found = next((d for d in self._devices if d.id == device_id), None)
        if found is None:
            raise SpotifyClientError(f"Unknown Spotify device: {device_id}", status_code=404)
        self._devices = [
            SpotifyDeviceItem(id=d.id, name=d.name, is_active=(d.id == device_id))
            for d in self._devices
        ]
        return next(d for d in self._devices if d.is_active)
