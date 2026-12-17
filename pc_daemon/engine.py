import logging
import queue
import threading
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from typing import Any, TypeAlias
from uuid import UUID

from pc_daemon.dispatcher import ActionDispatcher
from pc_daemon.models import (
    GLOBAL_APP_PROCESS,
    AppConfig,
    ConfigSnapshot,
    TriggerType,
)
from pc_daemon.plugins.base import ExecutionContext
from shared.controls import MappingSlot
from shared.mqtt_client import MqttPublisher, MqttRoute
from shared.mqtt_topics import PcOwner, PcTopics, PiTopics
from shared.profile_protocol import Profile, ProfilesPayload
from shared.protocol import (
    AppMode,
    AppStatePayload,
    ButtonInputPayload,
    DeviceStatus,
    EncoderInputPayload,
    EnvironmentPayload,
    FeedbackPayload,
    ModePayload,
    MoodPayload,
    RfidPayload,
    StatusPayload,
)
from shared.threads import THREAD_STOP_TIMEOUT_S, run_step

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class RuntimeStatus:
    mqtt_connected: bool
    pi_online: bool
    pi_mode: AppMode
    active_profile: str | None
    active_app: str
    active_process: str
    last_rfid_uid: str | None
    environment: EnvironmentPayload | None = None
    vibe: MoodPayload | None = None


@dataclass(frozen=True, slots=True)
class CallbackEvent:
    action: Callable[[], object]


@dataclass(frozen=True, slots=True)
class MqttConnectionEvent:
    connected: bool


@dataclass(frozen=True, slots=True)
class ActiveWindowEvent:
    process_name: str


@dataclass(frozen=True, slots=True)
class ReloadDbEvent:
    pass


@dataclass(frozen=True, slots=True)
class StopEvent:
    pass


EngineEvent: TypeAlias = (
    CallbackEvent | MqttConnectionEvent | ActiveWindowEvent | ReloadDbEvent | StopEvent
)

StatusListener: TypeAlias = Callable[[RuntimeStatus], None]
RfidListener: TypeAlias = Callable[[str], None]


class DaemonEngine:
    """Single-consumer state owner for the PC daemon."""

    def __init__(
        self,
        snapshot: ConfigSnapshot,
        reload_snapshot: Callable[[], ConfigSnapshot],
        dispatcher: ActionDispatcher,
        publisher: MqttPublisher[PcOwner],
        on_status_change: StatusListener | None = None,
        on_rfid_scan: RfidListener | None = None,
    ) -> None:
        self._snapshot = snapshot
        self._reload_snapshot = reload_snapshot
        self._dispatcher = dispatcher
        self._publisher = publisher
        self._on_status_change = on_status_change
        self._on_rfid_scan = on_rfid_scan

        self._active_profile: Profile | None = None
        self._active_process: str = GLOBAL_APP_PROCESS
        self._active_app: AppConfig = snapshot.global_app
        self._pi_mode: AppMode = AppMode.APP
        self._mqtt_connected: bool = False
        self._pi_online: bool = False
        self._last_rfid_uid: str | None = None
        self._environment: EnvironmentPayload | None = None
        self._vibe: MoodPayload | None = None

        self._status_lock = threading.Lock()
        self._status_snapshot: RuntimeStatus = self._build_status()

        self._queue: queue.Queue[EngineEvent] = queue.Queue()
        self._thread: threading.Thread | None = None

    def routes(self) -> tuple[MqttRoute[Any], ...]:
        """Return inbound MQTT routes handled by this engine."""
        return (
            MqttRoute(PiTopics.RFID, self._handle_rfid),
            MqttRoute(PiTopics.APP_BUTTON, self._handle_button),
            MqttRoute(PiTopics.APP_ENCODER, self._handle_encoder),
            MqttRoute(PiTopics.ENVIRONMENT, self._handle_environment),
            MqttRoute(PiTopics.MOOD, self._handle_mood),
            MqttRoute(PiTopics.MODE, self._handle_mode),
            MqttRoute(PiTopics.STATUS, self._handle_pi_status),
        )

    def get_status(self) -> RuntimeStatus:
        """Thread-safe snapshot of current runtime state for API and tray."""
        with self._status_lock:
            return self._status_snapshot

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="gizmo-engine", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self.post(StopEvent())
        if self._thread is not None:
            self._thread.join(timeout=THREAD_STOP_TIMEOUT_S)

    def post(self, event: EngineEvent) -> None:
        self._queue.put(event)

    def _run(self) -> None:
        while True:
            event = self._queue.get()
            if isinstance(event, StopEvent):
                return
            run_step(partial(self.handle_event, event))

    def handle_event(self, event: EngineEvent) -> None:
        """Process one engine event synchronously on the single consumer thread."""
        match event:
            case MqttConnectionEvent(connected=connected):
                self._mqtt_connected = connected
                if connected:
                    self._publish_app_state()
                else:
                    self._pi_online = False
                self._notify_status()

            case ActiveWindowEvent(process_name=process_name):
                normalized = process_name.lower()
                if normalized == self._active_process:
                    return
                self._active_process = normalized
                self._active_app = self._snapshot.resolve_app(normalized)
                self._publish_app_state()
                self._notify_status()

            case ReloadDbEvent():
                self._reload_config()

            case CallbackEvent(action=action):
                action()

    def _handle_mode(self, msg: ModePayload) -> None:
        self._pi_mode = msg.mode
        logger.info("Pi mode changed to %s", self._pi_mode.value)
        self._notify_status()

    def _handle_environment(self, msg: EnvironmentPayload) -> None:
        if msg != self._environment:
            self._environment = msg
            self._notify_status()

    def _handle_mood(self, msg: MoodPayload) -> None:
        if msg != self._vibe:
            self._vibe = msg
            self._notify_status()

    def _handle_pi_status(self, msg: StatusPayload) -> None:
        self._pi_online = msg.status == DeviceStatus.ONLINE
        if self._pi_online:
            self._publish_app_state()
        self._notify_status()

    def _handle_rfid(self, msg: RfidPayload) -> None:
        self._last_rfid_uid = msg.uid
        if self._on_rfid_scan is not None:
            self._on_rfid_scan(msg.uid)
        self._notify_status()
        if msg.is_rescan and self._active_profile is not None:
            self._run_automations(TriggerType.PROFILE_RESCAN, self._active_profile.id)

    def follow_profiles(self, profiles: ProfilesPayload) -> None:
        """Take over the active profile from Gizmo; must be called on the engine thread."""
        previous, current = self._active_profile, profiles.active
        self._active_profile = current
        self._notify_status()
        if previous is not None and previous.id == current.id:
            return

        logger.info("Active profile: %s", current.name)
        self._publish_app_state()
        # The first one was active before this program started, so nothing has been entered.
        if previous is not None:
            self._run_automations(TriggerType.PROFILE_EXIT, previous.id)
            self._run_automations(TriggerType.PROFILE_ENTER, current.id)

    def _handle_button(self, inp: ButtonInputPayload) -> None:
        if self._pi_mode != AppMode.APP or self._active_profile is None:
            return
        slot = MappingSlot.from_button(inp.button, inp.gesture)
        mapping = self._snapshot.resolve_mapping(
            self._active_profile.id,
            self._active_app.id,
            slot,
        )
        if mapping is None:
            return
        ctx = ExecutionContext(active_process=self._active_process)
        self._dispatcher.dispatch(mapping.steps, ctx, default_label=mapping.label)

    def _handle_encoder(self, inp: EncoderInputPayload) -> None:
        if self._pi_mode != AppMode.APP or self._active_profile is None or inp.delta == 0:
            return
        mapping = self._snapshot.resolve_encoder_mapping(
            self._active_profile.id,
            self._active_app.id,
            inp.delta,
        )
        if mapping is None:
            return
        ctx = ExecutionContext(active_process=self._active_process, delta=inp.delta)
        self._dispatcher.dispatch(mapping.steps, ctx, default_label=mapping.label)

    def _reload_config(self) -> None:
        try:
            self._snapshot = self._reload_snapshot()
        except Exception:
            logger.exception("Database reload failed")
            self._publish_feedback(FeedbackPayload(text="DB reload err", ok=False))
            return

        self._active_app = self._snapshot.resolve_app(self._active_process)
        self._publish_app_state()
        self._publish_feedback(FeedbackPayload(text="DB reloaded", ok=True))
        self._notify_status()
        logger.info("Reloaded database snapshot")

    def _run_automations(self, trigger: TriggerType, profile_id: UUID) -> None:
        automations = self._snapshot.resolve_automations(profile_id, trigger)
        ctx = ExecutionContext(active_process=self._active_process)
        for auto in automations:
            self._dispatcher.dispatch(auto.steps, ctx)

    def _publish_app_state(self) -> None:
        """Tell Gizmo what its inputs do now, as soon as it is known for which profile."""
        if self._active_profile is None:
            return
        green, red, encoder = self._snapshot.resolve_hints(
            self._active_profile.id,
            self._active_app.id,
        )
        state = AppStatePayload(
            app_name=self._active_app.display_name,
            process_name=self._active_process,
            green_hint=green,
            red_hint=red,
            encoder_hint=encoder,
        )
        self._publisher.publish(PcTopics.APP_STATE, state)

    def _publish_feedback(self, feedback: FeedbackPayload) -> None:
        self._publisher.publish(PcTopics.FEEDBACK, feedback)

    def _build_status(self) -> RuntimeStatus:
        return RuntimeStatus(
            mqtt_connected=self._mqtt_connected,
            pi_online=self._pi_online,
            pi_mode=self._pi_mode,
            active_profile=self._active_profile.name if self._active_profile else None,
            active_app=self._active_app.display_name,
            active_process=self._active_process,
            last_rfid_uid=self._last_rfid_uid,
            environment=self._environment,
            vibe=self._vibe,
        )

    def _notify_status(self) -> None:
        status = self._build_status()
        with self._status_lock:
            self._status_snapshot = status
        if self._on_status_change is not None:
            self._on_status_change(status)
