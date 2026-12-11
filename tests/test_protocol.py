import pytest

from shared.mqtt_client import MqttRoute, MqttRouter
from shared.mqtt_topics import PcTopics, PiTopics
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
    assert PiTopics.RFID.parse(payload.model_dump_json()) == payload


def test_button_input_payload_roundtrip() -> None:
    payload = ButtonInputPayload(button=ButtonControl.GREEN, gesture=ButtonGesture.DOUBLE)
    assert PiTopics.APP_BUTTON.parse(payload.model_dump_json()) == payload


def test_encoder_input_payload_roundtrip() -> None:
    payload = EncoderInputPayload(delta=-3)
    assert PiTopics.APP_ENCODER.parse(payload.model_dump_json()) == payload


def test_mode_payload_roundtrip() -> None:
    payload = ModePayload(mode=AppMode.POMODORO)
    assert PiTopics.MODE.parse(payload.model_dump_json()) == payload


def test_app_state_payload_roundtrip() -> None:
    payload = AppStatePayload(
        profile="Work",
        app_name="VS Code",
        process_name="code.exe",
        green_hint="Save",
        red_hint="Term",
        encoder_hint="Vol",
    )
    assert PcTopics.APP_STATE.parse(payload.model_dump_json()) == payload


def test_feedback_payload_roundtrip() -> None:
    payload = FeedbackPayload(text="Vol 70%", ok=True, duration_ms=900)
    assert PcTopics.FEEDBACK.parse(payload.model_dump_json()) == payload


def test_status_payload_roundtrip() -> None:
    payload = StatusPayload(status=DeviceStatus.ONLINE)
    assert PcTopics.STATUS.parse(payload.model_dump_json()) == payload
    assert PiTopics.STATUS.parse(payload.model_dump_json()) == payload


def test_mqtt_router_dispatches_topics_from_multiple_producers() -> None:
    rfids: list[RfidPayload] = []
    feedbacks: list[FeedbackPayload] = []
    router = MqttRouter(
        (
            MqttRoute(PiTopics.RFID, rfids.append),
            MqttRoute(PcTopics.FEEDBACK, feedbacks.append),
        )
    )

    assert router.topics == (PiTopics.RFID, PcTopics.FEEDBACK)
    assert router.dispatch(PiTopics.RFID.name, RfidPayload(uid="AA-BB").model_dump_json()) is True
    assert (
        router.dispatch(PcTopics.FEEDBACK.name, FeedbackPayload(text="OK").model_dump_json())
        is True
    )
    assert rfids == [RfidPayload(uid="AA-BB")]
    assert feedbacks == [FeedbackPayload(text="OK")]
    assert router.dispatch("gizmo/unknown", "{}") is False
    assert router.dispatch(PiTopics.RFID.name, "not-json") is False


def test_mqtt_router_rejects_duplicate_topics() -> None:
    with pytest.raises(ValueError, match="Duplicate MQTT route"):
        MqttRouter(
            (
                MqttRoute(PiTopics.RFID, lambda _: None),
                MqttRoute(PiTopics.RFID, lambda _: None),
            )
        )
