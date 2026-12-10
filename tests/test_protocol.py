from shared.mqtt_client import MqttRouter
from shared.mqtt_topics import PcToPi, PiToPc, PiToPcDir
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


def test_rfid_payload_roundtrip() -> None:
    payload = RfidPayload(uid="AA-BB-CC-DD")
    assert PiToPc.RFID.parse(payload.model_dump_json()) == payload


def test_button_input_payload_roundtrip() -> None:
    payload = ButtonInputPayload(button=ButtonControl.GREEN, gesture=ButtonGesture.DOUBLE)
    assert PiToPc.APP_BUTTON.parse(payload.model_dump_json()) == payload


def test_encoder_input_payload_roundtrip() -> None:
    payload = EncoderInputPayload(delta=-3)
    assert PiToPc.APP_ENCODER.parse(payload.model_dump_json()) == payload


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


def test_topic_groups_collect_all_specs() -> None:
    assert PiToPc.all() == (
        PiToPc.RFID,
        PiToPc.APP_BUTTON,
        PiToPc.APP_ENCODER,
        PiToPc.MODE,
        PiToPc.STATUS,
    )
    assert PcToPi.all() == (PcToPi.APP_STATE, PcToPi.FEEDBACK, PcToPi.STATUS)


def test_mqtt_router_dispatches_typed_payload() -> None:
    router: MqttRouter[PiToPcDir] = MqttRouter()
    received: list[RfidPayload] = []
    router.register(PiToPc.RFID, received.append)

    assert router.dispatch(PiToPc.RFID.name, RfidPayload(uid="AA-BB").model_dump_json()) is True
    assert received == [RfidPayload(uid="AA-BB")]
    assert router.dispatch("gizmo/unknown", "{}") is False
