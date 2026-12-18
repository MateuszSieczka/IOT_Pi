import threading

import pytest
from fake_pc import Pc

from pc_daemon.engine import (
    ActiveWindowEvent,
    BrokerChangedEvent,
    CallbackEvent,
    DaemonEngine,
    MqttConnectionEvent,
    ReloadDbEvent,
    RuntimeStatus,
)
from pc_daemon.models import AppData, AutomationData, ConnectionState, TriggerType
from pc_daemon.steps import (
    AudioSetMuteStep,
    KeyboardComboStep,
    KeyboardTapStep,
    ProcessAudioTarget,
    TapParams,
)
from shared.mqtt_topics import PcTopics, PiTopics
from shared.profile_protocol import Profile, ProfilesPayload
from shared.profile_seed import DEFAULT_SEED_PROFILE_ID, WORK_SEED_PROFILE_ID
from shared.protocol import (
    AppMode,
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

GREEN = ButtonInputPayload(button=ButtonControl.GREEN, gesture=ButtonGesture.SHORT)
DEFAULT = Profile(id=DEFAULT_SEED_PROFILE_ID, name="Default")
WORK = Profile(id=WORK_SEED_PROFILE_ID, name="Work")


def _with_active(profile: Profile) -> ProfilesPayload:
    return ProfilesPayload(profiles=(DEFAULT, WORK), active_id=profile.id, default_id=DEFAULT.id)


def test_gizmo_controls_the_app_in_the_foreground(pc: Pc) -> None:
    pc.engine.handle_event(MqttConnectionEvent(connected=True))
    pc.engine.handle_event(ActiveWindowEvent(process_name="Chrome.EXE"))
    # What the buttons do depends on the profile
    pc.receive(PiTopics.APP_BUTTON, GREEN)
    assert (pc.publisher.messages, pc.keyboard.steps) == ([], [])
    pc.receive(PiTopics.PROFILES, _with_active(DEFAULT))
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


def test_automations_run_when_the_profile_changes(pc: Pc) -> None:
    def press(key: str) -> KeyboardTapStep:
        return KeyboardTapStep(params=TapParams(key=key))

    for profile, trigger, key in (
        (DEFAULT, TriggerType.PROFILE_ENTER, "a"),
        (DEFAULT, TriggerType.PROFILE_EXIT, "b"),
        (WORK, TriggerType.PROFILE_RESCAN, "c"),
    ):
        pc.config.automations.create(
            AutomationData(profile.id, trigger, enabled=True, steps=(press(key),))
        )
    pc.reload()

    # Gizmo was using this profile before the program started
    pc.receive(PiTopics.PROFILES, _with_active(DEFAULT))
    assert pc.keyboard.steps == []

    pc.receive(PiTopics.PROFILES, _with_active(WORK))
    assert pc.keyboard.steps == [press("b")]
    (step,) = pc.audio.steps
    assert isinstance(step, AudioSetMuteStep)
    assert step.params.target == ProcessAudioTarget(process="discord.exe")
    assert pc.publisher.sent(PcTopics.APP_STATE)[-1].green_hint == "MuteMic"

    # The same profile again is no change, unlike its card
    pc.receive(PiTopics.PROFILES, _with_active(WORK))
    pc.receive(PiTopics.RFID, RfidPayload(uid="AA-BB"))
    assert len(pc.keyboard.steps + pc.audio.steps) == 2
    pc.receive(PiTopics.RFID, RfidPayload(uid="SIM-WORK", is_rescan=True))
    assert pc.keyboard.steps == [press("b"), press("c")]


def test_edited_configuration_is_used_at_once(pc: Pc) -> None:
    pc.receive(PiTopics.PROFILES, _with_active(DEFAULT))
    pc.engine.handle_event(ActiveWindowEvent(process_name="notepad.exe"))
    pc.config.apps.create(AppData(process_name="notepad.exe", display_name="Notepad"))
    pc.reload()
    assert pc.engine.get_status().active_app == "Notepad"
    assert pc.publisher.sent(PcTopics.APP_STATE)[-1].app_name == "Notepad"


def test_failed_reload_keeps_the_previous_configuration(
    pc: Pc, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail() -> None:
        raise RuntimeError("database is locked")

    monkeypatch.setattr(pc.engine, "_reload_snapshot", fail)
    pc.engine.handle_event(ReloadDbEvent())
    assert pc.engine.get_status().active_app == "Desktop"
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


def test_connection_state_absorbs_transient_drops_and_retained_bursts(pc: Pc) -> None:
    now = [0.0]
    reported: list[RuntimeStatus] = []
    engine = DaemonEngine(
        snapshot=pc.database.reload_snapshot(),
        reload_snapshot=pc.database.reload_snapshot,
        dispatcher=pc.dispatcher,
        publisher=pc.publisher,
        on_status_change=reported.append,
        clock=lambda: now[0],
        initial_connect_timeout_s=3.0,
        retained_settle_s=0.25,
        disconnect_grace_s=1.5,
    )
    pi_status_route = next(r for r in engine.routes() if r.topic == PiTopics.STATUS)
    mode_route = next(r for r in engine.routes() if r.topic == PiTopics.MODE)

    # Initial connect waits briefly for retained Pi status instead of flashing Gizmo offline.
    assert engine.get_status().connection_state == ConnectionState.CONNECTING
    engine.handle_event(MqttConnectionEvent(connected=True))
    assert engine.get_status().connection_state == ConnectionState.CONNECTING
    assert reported == []

    pi_status_route.dispatch(StatusPayload(status=DeviceStatus.ONLINE).model_dump_json())
    assert engine.get_status().connection_state == ConnectionState.ONLINE
    assert len(reported) == 1

    # Duplicate mode or status payloads produce no redundant broadcasts.
    mode_route.dispatch(ModePayload(mode=AppMode.APP).model_dump_json())
    pi_status_route.dispatch(StatusPayload(status=DeviceStatus.ONLINE).model_dump_json())
    assert len(reported) == 1

    # Brief MQTT drop within grace period does not flicker offline.
    now[0] = 10.0
    engine.handle_event(MqttConnectionEvent(connected=False))
    now[0] = 10.8
    engine.tick()
    assert engine.get_status().connection_state == ConnectionState.ONLINE
    assert engine.get_status().pi_online is True
    assert len(reported) == 1

    # Reconnect and retained online within settle window keeps state steady.
    engine.handle_event(MqttConnectionEvent(connected=True))
    now[0] = 10.85
    pi_status_route.dispatch(StatusPayload(status=DeviceStatus.ONLINE).model_dump_json())
    assert len(reported) == 1

    # Sustained MQTT drop past grace period transitions cleanly to broker_offline.
    now[0] = 20.0
    engine.handle_event(MqttConnectionEvent(connected=False))
    now[0] = 21.5
    engine.tick()
    assert engine.get_status().connection_state == ConnectionState.BROKER_OFFLINE
    assert engine.get_status().pi_online is False
    assert len(reported) == 2

    # Explicit broker switch enters connecting and settles to gizmo_offline if Pi stays absent.
    now[0] = 30.0
    engine.handle_event(BrokerChangedEvent())
    assert engine.get_status().connection_state == ConnectionState.CONNECTING
    engine.handle_event(MqttConnectionEvent(connected=True))
    now[0] = 30.3
    engine.tick()
    assert engine.get_status().connection_state == ConnectionState.GIZMO_OFFLINE
    assert engine.get_status().mqtt_connected is True
    assert engine.get_status().pi_online is False

    # Clean Pi offline signal after online transitions immediately without grace delay.
    pi_status_route.dispatch(StatusPayload(status=DeviceStatus.ONLINE).model_dump_json())
    assert engine.get_status().connection_state == ConnectionState.ONLINE
    pi_status_route.dispatch(StatusPayload(status=DeviceStatus.OFFLINE).model_dump_json())
    assert engine.get_status().connection_state == ConnectionState.GIZMO_OFFLINE
