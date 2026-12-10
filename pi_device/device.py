import logging
import queue
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, TypeAlias

from pydantic import ValidationError

from pi_device.apps import AppContext, AppRegistry, GizmoApp
from pi_device.hardware.base import DisplayBackend, InputBackend, LedBackend
from pi_device.input_events import ButtonEvent, InputEvent, RfidEvent
from pi_device.ui import AppSwitcher, OledRenderer, SwitcherAction
from shared.mqtt_client import MqttPublisher, MqttRouter
from shared.mqtt_topics import PayloadT, PcToPi, PcToPiDir, PiToPc, PiToPcDir, TopicSpec
from shared.protocol import (
    AppMode,
    AppStatePayload,
    ButtonControl,
    ButtonGesture,
    ButtonInputPayload,
    DeviceStatus,
    EncoderInputPayload,
    FeedbackPayload,
    ModePayload,
    RfidPayload,
    StatusPayload,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class HardwareInputEvent:
    event: InputEvent


@dataclass(frozen=True, slots=True)
class MqttInboundEvent:
    topic: str
    payload: str


@dataclass(frozen=True, slots=True)
class MqttLinkEvent:
    connected: bool


@dataclass(frozen=True, slots=True)
class DeviceStopEvent:
    pass


DeviceEvent: TypeAlias = HardwareInputEvent | MqttInboundEvent | MqttLinkEvent | DeviceStopEvent


class GizmoDevice:
    """Mini-OS runtime orchestrating apps, inputs, MQTT state, and dirty-flag OLED rendering."""

    def __init__(
        self,
        registry: AppRegistry,
        display: DisplayBackend,
        inputs: InputBackend,
        leds: LedBackend,
        publisher: MqttPublisher[PiToPcDir],
        initial_mode: AppMode = AppMode.APP,
        min_frame_interval_s: float = 0.05,
    ) -> None:
        self._registry = registry
        self._display = display
        self._inputs = inputs
        self._leds = leds
        self._publisher = publisher
        self._min_frame_interval_s = min_frame_interval_s

        self._renderer = OledRenderer()
        self._switcher = AppSwitcher(registry.all())
        self._active_app: GizmoApp = registry.get(initial_mode)
        self._dirty = True
        self._last_render_at = 0.0
        self._current_ts = 0.0

        self._queue: queue.Queue[DeviceEvent] = queue.Queue()
        self._thread: threading.Thread | None = None

        self._ctx = AppContext(
            publish_button=self._publish_button,
            publish_encoder=self._publish_encoder,
            request_redraw=self.mark_dirty,
        )
        self._mqtt_router: MqttRouter[PcToPiDir] = MqttRouter()
        self._mqtt_router.register(PcToPi.APP_STATE, self._handle_app_state)
        self._mqtt_router.register(PcToPi.FEEDBACK, self._handle_feedback)
        self._mqtt_router.register(PcToPi.STATUS, self._handle_pc_status)

    @property
    def handled_topics(self) -> tuple[TopicSpec[PcToPiDir, Any], ...]:
        return self._mqtt_router.topics

    def register_mqtt_handler(
        self,
        topic: TopicSpec[PcToPiDir, PayloadT],
        handler: Callable[[PayloadT], None],
    ) -> None:
        """Register an additional PC->Pi MQTT handler without modifying GizmoDevice."""
        self._mqtt_router.register(topic, handler)

    @property
    def active_app(self) -> GizmoApp:
        return self._active_app

    @property
    def switcher(self) -> AppSwitcher:
        return self._switcher

    @property
    def context(self) -> AppContext:
        return self._ctx

    def mark_dirty(self) -> None:
        self._dirty = True

    def post(self, event: DeviceEvent) -> None:
        self._queue.put(event)

    def start(self) -> None:
        self._active_app.on_enter(self._ctx)
        self._inputs.start(lambda ev: self.post(HardwareInputEvent(ev)))
        self._thread = threading.Thread(target=self._run, name="gizmo-device", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._queue.put(DeviceStopEvent())
        if self._thread is not None:
            self._thread.join(timeout=3.0)
        self._inputs.stop()
        self._leds.clear()

    def handle_event(self, event: DeviceEvent, now: float | None = None) -> None:
        self._current_ts = time.monotonic() if now is None else now
        match event:
            case HardwareInputEvent(event=inp):
                self._handle_input(inp)
            case MqttLinkEvent(connected=connected):
                self._ctx.mqtt_connected = connected
                if connected:
                    self._publish_mode(self._active_app.mode)
                else:
                    self._ctx.pc_online = False
                self._dirty = True
            case MqttInboundEvent(topic=topic, payload=payload):
                self._handle_mqtt(topic, payload)

    def tick(self, now: float | None = None) -> None:
        """Expire feedback toasts and flush dirty frames within the FPS cap."""
        ts = time.monotonic() if now is None else now
        if self._ctx.feedback is not None and ts >= self._ctx.feedback_expires_at:
            self._ctx.feedback = None
            self._dirty = True

        if self._dirty and (ts - self._last_render_at) >= self._min_frame_interval_s:
            self.render_now(ts)

    def render_now(self, now: float | None = None) -> None:
        frame = self._renderer.render(
            active_app=self._active_app,
            all_apps=self._registry.all(),
            switcher=self._switcher,
            ctx=self._ctx,
        )
        self._display.show(frame)
        self._active_app.render_leds(self._leds, self._ctx)
        self._dirty = False
        self._last_render_at = time.monotonic() if now is None else now

    def _run(self) -> None:
        self.render_now()
        while True:
            try:
                event = self._queue.get(timeout=0.04)
            except queue.Empty:
                self.tick()
                continue

            if isinstance(event, DeviceStopEvent):
                return
            self.handle_event(event)
            self.tick()

    def _handle_input(self, event: InputEvent) -> None:
        if isinstance(event, RfidEvent):
            self._publisher.publish(PiToPc.RFID, RfidPayload(uid=event.uid))
            return

        # RED long-press is system-reserved to toggle the App Switcher.
        if (
            not self._switcher.is_open
            and isinstance(event, ButtonEvent)
            and event.button == ButtonControl.RED
            and event.gesture == ButtonGesture.LONG
        ):
            self._switcher.open(self._active_app.mode)
            self._dirty = True
            return

        if self._switcher.is_open:
            action = self._switcher.handle_input(event)
            if action == SwitcherAction.SELECT:
                self._switch_to(self._switcher.selected_mode)
            self._dirty = True
            return

        self._active_app.on_input(event, self._ctx)

    def _handle_mqtt(self, topic: str, payload: str) -> None:
        try:
            if not self._mqtt_router.dispatch(topic, payload):
                logger.warning("Unhandled MQTT topic: %s", topic)
        except ValidationError as exc:
            logger.warning("Ignoring malformed MQTT payload on %s: %s", topic, exc)

    def _handle_app_state(self, state: AppStatePayload) -> None:
        self._ctx.app_state = state
        self._ctx.pc_online = True
        self._dirty = True

    def _handle_feedback(self, fb: FeedbackPayload) -> None:
        self._ctx.feedback = fb
        self._ctx.feedback_expires_at = self._current_ts + (fb.duration_ms / 1000.0)
        self._dirty = True

    def _handle_pc_status(self, msg: StatusPayload) -> None:
        self._ctx.pc_online = msg.status == DeviceStatus.ONLINE
        self._dirty = True

    def _switch_to(self, mode: AppMode) -> None:
        if mode == self._active_app.mode:
            return
        self._active_app.on_exit(self._ctx)
        self._active_app = self._registry.get(mode)
        self._active_app.on_enter(self._ctx)
        self._publish_mode(mode)
        self._dirty = True
        logger.info("Switched active app to %s", mode.value)

    def _publish_button(self, payload: ButtonInputPayload) -> None:
        self._publisher.publish(PiToPc.BUTTON, payload)

    def _publish_encoder(self, payload: EncoderInputPayload) -> None:
        self._publisher.publish(PiToPc.ENCODER, payload)

    def _publish_mode(self, mode: AppMode) -> None:
        self._publisher.publish(PiToPc.MODE, ModePayload(mode=mode))
