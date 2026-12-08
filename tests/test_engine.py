from pathlib import Path
from typing import Any

from pc_daemon.dispatcher import ActionDispatcher
from pc_daemon.engine import (
    ActiveWindowEvent,
    DaemonEngine,
    MqttConnectionEvent,
    MqttMessageEvent,
    ReloadDbEvent,
)
from pc_daemon.plugins.base import ActionPlugin, ExecutionContext, PluginRegistry
from pc_daemon.storage import Database
from shared.mqtt_client import MqttPublisher
from shared.mqtt_topics import Topic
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


class FakePublisher(MqttPublisher):
    def __init__(self) -> None:
        self.messages: list[tuple[str, str, bool]] = []

    def publish(self, topic: Topic | str, payload: str, qos: int = 0, retain: bool = False) -> None:
        key = topic.value if isinstance(topic, Topic) else topic
        self.messages.append((key, payload, retain))


class StubPlugin(ActionPlugin):
    def __init__(self, name: str) -> None:
        self.name = name
        self.calls: list[tuple[str, dict[str, Any], ExecutionContext]] = []

    def execute(self, action: str, params: dict[str, Any], ctx: ExecutionContext) -> str | None:
        self.calls.append((action, params, ctx))
        return f"{self.name}:{action}"

    def close(self) -> None:
        pass


def test_engine_window_rfid_and_input_routing(tmp_path: Path) -> None:
    db = Database(f"sqlite:///{(tmp_path / 'engine.db').as_posix()}")
    snapshot = db.initialize()

    kb = StubPlugin("keyboard")
    audio = StubPlugin("audio")
    registry = PluginRegistry()
    registry.register(kb)
    registry.register(audio)

    pub = FakePublisher()
    dispatcher = ActionDispatcher(
        registry=registry,
        on_feedback=lambda fb: pub.publish(Topic.OUT_FEEDBACK, fb.to_json()),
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

        state_msgs = [p for t, p, r in pub.messages if t == Topic.OUT_APP_STATE and r]
        latest_state = AppStatePayload.from_json(state_msgs[-1])
        assert latest_state.app_name == "Chrome"
        assert latest_state.green_hint == "NewTab"

        # Input in APP mode triggers Chrome mapping
        engine.handle_event(
            MqttMessageEvent(
                Topic.IN_INPUT,
                InputPayload(ControlType.GREEN, GestureType.SHORT).to_json(),
            )
        )
        dispatcher._executor.shutdown(wait=True)
        assert len(kb.calls) == 1
        assert kb.calls[0][1]["keys"] == ["ctrl", "t"]

        # Recreate dispatcher for further assertions
        dispatcher = ActionDispatcher(registry=registry)
        engine._dispatcher = dispatcher

        # Non-APP mode ignores PC input
        engine.handle_event(
            MqttMessageEvent(Topic.IN_MODE, ModePayload(AppMode.POMODORO).to_json())
        )
        engine.handle_event(
            MqttMessageEvent(
                Topic.IN_INPUT,
                InputPayload(ControlType.GREEN, GestureType.SHORT).to_json(),
            )
        )
        dispatcher._executor.shutdown(wait=True)
        assert len(kb.calls) == 1

        # RFID switches to Work profile and runs profile:enter automation
        dispatcher = ActionDispatcher(registry=registry)
        engine._dispatcher = dispatcher
        engine.handle_event(MqttMessageEvent(Topic.IN_RFID, RfidPayload(uid="SIM-WORK").to_json()))
        dispatcher._executor.shutdown(wait=True)
        assert engine.active_profile.name == "Work"
        assert any(
            call[0] == "set_mute" and call[1]["target"] == "discord.exe" for call in audio.calls
        )

        # Unknown RFID publishes error feedback
        engine.handle_event(MqttMessageEvent(Topic.IN_RFID, RfidPayload(uid="UNKNOWN").to_json()))
        fb_msgs = [
            FeedbackPayload.from_json(p) for t, p, _ in pub.messages if t == Topic.OUT_FEEDBACK
        ]
        assert fb_msgs[-1].ok is False

        # Reload DB succeeds cleanly
        engine.handle_event(ReloadDbEvent())
    finally:
        dispatcher.close()
        db.close()
