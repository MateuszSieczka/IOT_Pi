from datetime import datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from pc_daemon.dispatcher import ActionDispatcher
from pc_daemon.engine import (
    ActiveWindowEvent,
    CallbackEvent,
    DaemonEngine,
    MqttConnectionEvent,
    ReloadDbEvent,
)
from pc_daemon.plugins.base import ActionPlugin, ExecutionContext, PluginRegistry
from pc_daemon.spotify import MoodClassifier, PressureTrend
from pc_daemon.steps import (
    ActionStep,
    AudioSetMuteStep,
    KeyboardComboStep,
    PluginName,
    ProcessAudioTarget,
)
from pc_daemon.storage import Database
from shared.mqtt_client import MqttPublisher, MqttRouter
from shared.mqtt_topics import PayloadT, PcOwner, PcTopics, PiTopics, TopicSpec
from shared.protocol import (
    AppMode,
    AppStatePayload,
    ButtonControl,
    ButtonGesture,
    ButtonInputPayload,
    EncoderInputPayload,
    EnvironmentPayload,
    FeedbackPayload,
    ModePayload,
    RfidPayload,
    SpotifyMood,
)


class FakePublisher(MqttPublisher[PcOwner]):
    def __init__(self) -> None:
        self.messages: list[tuple[TopicSpec[PcOwner, Any], BaseModel]] = []

    def publish(self, topic: TopicSpec[PcOwner, PayloadT], payload: PayloadT) -> None:
        self.messages.append((topic, payload))


class StubPlugin(ActionPlugin[ActionStep]):
    def __init__(self, name: PluginName) -> None:
        self.name = name
        self.calls: list[tuple[ActionStep, ExecutionContext]] = []

    def execute(self, step: ActionStep, ctx: ExecutionContext) -> FeedbackPayload | None:
        self.calls.append((step, ctx))
        return FeedbackPayload(text=f"{self.name.value}:{step.action.value}")


def test_engine_window_rfid_and_input_routing(tmp_path: Path) -> None:
    db = Database(f"sqlite:///{(tmp_path / 'engine.db').as_posix()}")
    snapshot = db.initialize()

    kb = StubPlugin(PluginName.KEYBOARD)
    audio = StubPlugin(PluginName.AUDIO)
    registry = PluginRegistry()
    registry.register(kb)
    registry.register(audio)

    pub = FakePublisher()
    dispatcher = ActionDispatcher(
        registry=registry,
        on_feedback=lambda fb: pub.publish(PcTopics.FEEDBACK, fb),
    )
    engine = DaemonEngine(
        snapshot=snapshot,
        reload_snapshot=db.reload_snapshot,
        dispatcher=dispatcher,
        publisher=pub,
        mood_classifier=MoodClassifier(clock=lambda: datetime(2026, 12, 16, 10, 30)),
    )
    router = MqttRouter(engine.routes())

    def deliver(topic: str, payload: str) -> None:
        engine.handle_event(CallbackEvent(lambda: router.dispatch(topic, payload)))

    try:
        assert set(router.topics) == {
            PiTopics.RFID,
            PiTopics.APP_BUTTON,
            PiTopics.APP_ENCODER,
            PiTopics.ENVIRONMENT,
            PiTopics.MODE,
            PiTopics.STATUS,
        }
        engine.handle_event(MqttConnectionEvent(connected=True))
        engine.handle_event(ActiveWindowEvent(process_name="chrome.exe"))

        # Environment telemetry updates engine state, vibe assessment, and status snapshot
        env = EnvironmentPayload(temperature_c=21.4, pressure_hpa=1012.8, humidity_pct=48.5)
        deliver(PiTopics.ENVIRONMENT.name, env.model_dump_json())
        assert engine.environment == env
        assert engine.get_status().environment == env
        assert engine.vibe is not None
        assert engine.vibe.mood == SpotifyMood.FOCUS
        assert engine.vibe.pressure_trend == PressureTrend.STABLE

        state_msgs = [
            p for t, p in pub.messages if t == PcTopics.APP_STATE and isinstance(p, AppStatePayload)
        ]
        latest_state = state_msgs[-1]
        assert latest_state.app_name == "Chrome"
        assert latest_state.green_hint == "NewTab"
        assert latest_state.encoder_hint == "Tabs"

        # Input in APP mode triggers Chrome mapping
        deliver(
            PiTopics.APP_BUTTON.name,
            ButtonInputPayload(
                button=ButtonControl.GREEN, gesture=ButtonGesture.SHORT
            ).model_dump_json(),
        )
        deliver(
            PiTopics.APP_ENCODER.name,
            EncoderInputPayload(delta=1).model_dump_json(),
        )
        dispatcher.wait_idle()
        assert len(kb.calls) == 2
        assert isinstance(kb.calls[0][0], KeyboardComboStep)
        assert kb.calls[0][0].params.keys == ("ctrl", "t")
        assert isinstance(kb.calls[1][0], KeyboardComboStep)
        assert kb.calls[1][0].params.keys == ("ctrl", "tab")

        # Non-APP mode ignores PC input
        deliver(PiTopics.MODE.name, ModePayload(mode=AppMode.POMODORO).model_dump_json())
        deliver(
            PiTopics.APP_BUTTON.name,
            ButtonInputPayload(
                button=ButtonControl.GREEN, gesture=ButtonGesture.SHORT
            ).model_dump_json(),
        )
        dispatcher.wait_idle()
        assert len(kb.calls) == 2

        # RFID switches to Work profile and runs profile:enter automation
        deliver(PiTopics.RFID.name, RfidPayload(uid="SIM-WORK").model_dump_json())
        dispatcher.wait_idle()
        assert engine.active_profile.name == "Work"
        assert any(
            isinstance(step, AudioSetMuteStep)
            and step.params.target == ProcessAudioTarget(process="discord.exe")
            for step, _ in audio.calls
        )

        # Unknown RFID publishes error feedback
        deliver(PiTopics.RFID.name, RfidPayload(uid="UNKNOWN").model_dump_json())
        fb_msgs = [
            p for t, p in pub.messages if t == PcTopics.FEEDBACK and isinstance(p, FeedbackPayload)
        ]
        assert fb_msgs[-1].ok is False

        # Reload DB succeeds cleanly
        engine.handle_event(ReloadDbEvent())
    finally:
        dispatcher.close()
        db.close()
