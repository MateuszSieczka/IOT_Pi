from pathlib import Path

from pc_daemon.dispatcher import ActionDispatcher
from pc_daemon.engine import (
    ActiveWindowEvent,
    DaemonEngine,
    MqttConnectionEvent,
    MqttMessageEvent,
    ReloadDbEvent,
)
from pc_daemon.plugins.base import ActionPlugin, ExecutionContext, PluginRegistry
from pc_daemon.steps import (
    ActionStep,
    AudioSetMuteStep,
    KeyboardComboStep,
    PluginName,
)
from pc_daemon.storage import Database
from shared.mqtt_client import MqttPublisher
from shared.mqtt_topics import PcToPiTopic, PiToPcTopic
from shared.protocol import (
    AppMode,
    AppStatePayload,
    ControlType,
    FeedbackPayload,
    GestureType,
    InputPayload,
    ModePayload,
    RfidPayload,
)


class FakePublisher(MqttPublisher[PcToPiTopic]):
    def __init__(self) -> None:
        self.messages: list[tuple[PcToPiTopic, str, bool]] = []

    def publish(self, topic: PcToPiTopic, payload: str, qos: int = 0, retain: bool = False) -> None:
        self.messages.append((topic, payload, retain))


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
        on_feedback=lambda fb: pub.publish(PcToPiTopic.FEEDBACK, fb.model_dump_json()),
    )
    engine = DaemonEngine(
        snapshot=snapshot,
        reload_snapshot=db.reload_snapshot,
        dispatcher=dispatcher,
        publisher=pub,
    )

    try:
        engine.handle_event(MqttConnectionEvent(connected=True))
        engine.handle_event(ActiveWindowEvent(process_name="chrome.exe"))

        state_msgs = [p for t, p, r in pub.messages if t == PcToPiTopic.APP_STATE and r]
        latest_state = AppStatePayload.model_validate_json(state_msgs[-1])
        assert latest_state.app_name == "Chrome"
        assert latest_state.green_hint == "NewTab"

        # Input in APP mode triggers Chrome mapping
        engine.handle_event(
            MqttMessageEvent(
                PiToPcTopic.INPUT,
                InputPayload(
                    control=ControlType.GREEN, gesture=GestureType.SHORT
                ).model_dump_json(),
            )
        )
        dispatcher.close(wait=True)
        assert len(kb.calls) == 1
        assert isinstance(kb.calls[0][0], KeyboardComboStep)
        assert kb.calls[0][0].params.keys == ("ctrl", "t")

        # Recreate dispatcher for further assertions
        dispatcher = ActionDispatcher(registry=registry)
        engine._dispatcher = dispatcher

        # Non-APP mode ignores PC input
        engine.handle_event(
            MqttMessageEvent(PiToPcTopic.MODE, ModePayload(mode=AppMode.POMODORO).model_dump_json())
        )
        engine.handle_event(
            MqttMessageEvent(
                PiToPcTopic.INPUT,
                InputPayload(
                    control=ControlType.GREEN, gesture=GestureType.SHORT
                ).model_dump_json(),
            )
        )
        dispatcher.close(wait=True)
        assert len(kb.calls) == 1

        # RFID switches to Work profile and runs profile:enter automation
        dispatcher = ActionDispatcher(registry=registry)
        engine._dispatcher = dispatcher
        engine.handle_event(
            MqttMessageEvent(PiToPcTopic.RFID, RfidPayload(uid="SIM-WORK").model_dump_json())
        )
        dispatcher.close(wait=True)
        assert engine.active_profile.name == "Work"
        assert any(
            isinstance(step, AudioSetMuteStep) and step.params.target == "discord.exe"
            for step, _ in audio.calls
        )

        # Unknown RFID publishes error feedback
        engine.handle_event(
            MqttMessageEvent(PiToPcTopic.RFID, RfidPayload(uid="UNKNOWN").model_dump_json())
        )
        fb_msgs = [
            FeedbackPayload.model_validate_json(p)
            for t, p, _ in pub.messages
            if t == PcToPiTopic.FEEDBACK
        ]
        assert fb_msgs[-1].ok is False

        # Reload DB succeeds cleanly
        engine.handle_event(ReloadDbEvent())
    finally:
        dispatcher.close()
        db.close()
