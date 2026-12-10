from shared.mqtt_topics import PcToPi, PiToPc
from shared.protocol import (
    AppMode,
    AppStatePayload,
    ControlType,
    DeviceStatus,
    FeedbackPayload,
    GestureType,
    InputPayload,
    ModePayload,
    RfidPayload,
    StatusPayload,
)


def test_rfid_payload_roundtrip() -> None:
    payload = RfidPayload(uid="AA-BB-CC-DD")
    assert PiToPc.RFID.parse(payload.model_dump_json()) == payload


def test_input_payload_roundtrip() -> None:
    payload = InputPayload(control=ControlType.ENCODER, gesture=GestureType.ROTATE, delta=-3)
    assert PiToPc.INPUT.parse(payload.model_dump_json()) == payload


def test_mode_payload_roundtrip() -> None:
    payload = ModePayload(mode=AppMode.POMODORO)
    assert PiToPc.MODE.parse(payload.model_dump_json()) == payload


def test_app_state_payload_roundtrip() -> None:
    payload = AppStatePayload(
        profile="Work",
        app_name="VS Code",
        process_name="code.exe",
        green_hint="Save",
        red_hint="Term",
        encoder_hint="Vol",
    )
    assert PcToPi.APP_STATE.parse(payload.model_dump_json()) == payload


def test_feedback_payload_roundtrip() -> None:
    payload = FeedbackPayload(text="Vol 70%", ok=True, duration_ms=900)
    assert PcToPi.FEEDBACK.parse(payload.model_dump_json()) == payload


def test_status_payload_roundtrip() -> None:
    payload = StatusPayload(status=DeviceStatus.ONLINE)
    assert PcToPi.STATUS.parse(payload.model_dump_json()) == payload
    assert PiToPc.STATUS.parse(payload.model_dump_json()) == payload
