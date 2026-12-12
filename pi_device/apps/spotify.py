from typing import Any

from PIL import ImageFont
from PIL.ImageDraw import ImageDraw

from pi_device.apps.base import AppContext, GizmoApp, Hints, Rect, StatusBadge
from pi_device.input_events import ButtonEvent, InputEvent
from shared.mqtt_client import MqttRoute
from shared.mqtt_topics import PcTopics, PiTopics
from shared.protocol import (
    AppMode,
    ButtonControl,
    ButtonGesture,
    SpotifyAction,
    SpotifyCommandPayload,
    SpotifyDevicesPayload,
    SpotifyPlaylistsPayload,
    SpotifyStatePayload,
)

FONT_SMALL = ImageFont.load_default(size=9)
FONT_MAIN = ImageFont.load_default(size=11)

COLOR_ACCENT = (46, 213, 115)
COLOR_TEXT = (245, 248, 255)
COLOR_MUTED = (160, 175, 195)
COLOR_OFFLINE = (235, 165, 80)


def _truncate(
    draw: ImageDraw, text: str, font: ImageFont.FreeTypeFont | ImageFont.ImageFont, max_w: int
) -> str:
    if draw.textlength(text, font=font) <= max_w:
        return text
    while text and draw.textlength(text + "..", font=font) > max_w:
        text = text[:-1]
    return text + ".."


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
            self._send_cmd(ctx, SpotifyCommandPayload(action=SpotifyAction.REFRESH))

    def on_input(self, event: InputEvent, ctx: AppContext) -> None:
        if not ctx.pc_online:
            return

        if not self._state.linked:
            if (
                isinstance(event, ButtonEvent)
                and event.button == ButtonControl.GREEN
                and event.gesture == ButtonGesture.SHORT
            ):
                self._send_cmd(ctx, SpotifyCommandPayload(action=SpotifyAction.REQUEST_LOGIN))
            return

        # TODO(spotify): handle Now Playing, Playlists, and Devices views (encoder + buttons).
        if isinstance(event, ButtonEvent):
            if event.button == ButtonControl.GREEN and event.gesture == ButtonGesture.SHORT:
                self._send_cmd(ctx, SpotifyCommandPayload(action=SpotifyAction.PLAY_PAUSE))
            elif event.button == ButtonControl.GREEN and event.gesture == ButtonGesture.DOUBLE:
                self._send_cmd(ctx, SpotifyCommandPayload(action=SpotifyAction.NEXT))
            elif event.button == ButtonControl.RED and event.gesture == ButtonGesture.DOUBLE:
                self._send_cmd(ctx, SpotifyCommandPayload(action=SpotifyAction.PREVIOUS))

    def render_body(self, draw: ImageDraw, box: Rect, ctx: AppContext) -> None:
        x0, y0, x1, _y1 = box
        width = x1 - x0 - 6

        if not ctx.pc_online:
            draw.text((x0 + 4, y0 + 5), "PC offline", font=FONT_MAIN, fill=COLOR_OFFLINE)
            draw.text((x0 + 4, y0 + 21), "Waiting MQTT...", font=FONT_SMALL, fill=COLOR_MUTED)
            return

        if not self._state.linked:
            draw.text((x0 + 4, y0 + 4), "Spotify", font=FONT_MAIN, fill=COLOR_ACCENT)
            draw.text((x0 + 4, y0 + 20), "Not linked", font=FONT_SMALL, fill=COLOR_MUTED)
            return

        artist = _truncate(draw, self._state.artist_name or "Spotify", FONT_SMALL, width)
        track = _truncate(draw, self._state.track_name or "Idle", FONT_MAIN, width)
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
            meta = _truncate(draw, " ".join(meta_parts), FONT_SMALL, width)
            draw.text((x0 + 3, y0 + 27), meta, font=FONT_SMALL, fill=COLOR_MUTED)

    def get_hints(self, ctx: AppContext) -> Hints:
        if not ctx.pc_online:
            return Hints()
        if not self._state.linked:
            return Hints(green="Login", red="Hold:Menu")
        return Hints(
            green="Pause" if self._state.is_playing else "Play",
            red="Lists",
        )

    def get_status_badge(self, ctx: AppContext) -> StatusBadge | None:
        if ctx.pc_online and self._state.linked and self._state.is_playing:
            return StatusBadge(">", color=COLOR_ACCENT)
        return None

    def _on_state(self, state: SpotifyStatePayload, ctx: AppContext) -> None:
        self._state = state
        ctx.pc_online = True
        ctx.request_redraw()

    def _on_playlists(self, playlists: SpotifyPlaylistsPayload, ctx: AppContext) -> None:
        self._playlists = playlists
        ctx.request_redraw()

    def _on_devices(self, devices: SpotifyDevicesPayload, ctx: AppContext) -> None:
        self._devices = devices
        ctx.request_redraw()

    def _send_cmd(self, ctx: AppContext, cmd: SpotifyCommandPayload) -> None:
        ctx.publisher.publish(PiTopics.SPOTIFY_CMD, cmd)
