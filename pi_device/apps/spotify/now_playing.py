from pi_device.apps.spotify.controls import NOW_PLAYING_CONTROLS, NowPlayingAction
from pi_device.apps.spotify.view import (
    OPEN_PLAYLISTS,
    SpotifyActions,
    SpotifyReaction,
    SpotifyView,
    ViewId,
)
from pi_device.apps.views import Action, Open, react
from pi_device.spotify.models import (
    VOLUME_STEP_PCT,
    SpotifyNextCmd,
    SpotifyPlayPauseCmd,
    SpotifyPreviousCmd,
    SpotifyState,
    SpotifyStatus,
    SpotifyVolumeDeltaCmd,
)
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


class NowPlayingView(SpotifyView[NowPlayingAction]):
    """Current track with transport and volume control."""

    def __init__(self) -> None:
        super().__init__(NowPlayingAction, NOW_PLAYING_CONTROLS)
        self._state = SpotifyState()
        self._unconfirmed_volume_delta = 0

    def update(self, state: SpotifyState) -> None:
        self._state = state
        self._unconfirmed_volume_delta = 0

    @property
    def volume_percent(self) -> int | None:
        """Return the volume including encoder turns Spotify has not confirmed yet."""
        if self._state.volume_percent is None:
            return None
        change = self._unconfirmed_volume_delta * VOLUME_STEP_PCT
        return max(0, min(100, self._state.volume_percent + change))

    def actions(self) -> SpotifyActions[NowPlayingAction]:
        is_playing = self._state.status == SpotifyStatus.PLAYING
        has_volume = self._state.volume_percent is not None
        return {
            NowPlayingAction.PLAY_PAUSE: Action(
                "Pause" if is_playing else "Play", react(SpotifyPlayPauseCmd())
            ),
            NowPlayingAction.NEXT: Action("Next", react(SpotifyNextCmd())),
            NowPlayingAction.PREVIOUS: Action("Previous", react(SpotifyPreviousCmd())),
            NowPlayingAction.CHANGE_VOLUME: Action(
                "Volume", self._change_volume, enabled=has_volume
            ),
            NowPlayingAction.OPEN_PLAYLISTS: Action("Lists", OPEN_PLAYLISTS),
            NowPlayingAction.OPEN_DEVICES: Action("Devices", react(navigate=Open(ViewId.DEVICES))),
        }

    def _change_volume(self, movement: int) -> SpotifyReaction:
        if movement == 0:
            return SpotifyReaction()
        self._unconfirmed_volume_delta += movement
        return SpotifyReaction(command=SpotifyVolumeDeltaCmd(delta=movement))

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
