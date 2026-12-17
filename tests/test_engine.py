import threading

import pytest
from fake_pc import Pc

from pc_daemon.engine import ActiveWindowEvent, CallbackEvent, MqttConnectionEvent, ReloadDbEvent
from pc_daemon.models import AutomationData, ProfileData, TriggerType
from pc_daemon.steps import (
    AudioSetMuteStep,
    KeyboardComboStep,
    KeyboardTapStep,
    ProcessAudioTarget,
    TapParams,
)
from shared.mqtt_topics import PcTopics, PiTopics
from shared.protocol import (
    AppMode,
    ButtonControl,
    ButtonGesture,
    ButtonInputPayload,
    EncoderInputPayload,
    FeedbackPayload,
    ModePayload,
    RfidPayload,
)

GREEN = ButtonInputPayload(button=ButtonControl.GREEN, gesture=ButtonGesture.SHORT)


def test_gizmo_controls_the_app_in_the_foreground(pc: Pc) -> None:
    pc.engine.handle_event(MqttConnectionEvent(connected=True))
    pc.engine.handle_event(ActiveWindowEvent(process_name="Chrome.EXE"))
    state = pc.publisher.sent(PcTopics.APP_STATE)[-1]
    assert (state.app_name, state.green_hint, state.encoder_hint) == ("Chrome", "NewTab", "Tabs")

    pc.receive(PiTopics.APP_BUTTON, GREEN)
    pc.receive(PiTopics.APP_ENCODER, EncoderInputPayload(delta=1))
    pressed = [s.params.keys for s in pc.keyboard.steps if isinstance(s, KeyboardComboStep)]
    assert pressed == [("ctrl", "t"), ("ctrl", "tab")]

    # Another app is open on Gizmo, so its buttons are not for the PC
    pc.receive(PiTopics.MODE, ModePayload(mode=AppMode.POMODORO))
    pc.receive(PiTopics.APP_BUTTON, GREEN)
    assert len(pc.keyboard.steps) == 2


def test_card_switches_the_profile_and_runs_its_automations(pc: Pc) -> None:
    goodbye = KeyboardTapStep(params=TapParams(key="x"))
    left = pc.engine.get_status().active_profile_id
    pc.config.automations.create(
        AutomationData(left, TriggerType.PROFILE_EXIT, enabled=True, steps=(goodbye,))
    )
    pc.engine.handle_event(ReloadDbEvent())
    pc.publisher.messages.clear()

    pc.receive(PiTopics.RFID, RfidPayload(uid="SIM-WORK"))
    assert pc.keyboard.steps == [goodbye]
    assert pc.engine.get_status().active_profile == "Work"
    assert pc.publisher.sent(PcTopics.APP_STATE)[-1].profile == "Work"
    (step,) = pc.audio.steps
    assert isinstance(step, AudioSetMuteStep)
    assert step.params.target == ProcessAudioTarget(process="discord.exe")

    pc.receive(PiTopics.RFID, RfidPayload(uid="UNKNOWN"))
    assert pc.engine.get_status().active_profile == "Work"
    assert [f.ok for f in pc.publisher.sent(PcTopics.FEEDBACK)] == [True, False]


def test_edited_configuration_is_used_at_once(pc: Pc) -> None:
    profile_id = pc.engine.get_status().active_profile_id
    renamed = ProfileData(name="Desk", rfid_uid=None, is_default=True)
    pc.config.profiles.update(profile_id, renamed)
    pc.engine.handle_event(ReloadDbEvent())
    assert pc.engine.get_status().active_profile == "Desk"
    assert pc.publisher.sent(PcTopics.APP_STATE)[-1].profile == "Desk"


def test_failed_reload_keeps_the_previous_configuration(
    pc: Pc, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail() -> None:
        raise RuntimeError("database is locked")

    monkeypatch.setattr(pc.engine, "_reload_snapshot", fail)
    pc.engine.handle_event(ReloadDbEvent())
    assert pc.engine.get_status().active_profile == "Default"
    assert pc.publisher.sent(PcTopics.FEEDBACK) == [FeedbackPayload(text="DB reload err", ok=False)]


def test_error_in_one_event_does_not_stop_the_engine(pc: Pc) -> None:
    def fail() -> None:
        raise ValueError("tooltip too long")

    reached = threading.Event()
    pc.engine.start()
    pc.engine.post(CallbackEvent(fail))
    pc.engine.post(CallbackEvent(reached.set))
    assert reached.wait(timeout=5.0)
    pc.engine.stop()
