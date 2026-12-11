from typing import Any

from PIL import ImageFont
from PIL.ImageDraw import ImageDraw

from pi_device.apps.base import AppContext, GizmoApp, Hints, Rect
from pi_device.input_events import ButtonEvent, EncoderEvent, InputEvent
from shared.mqtt_client import MqttRoute
from shared.mqtt_topics import PcTopics, PiTopics
from shared.protocol import AppMode, AppStatePayload, ButtonInputPayload, EncoderInputPayload

FONT_SMALL = ImageFont.load_default(size=9)
FONT_MAIN = ImageFont.load_default(size=12)

COLOR_PROFILE = (100, 210, 255)
COLOR_APP = (255, 255, 255)
COLOR_ENCODER = (160, 175, 195)
COLOR_OFFLINE = (235, 165, 80)


def _truncate(
    draw: ImageDraw, text: str, font: ImageFont.FreeTypeFont | ImageFont.ImageFont, max_w: int
) -> str:
    if draw.textlength(text, font=font) <= max_w:
        return text
    while text and draw.textlength(text + "..", font=font) > max_w:
        text = text[:-1]
    return text + ".."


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
        ctx.pc_online = True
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
        profile_txt = _truncate(draw, state.profile, FONT_SMALL, width)
        app_txt = _truncate(draw, state.app_name, FONT_MAIN, width)

        draw.text((x0 + 3, y0 + 2), profile_txt, font=FONT_SMALL, fill=COLOR_PROFILE)
        draw.text((x0 + 3, y0 + 13), app_txt, font=FONT_MAIN, fill=COLOR_APP)

        if state.encoder_hint:
            enc_txt = _truncate(draw, f"<> {state.encoder_hint}", FONT_SMALL, width)
            draw.text((x0 + 3, y0 + 27), enc_txt, font=FONT_SMALL, fill=COLOR_ENCODER)

    def get_hints(self, ctx: AppContext) -> Hints:
        if not ctx.pc_online:
            return Hints()
        return Hints(green=self._state.green_hint, red=self._state.red_hint)
