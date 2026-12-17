from pi_device.apps.spotify.controls import NOW_PLAYING_CONTROLS, NowPlayingAction
from pi_device.apps.spotify.view import OPEN_PLAYLISTS, SpotifyReaction, SpotifyView, ViewId
from pi_device.apps.views import Open
from pi_device.ui.icons import InlineIcon
from pi_device.ui.layout import (
    Column,
    Element,
    Overflow,
    StatusItem,
    StatusLine,
    Text,
    TextStyle,
)
from pi_device.ui.theme import COLOR_GREEN, COLOR_TEXT
from shared.protocol import (
    SPOTIFY_VOLUME_STEP_PCT,
    SpotifyNextCmd,
    SpotifyPlayPauseCmd,
    SpotifyPreviousCmd,
    SpotifyStatePayload,
    SpotifyStatus,
    SpotifyVolumeDeltaCmd,
)


class NowPlayingView(SpotifyView[NowPlayingAction]):
    """Current track with transport and volume control."""

    def __init__(self) -> None:
        super().__init__(NowPlayingAction, NOW_PLAYING_CONTROLS)
        self._state = SpotifyStatePayload()
        self._unconfirmed_volume_delta = 0

    def update(self, state: SpotifyStatePayload) -> None:
        self._state = state
        self._unconfirmed_volume_delta = 0

    @property
    def volume_percent(self) -> int | None:
        """Return the volume including encoder turns the PC has not confirmed yet."""
        if self._state.volume_percent is None:
            return None
        change = self._unconfirmed_volume_delta * SPOTIFY_VOLUME_STEP_PCT
        return max(0, min(100, self._state.volume_percent + change))

    def perform(self, action: NowPlayingAction, delta: int) -> SpotifyReaction:
        match action:
            case NowPlayingAction.PLAY_PAUSE:
                return SpotifyReaction(command=SpotifyPlayPauseCmd())
            case NowPlayingAction.NEXT:
                return SpotifyReaction(command=SpotifyNextCmd())
            case NowPlayingAction.PREVIOUS:
                return SpotifyReaction(command=SpotifyPreviousCmd())
            case NowPlayingAction.CHANGE_VOLUME:
                return self._change_volume(delta)
            case NowPlayingAction.OPEN_PLAYLISTS:
                return OPEN_PLAYLISTS
            case NowPlayingAction.OPEN_DEVICES:
                return SpotifyReaction(navigate=Open(ViewId.DEVICES))

    def _change_volume(self, delta: int) -> SpotifyReaction:
        if self._state.volume_percent is None or delta == 0:
            return SpotifyReaction()
        self._unconfirmed_volume_delta += delta
        return SpotifyReaction(command=SpotifyVolumeDeltaCmd(delta=delta))

    def label(self, action: NowPlayingAction) -> str:
        match action:
            case NowPlayingAction.PLAY_PAUSE:
                return "Pause" if self._state.status == SpotifyStatus.PLAYING else "Play"
            case NowPlayingAction.NEXT:
                return "Next"
            case NowPlayingAction.PREVIOUS:
                return "Previous"
            case NowPlayingAction.CHANGE_VOLUME:
                return "Volume" if self._state.volume_percent is not None else ""
            case NowPlayingAction.OPEN_PLAYLISTS:
                return "Lists"
            case NowPlayingAction.OPEN_DEVICES:
                return "Devices"

    def compose(self) -> Element:
        artist = self._state.artist_name or "Spotify"
        track = self._state.track_name or "Nothing playing"
        return Column(
            (
                Text(artist, TextStyle.SMALL, COLOR_GREEN, Overflow.SCROLL),
                Text(track, TextStyle.TITLE, COLOR_TEXT, Overflow.SCROLL),
                StatusLine(self._status_items()),
            )
        )

    def _status_items(self) -> tuple[StatusItem, ...]:
        items: list[StatusItem] = []
        if self.volume_percent is not None:
            items.append(StatusItem(f"{self.volume_percent}%", InlineIcon.VOLUME))
        if self._state.mood is not None:
            items.append(StatusItem(self._state.mood.value.capitalize()))
        if self._state.temperature_c is not None and not self._state.track_name:
            items.append(StatusItem(f"{self._state.temperature_c:.0f}°C"))
        return tuple(items)
