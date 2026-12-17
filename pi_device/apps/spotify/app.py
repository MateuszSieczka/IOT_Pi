from typing import Any, Final

from pi_device.apps.base import AppContext, StatusBadge
from pi_device.apps.spotify.devices import DevicesView
from pi_device.apps.spotify.now_playing import NowPlayingView
from pi_device.apps.spotify.playlists import PlaylistsView
from pi_device.apps.spotify.setup import create_link_account_view, create_no_device_view
from pi_device.apps.spotify.view import ViewId
from pi_device.apps.views import ViewApp
from pi_device.ui.icons import Icon, InlineIcon
from pi_device.ui.theme import COLOR_GREEN
from shared.mqtt_client import MqttRoute
from shared.mqtt_topics import PcTopics, PiTopics
from shared.protocol import (
    AppMode,
    SpotifyCancelPendingCmd,
    SpotifyCommand,
    SpotifyDevicesPayload,
    SpotifyPlaylistsPayload,
    SpotifyStatePayload,
    SpotifyStatus,
)

_PLAYING_BADGE: Final[StatusBadge] = StatusBadge("♪", color=COLOR_GREEN)


def _home_view(status: SpotifyStatus) -> ViewId:
    match status:
        case SpotifyStatus.UNLINKED:
            return ViewId.LINK_ACCOUNT
        case SpotifyStatus.NO_DEVICES:
            return ViewId.NO_DEVICE
        case _:
            return ViewId.NOW_PLAYING


class SpotifyApp(ViewApp[ViewId, SpotifyCommand]):
    """Spotify controller; it talks to the PC only over MQTT."""

    mode = AppMode.SPOTIFY
    title = "Spotify"
    icon = Icon.SPOTIFY
    status_icon = InlineIcon.SPOTIFY
    accent = COLOR_GREEN
    needs_pc = True

    def __init__(self) -> None:
        self._status = SpotifyStatus.UNLINKED
        self._device_name = ""
        self._now_playing = NowPlayingView()
        self._playlists = PlaylistsView()
        self._devices = DevicesView()
        super().__init__(
            views={
                ViewId.LINK_ACCOUNT: create_link_account_view(),
                ViewId.NO_DEVICE: create_no_device_view(),
                ViewId.NOW_PLAYING: self._now_playing,
                ViewId.PLAYLISTS: self._playlists,
                ViewId.DEVICES: self._devices,
            },
            home=_home_view(self._status),
        )

    def routes(self, ctx: AppContext) -> tuple[MqttRoute[Any], ...]:
        return (
            MqttRoute(PcTopics.SPOTIFY_STATE, lambda msg: self._on_state(msg, ctx)),
            MqttRoute(PcTopics.SPOTIFY_PLAYLISTS, lambda msg: self._on_playlists(msg, ctx)),
            MqttRoute(PcTopics.SPOTIFY_DEVICES, lambda msg: self._on_devices(msg, ctx)),
        )

    def send(self, command: SpotifyCommand, ctx: AppContext) -> None:
        ctx.publisher.publish(PiTopics.SPOTIFY_CMD, command)

    def on_enter(self, ctx: AppContext) -> None:
        super().on_enter(ctx)
        if self._status == SpotifyStatus.CHOOSE_DEVICE:
            self.open_view(ViewId.DEVICES)

    def on_exit(self, ctx: AppContext) -> None:
        # An abandoned request would reopen the device list whenever a device shows up later.
        may_wait = self._status in (SpotifyStatus.CHOOSE_DEVICE, SpotifyStatus.NO_DEVICES)
        if ctx.pc_online and may_wait:
            self.send(SpotifyCancelPendingCmd(), ctx)

    def get_status_text(self, ctx: AppContext) -> str:
        return self._device_name if ctx.pc_online else ""

    def get_status_badge(self, ctx: AppContext) -> StatusBadge | None:
        playing = ctx.pc_online and self._status == SpotifyStatus.PLAYING
        return _PLAYING_BADGE if playing else None

    def _on_state(self, state: SpotifyStatePayload, ctx: AppContext) -> None:
        waited_for_device = self._status == SpotifyStatus.CHOOSE_DEVICE
        waits_for_device = state.status == SpotifyStatus.CHOOSE_DEVICE
        self._status = state.status
        self._device_name = state.device_name
        self._now_playing.update(state)
        self._devices.set_playback_waits(waits_for_device)
        self._navigator.set_home(_home_view(state.status))

        choice_started = waits_for_device and not waited_for_device
        choice_ended = waited_for_device and not waits_for_device
        if choice_started or (waits_for_device and self._navigator.at_home):
            self.open_view(ViewId.DEVICES)
        elif state.status == SpotifyStatus.UNLINKED or (
            choice_ended and self.current_view == ViewId.DEVICES
        ):
            self._navigator.go_home()
        ctx.request_redraw()

    def _on_playlists(self, playlists: SpotifyPlaylistsPayload, ctx: AppContext) -> None:
        self._playlists.update(playlists)
        ctx.request_redraw()

    def _on_devices(self, devices: SpotifyDevicesPayload, ctx: AppContext) -> None:
        self._devices.update(devices)
        ctx.request_redraw()
