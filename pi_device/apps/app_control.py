from typing import Any, Final

from PIL.ImageDraw import ImageDraw
from PIL.ImageFont import FreeTypeFont

from pi_device.apps.base import AppContext, GizmoApp, Hints, Rect
from pi_device.hardware.base import RgbColor
from pi_device.input_events import ButtonEvent, EncoderEvent, InputEvent
from pi_device.ui.fonts import load_font, truncate_text
from shared.mqtt_client import MqttRoute
from shared.mqtt_topics import PcTopics, PiTopics
from shared.protocol import AppMode, AppStatePayload, ButtonInputPayload, EncoderInputPayload

FONT_SMALL: Final[FreeTypeFont] = load_font(9)
FONT_MAIN: Final[FreeTypeFont] = load_font(12)

COLOR_PROFILE: Final[RgbColor] = (100, 210, 255)
COLOR_APP: Final[RgbColor] = (255, 255, 255)
COLOR_ENCODER: Final[RgbColor] = (160, 175, 195)
COLOR_OFFLINE: Final[RgbColor] = (235, 165, 80)


class AppControlApp(GizmoApp):
    """Controls the currently active Windows application via PC daemon."""

    mode = AppMode.APP
    title = "PC Control"
    short_tag = "APP"

    def __init__(self) -> None:
        self._state: AppStatePayload = AppStatePayload(
            profile="Default",
            app_name="Waiting PC",
            process_name="*",
        )

    def routes(self, ctx: AppContext) -> tuple[MqttRoute[Any], ...]:
        return (MqttRoute(PcTopics.APP_STATE, lambda state: self._handle_app_state(state, ctx)),)

    def _handle_app_state(self, state: AppStatePayload, ctx: AppContext) -> None:
        self._state = state
        ctx.request_redraw()

    def on_input(self, event: InputEvent, ctx: AppContext) -> None:
        match event:
            case ButtonEvent(button=button, gesture=gesture):
                ctx.publisher.publish(
                    PiTopics.APP_BUTTON,
                    ButtonInputPayload(button=button, gesture=gesture),
                )
            case EncoderEvent(delta=delta):
                ctx.publisher.publish(PiTopics.APP_ENCODER, EncoderInputPayload(delta=delta))

    def render_body(self, draw: ImageDraw, box: Rect, ctx: AppContext) -> None:
        x0, y0, x1, _y1 = box
        width = x1 - x0 - 4

        if not ctx.pc_online:
            draw.text((x0 + 4, y0 + 5), "PC offline", font=FONT_MAIN, fill=COLOR_OFFLINE)
            draw.text((x0 + 4, y0 + 21), "Waiting MQTT...", font=FONT_SMALL, fill=COLOR_ENCODER)
            return

        state = self._state
        profile_txt = truncate_text(draw, state.profile, FONT_SMALL, width)
        app_txt = truncate_text(draw, state.app_name, FONT_MAIN, width)

        draw.text((x0 + 3, y0 + 2), profile_txt, font=FONT_SMALL, fill=COLOR_PROFILE)
        draw.text((x0 + 3, y0 + 13), app_txt, font=FONT_MAIN, fill=COLOR_APP)

        if state.encoder_hint:
            enc_txt = truncate_text(draw, f"<> {state.encoder_hint}", FONT_SMALL, width)
            draw.text((x0 + 3, y0 + 27), enc_txt, font=FONT_SMALL, fill=COLOR_ENCODER)

    def get_hints(self, ctx: AppContext) -> Hints:
        if not ctx.pc_online:
            return Hints()
        return Hints(green=self._state.green_hint, red=self._state.red_hint)
