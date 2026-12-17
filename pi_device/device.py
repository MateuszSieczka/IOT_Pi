import logging
import queue
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from typing import Any, Final, TypeAlias

from pi_device.apps import AppContext, AppRegistry, GizmoApp
from pi_device.hardware.base import DisplayBackend, InputBackend
from pi_device.input_events import ButtonEvent, InputEvent, RfidEvent
from pi_device.profiles import ProfileManager
from pi_device.shell import AppSwitcher, OledRenderer
from shared.controls import RESERVED_SYSTEM_SLOTS, MappingSlot
from shared.mqtt_client import MqttPublisher, MqttRoute
from shared.mqtt_topics import PcTopics, PiOwner, PiTopics
from shared.profile_protocol import ProfileCommand
from shared.protocol import (
    AppMode,
    DeviceStatus,
    FeedbackPayload,
    ModePayload,
    StatusPayload,
)
from shared.threads import THREAD_STOP_TIMEOUT_S, run_step

logger = logging.getLogger(__name__)

IDLE_TICK_S: Final[float] = 0.04
MIN_FRAME_INTERVAL_S: Final[float] = 1 / 30


@dataclass(frozen=True, slots=True)
class HardwareInputEvent:
    event: InputEvent


@dataclass(frozen=True, slots=True)
class CallbackEvent:
    action: Callable[[], object]


@dataclass(frozen=True, slots=True)
class MqttLinkEvent:
    connected: bool


@dataclass(frozen=True, slots=True)
class DeviceStopEvent:
    pass


DeviceEvent: TypeAlias = HardwareInputEvent | CallbackEvent | MqttLinkEvent | DeviceStopEvent


class GizmoDevice:
    """Mini-OS runtime orchestrating apps, inputs, MQTT state, and dirty-flag OLED rendering."""

    def __init__(
        self,
        registry: AppRegistry,
        display: DisplayBackend,
        inputs: InputBackend,
        publisher: MqttPublisher[PiOwner],
        profiles: ProfileManager,
        initial_mode: AppMode = AppMode.APP,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._registry = registry
        self._display = display
        self._inputs = inputs
        self._publisher = publisher
        self._profiles = profiles
        self._clock = clock

        self._renderer = OledRenderer()
        self._switcher = AppSwitcher(registry.all())
        self._active_app: GizmoApp = registry.get(initial_mode)
        self._dirty = True
        self._last_render_at = 0.0
        self._redraw_at: float | None = None

        self._queue: queue.Queue[DeviceEvent] = queue.Queue()
        self._thread: threading.Thread | None = None

        self._ctx = AppContext(
            publisher=self._publisher,
            request_redraw=self.mark_dirty,
            open_app_menu=self._open_app_menu,
            get_profile=lambda: self._profiles.active,
        )

    def routes(self) -> tuple[MqttRoute[Any], ...]:
        """Return system and app-owned inbound MQTT routes."""
        system_routes: tuple[MqttRoute[Any], ...] = (
            MqttRoute(PcTopics.FEEDBACK, self.show_feedback),
            MqttRoute(PcTopics.STATUS, self._handle_pc_status),
            MqttRoute(PcTopics.PROFILE_CMD, self._handle_profile_command),
        )
        app_routes = tuple(route for app in self._registry.all() for route in app.routes(self._ctx))
        return (*system_routes, *app_routes)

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
            self._thread.join(timeout=THREAD_STOP_TIMEOUT_S)
        self._inputs.stop()

    def handle_event(self, event: DeviceEvent) -> None:
        match event:
            case HardwareInputEvent(event=inp):
                self._handle_input(inp)
            case MqttLinkEvent(connected=connected):
                self._ctx.mqtt_connected = connected
                if connected:
                    self._publish_mode(self._active_app.mode)
                    self._profiles.announce()
                else:
                    self._ctx.pc_online = False
                self._dirty = True
            case CallbackEvent(action=action):
                action()

    def tick(self) -> None:
        """Expire feedback toasts, advance animations and flush dirty frames within the FPS cap."""
        now = self._clock()
        if self._ctx.feedback is not None and now >= self._ctx.feedback_expires_at:
            self._ctx.feedback = None
            self._dirty = True

        if self._redraw_at is not None and now >= self._redraw_at:
            self._dirty = True

        if self._dirty and now - self._last_render_at >= MIN_FRAME_INTERVAL_S:
            self.render_now()

    def render_now(self) -> None:
        now = self._clock()
        # Set first, so a screen that cannot be drawn is not tried again until something changes.
        self._dirty = False
        self._redraw_at = None
        self._last_render_at = now
        frame = self._renderer.render(
            active_app=self._active_app,
            all_apps=self._registry.all(),
            switcher=self._switcher,
            ctx=self._ctx,
            now=now,
        )
        self._display.show(frame.image)
        self._redraw_at = frame.redraw_at

    def _seconds_to_next_tick(self) -> float:
        """Return how long to wait for events, waking up on time for an animation frame."""
        if self._redraw_at is None:
            return IDLE_TICK_S
        next_frame_at = max(self._redraw_at, self._last_render_at + MIN_FRAME_INTERVAL_S)
        return min(IDLE_TICK_S, max(0.0, next_frame_at - self._clock()))

    def _run(self) -> None:
        while True:
            run_step(self.tick)
            try:
                event = self._queue.get(timeout=self._seconds_to_next_tick())
            except queue.Empty:
                continue
            if isinstance(event, DeviceStopEvent):
                return
            run_step(partial(self.handle_event, event))

    def _handle_input(self, event: InputEvent) -> None:
        if isinstance(event, RfidEvent):
            self._scan_card(event.uid)
            return

        # The reserved gesture always opens the App Switcher and never reaches apps.
        if (
            not self._switcher.is_open
            and isinstance(event, ButtonEvent)
            and MappingSlot.from_button(event.button, event.gesture) in RESERVED_SYSTEM_SLOTS
        ):
            self._open_app_menu()
            return

        if self._switcher.is_open:
            chosen_mode = self._switcher.on_input(event).command
            if chosen_mode is not None:
                self._switch_to(chosen_mode)
            self._dirty = True
            return

        if self._active_app.is_available(self._ctx):
            self._active_app.on_input(event, self._ctx)

    def _scan_card(self, uid: str) -> None:
        profile = self._profiles.scan(uid)
        if profile is None:
            logger.info("Unknown RFID UID: %s", uid)
            self.show_feedback(FeedbackPayload(text="Unknown card", ok=False))
        else:
            self.show_feedback(FeedbackPayload(text=f"Prof: {profile.name}"))

    def show_feedback(self, fb: FeedbackPayload) -> None:
        self._ctx.feedback = fb
        self._ctx.feedback_expires_at = self._clock() + fb.duration_ms / 1000.0
        self._dirty = True

    def _handle_pc_status(self, msg: StatusPayload) -> None:
        self._ctx.pc_online = msg.status == DeviceStatus.ONLINE
        self._dirty = True

    def _handle_profile_command(self, command: ProfileCommand) -> None:
        self._profiles.execute(command)
        self._dirty = True

    def _open_app_menu(self) -> None:
        self._switcher.open(self._active_app.mode)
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

    def _publish_mode(self, mode: AppMode) -> None:
        self._publisher.publish(PiTopics.MODE, ModePayload(mode=mode))
