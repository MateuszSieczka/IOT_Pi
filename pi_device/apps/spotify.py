from typing import Any, Final

from PIL.ImageDraw import ImageDraw
from PIL.ImageFont import FreeTypeFont

from pi_device.apps.base import AppContext, GizmoApp, Hints, Rect, StatusBadge
from pi_device.hardware.base import RgbColor
from pi_device.input_events import ButtonEvent, InputEvent
from pi_device.ui.fonts import load_font, truncate_text
from shared.mqtt_client import MqttRoute
from shared.mqtt_topics import PcTopics, PiTopics
from shared.protocol import (
    AppMode,
    ButtonControl,
    ButtonGesture,
    SpotifyCommand,
    SpotifyDevicesPayload,
    SpotifyNextCmd,
    SpotifyOpenPcAppCmd,
    SpotifyPlaylistsPayload,
    SpotifyPlayPauseCmd,
    SpotifyPreviousCmd,
    SpotifyRefreshCmd,
    SpotifyRequestLoginCmd,
    SpotifyStatePayload,
    SpotifyStatus,
)

FONT_SMALL: Final[FreeTypeFont] = load_font(9)
FONT_MAIN: Final[FreeTypeFont] = load_font(11)

COLOR_ACCENT: Final[RgbColor] = (46, 213, 115)
COLOR_TEXT: Final[RgbColor] = (245, 248, 255)
COLOR_MUTED: Final[RgbColor] = (160, 175, 195)
COLOR_OFFLINE: Final[RgbColor] = (235, 165, 80)


class SpotifyApp(GizmoApp):
    """Mini-OS Spotify controller skeleton (talks to pc_daemon exclusively over MQTT).

    TODO(spotify): implement Now Playing / Playlists / Devices subviews per docs/spotify.md.
    """

    mode = AppMode.SPOTIFY
    title = "Spotify"
    short_tag = "SPOT"

    def __init__(self) -> None:
        self._state = SpotifyStatePayload()
        self._playlists = SpotifyPlaylistsPayload()
        self._devices = SpotifyDevicesPayload()

    def routes(self, ctx: AppContext) -> tuple[MqttRoute[Any], ...]:
        return (
            MqttRoute(PcTopics.SPOTIFY_STATE, lambda msg: self._on_state(msg, ctx)),
            MqttRoute(PcTopics.SPOTIFY_PLAYLISTS, lambda msg: self._on_playlists(msg, ctx)),
            MqttRoute(PcTopics.SPOTIFY_DEVICES, lambda msg: self._on_devices(msg, ctx)),
        )

    def on_enter(self, ctx: AppContext) -> None:
        if ctx.pc_online:
            self._send_cmd(ctx, SpotifyRefreshCmd())

    def on_input(self, event: InputEvent, ctx: AppContext) -> None:
        if not ctx.pc_online or not isinstance(event, ButtonEvent):
            return

        match self._state.status:
            case SpotifyStatus.UNLINKED:
                if event == ButtonEvent(ButtonControl.GREEN, ButtonGesture.SHORT):
                    self._send_cmd(ctx, SpotifyRequestLoginCmd())
            case SpotifyStatus.NO_DEVICES:
                if event == ButtonEvent(ButtonControl.GREEN, ButtonGesture.SHORT):
                    self._send_cmd(ctx, SpotifyOpenPcAppCmd())
            case _:
                # TODO(spotify): handle Playlists and Devices views + encoder volume/scroll.
                if event == ButtonEvent(ButtonControl.GREEN, ButtonGesture.SHORT):
                    self._send_cmd(ctx, SpotifyPlayPauseCmd())
                elif event == ButtonEvent(ButtonControl.GREEN, ButtonGesture.DOUBLE):
                    self._send_cmd(ctx, SpotifyNextCmd())
                elif event == ButtonEvent(ButtonControl.RED, ButtonGesture.DOUBLE):
                    self._send_cmd(ctx, SpotifyPreviousCmd())

    def render_body(self, draw: ImageDraw, box: Rect, ctx: AppContext) -> None:
        x0, y0, x1, _y1 = box
        width = x1 - x0 - 6

        if not ctx.pc_online:
            draw.text((x0 + 4, y0 + 5), "PC offline", font=FONT_MAIN, fill=COLOR_OFFLINE)
            draw.text((x0 + 4, y0 + 21), "Waiting MQTT...", font=FONT_SMALL, fill=COLOR_MUTED)
            return

        match self._state.status:
            case SpotifyStatus.UNLINKED:
                draw.text((x0 + 4, y0 + 4), "Spotify", font=FONT_MAIN, fill=COLOR_ACCENT)
                draw.text((x0 + 4, y0 + 20), "Not linked", font=FONT_SMALL, fill=COLOR_MUTED)
            case SpotifyStatus.NO_DEVICES:
                draw.text((x0 + 4, y0 + 4), "No device", font=FONT_MAIN, fill=COLOR_OFFLINE)
                draw.text((x0 + 4, y0 + 20), "Open Spotify", font=FONT_SMALL, fill=COLOR_MUTED)
            case _:
                artist = truncate_text(draw, self._state.artist_name or "Spotify", FONT_SMALL, width)
                track = truncate_text(draw, self._state.track_name or "Idle", FONT_MAIN, width)
                draw.text((x0 + 3, y0 + 2), artist, font=FONT_SMALL, fill=COLOR_ACCENT)
                draw.text((x0 + 3, y0 + 13), track, font=FONT_MAIN, fill=COLOR_TEXT)

                meta_parts: list[str] = []
                if self._state.mood is not None:
                    meta_parts.append(self._state.mood.value.capitalize())
                if self._state.temperature_c is not None:
                    meta_parts.append(f"{self._state.temperature_c:.0f}C")
                if self._state.volume_percent is not None:
                    meta_parts.append(f"{self._state.volume_percent}%")
                if meta_parts:
                    meta = truncate_text(draw, " ".join(meta_parts), FONT_SMALL, width)
                    draw.text((x0 + 3, y0 + 27), meta, font=FONT_SMALL, fill=COLOR_MUTED)

    def get_hints(self, ctx: AppContext) -> Hints:
        if not ctx.pc_online:
            return Hints()
        match self._state.status:
            case SpotifyStatus.UNLINKED:
                return Hints(green="Login", red="Hold:Menu")
            case SpotifyStatus.NO_DEVICES:
                return Hints(green="Open PC", red="Hold:Menu")
            case SpotifyStatus.PLAYING:
                return Hints(green="Pause", red="Lists")
            case _:
                return Hints(green="Play", red="Lists")

    def get_status_badge(self, ctx: AppContext) -> StatusBadge | None:
        if ctx.pc_online and self._state.status == SpotifyStatus.PLAYING:
            return StatusBadge(">", color=COLOR_ACCENT)
        return None

    def _on_state(self, state: SpotifyStatePayload, ctx: AppContext) -> None:
        self._state = state
        ctx.request_redraw()

    def _on_playlists(self, playlists: SpotifyPlaylistsPayload, ctx: AppContext) -> None:
        self._playlists = playlists
        ctx.request_redraw()

    def _on_devices(self, devices: SpotifyDevicesPayload, ctx: AppContext) -> None:
        self._devices = devices
        ctx.request_redraw()

    def _send_cmd(self, ctx: AppContext, cmd: SpotifyCommand) -> None:
        ctx.publisher.publish(PiTopics.SPOTIFY_CMD, cmd)
