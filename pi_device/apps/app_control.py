from dataclasses import replace
from typing import Any, Final

from pi_device.apps.base import APP_MENU_HINT, INPUT_SYMBOLS, AppContext, GizmoApp, Hint, Hints
from pi_device.color import RgbColor
from pi_device.input_events import ButtonEvent, EncoderEvent, InputEvent
from pi_device.ui.icons import Icon, InlineIcon
from pi_device.ui.layout import Column, Element, Label, Overflow, Text, TextStyle
from shared.controls import MappingSlot
from shared.mqtt_client import MqttRoute
from shared.mqtt_topics import PcTopics, PiTopics
from shared.protocol import AppMode, AppStatePayload, ButtonInputPayload, EncoderInputPayload

COLOR_PROFILE: Final[RgbColor] = (100, 210, 255)
COLOR_APP: Final[RgbColor] = (255, 255, 255)
COLOR_ENCODER: Final[RgbColor] = (160, 175, 195)
_ENCODER_SYMBOL: Final = replace(INPUT_SYMBOLS[MappingSlot.ENCODER_ROTATE], color=COLOR_ENCODER)


class AppControlApp(GizmoApp):
    """Controls the currently active Windows application via PC daemon."""

    mode = AppMode.APP
    title = "PC Control"
    icon = Icon.MONITOR
    status_icon = InlineIcon.MONITOR
    accent = COLOR_PROFILE
    needs_pc = True

    def __init__(self) -> None:
        self._state = AppStatePayload(app_name="Waiting PC", process_name="*")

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

    def compose(self, ctx: AppContext) -> Element:
        lines: list[Element] = [
            Text(ctx.profile.name, TextStyle.SMALL, COLOR_PROFILE, Overflow.SCROLL),
            Text(self._state.app_name, TextStyle.LARGE, COLOR_APP, Overflow.SCROLL),
        ]
        if self._state.encoder_hint:
            lines.append(
                Label(
                    _ENCODER_SYMBOL,
                    Text(self._state.encoder_hint, TextStyle.SMALL, COLOR_ENCODER, Overflow.SCROLL),
                )
            )
        return Column(tuple(lines))

    def get_hints(self, ctx: AppContext) -> Hints:
        return Hints(
            green=Hint(self._state.green_hint, MappingSlot.GREEN_SHORT)
            if self._state.green_hint
            else None,
            red=Hint(self._state.red_hint, MappingSlot.RED_SHORT)
            if self._state.red_hint
            else APP_MENU_HINT,
        )
