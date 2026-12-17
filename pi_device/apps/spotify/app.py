from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final, Protocol

from pi_device.apps.base import AppContext, StatusBadge
from pi_device.apps.spotify.devices import DevicesView
from pi_device.apps.spotify.now_playing import NowPlayingView
from pi_device.apps.spotify.playlists import PlaylistsView
from pi_device.apps.spotify.setup import (
    create_connecting_view,
    create_link_account_view,
    create_no_device_view,
    create_offline_view,
)
from pi_device.apps.spotify.view import ViewId
from pi_device.apps.views import ViewApp
from pi_device.completeness import require_all
from pi_device.spotify.models import (
    SpotifyCancelPendingCmd,
    SpotifyCommand,
    SpotifyDevices,
    SpotifyPlaylists,
    SpotifyState,
    SpotifyStatus,
    SpotifyUpdate,
)
from pi_device.ui.icons import Icon, InlineIcon
from pi_device.ui.theme import COLOR_GREEN
from shared.protocol import AppMode

_PLAYING_BADGE: Final[StatusBadge] = StatusBadge("♪", color=COLOR_GREEN)


@dataclass(frozen=True, slots=True)
class _Situation:
    """What a status means for the app: the view under all others and the connection."""

    home: ViewId
    is_connected: bool = True


_SITUATIONS: Final[Mapping[SpotifyStatus, _Situation]] = {
    SpotifyStatus.CONNECTING: _Situation(ViewId.CONNECTING, is_connected=False),
    SpotifyStatus.OFFLINE: _Situation(ViewId.OFFLINE, is_connected=False),
    SpotifyStatus.UNLINKED: _Situation(ViewId.LINK_ACCOUNT, is_connected=False),
    SpotifyStatus.NO_DEVICES: _Situation(ViewId.NO_DEVICE),
    SpotifyStatus.CHOOSE_DEVICE: _Situation(ViewId.NOW_PLAYING),
    SpotifyStatus.IDLE: _Situation(ViewId.NOW_PLAYING),
    SpotifyStatus.PLAYING: _Situation(ViewId.NOW_PLAYING),
    SpotifyStatus.PAUSED: _Situation(ViewId.NOW_PLAYING),
}
require_all(_SITUATIONS, SpotifyStatus, "situations for Spotify statuses")


class SpotifyControl(Protocol):
    """What the app needs from Spotify; results come back through SpotifyApp.show()."""

    def execute(self, command: SpotifyCommand) -> None: ...

    def set_active(self, is_active: bool) -> None: ...


class SpotifyApp(ViewApp[ViewId, SpotifyCommand]):
    """Spotify controller; it works without the PC."""

    mode = AppMode.SPOTIFY
    title = "Spotify"
    icon = Icon.SPOTIFY
    status_icon = InlineIcon.SPOTIFY
    accent = COLOR_GREEN

    def __init__(self, spotify: SpotifyControl) -> None:
        self._spotify = spotify
        self._state = SpotifyState()
        self._now_playing = NowPlayingView()
        self._playlists = PlaylistsView()
        self._devices = DevicesView()
        super().__init__(
            views={
                ViewId.CONNECTING: create_connecting_view(),
                ViewId.OFFLINE: create_offline_view(),
                ViewId.LINK_ACCOUNT: create_link_account_view(),
                ViewId.NO_DEVICE: create_no_device_view(),
                ViewId.NOW_PLAYING: self._now_playing,
                ViewId.PLAYLISTS: self._playlists,
                ViewId.DEVICES: self._devices,
            },
            home=_SITUATIONS[self._state.status].home,
        )

    def show(self, update: SpotifyUpdate, ctx: AppContext) -> None:
        """Take over news from Spotify."""
        match update:
            case SpotifyState():
                self._show_state(update)
            case SpotifyPlaylists():
                self._playlists.update(update)
            case SpotifyDevices():
                self._devices.update(update)
        ctx.request_redraw()

    def send(self, command: SpotifyCommand, ctx: AppContext) -> None:
        self._spotify.execute(command)

    def on_enter(self, ctx: AppContext) -> None:
        super().on_enter(ctx)
        self._spotify.set_active(True)
        if self._state.status == SpotifyStatus.CHOOSE_DEVICE:
            self.open_view(ViewId.DEVICES)

    def on_exit(self, ctx: AppContext) -> None:
        self._spotify.set_active(False)
        # An abandoned request would reopen the device list whenever a device shows up later.
        if self._state.status in (SpotifyStatus.CHOOSE_DEVICE, SpotifyStatus.NO_DEVICES):
            self._spotify.execute(SpotifyCancelPendingCmd())

    def is_connected(self, ctx: AppContext) -> bool:
        return _SITUATIONS[self._state.status].is_connected

    def get_status_text(self, ctx: AppContext) -> str:
        return self._state.device_name

    def get_status_badge(self, ctx: AppContext) -> StatusBadge | None:
        return _PLAYING_BADGE if self._state.status == SpotifyStatus.PLAYING else None

    def _show_state(self, state: SpotifyState) -> None:
        waited_for_device = self._state.status == SpotifyStatus.CHOOSE_DEVICE
        waits_for_device = state.status == SpotifyStatus.CHOOSE_DEVICE
        self._state = state
        self._now_playing.update(state)
        self._devices.set_playback_waits(waits_for_device)
        situation = _SITUATIONS[state.status]
        self._navigator.set_home(situation.home)

        choice_started = waits_for_device and not waited_for_device
        choice_ended = waited_for_device and not waits_for_device
        if choice_started or (waits_for_device and self._navigator.at_home):
            self.open_view(ViewId.DEVICES)
        elif not situation.is_connected or (
            choice_ended and self.current_view == ViewId.DEVICES
        ):
            self._navigator.go_home()
