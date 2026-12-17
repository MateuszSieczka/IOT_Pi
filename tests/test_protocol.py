from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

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
    EnvironmentPayload,
    FeedbackPayload,
    ModePayload,
    Mood,
    MoodPayload,
    PressureTrend,
    RfidPayload,
    StatusPayload,
)
from shared.spotify_protocol import (
    SpotifyAccountPayload,
    SpotifyAccountState,
    SpotifyConnectCmd,
    SpotifyDisconnectCmd,
    SpotifyFinishLoginCmd,
    SpotifyRemoveAccountCmd,
    SpotifySetClientIdCmd,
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


def test_environment_and_mood_roundtrips() -> None:
    env = EnvironmentPayload(temperature_c=18.5, pressure_hpa=1002.4, humidity_pct=55.0)
    assert PiTopics.ENVIRONMENT.parse(env.model_dump_json()) == env
    mood = MoodPayload(
        mood=Mood.COZY,
        pressure_trend=PressureTrend.FALLING,
        pressure_delta_hpa=-2.5,
        reason="low pressure",
    )
    assert PiTopics.MOOD.parse(mood.model_dump_json()) == mood


def test_spotify_account_messages_roundtrip() -> None:
    account = SpotifyAccountPayload(
        state=SpotifyAccountState.CONNECTED,
        client_id="app1",
        display_name="Ola",
        login_valid_until=datetime(2027, 6, 1, tzinfo=UTC),
    )
    assert PiTopics.SPOTIFY_ACCOUNT.parse(account.model_dump_json()) == account
    finish = SpotifyFinishLoginCmd(state="s", redirect_uri="http://127.0.0.1:8765", code="secret")
    assert "secret" not in repr(finish)
    for command in (
        SpotifySetClientIdCmd(client_id="app1"),
        SpotifySetClientIdCmd(client_id=None),
        SpotifyConnectCmd(),
        finish,
        SpotifyDisconnectCmd(),
        SpotifyRemoveAccountCmd(),
    ):
        assert PcTopics.SPOTIFY_ACCOUNT_CMD.parse(command.model_dump_json()) == command


def test_environment_payload_requires_all_bme280_fields() -> None:
    for raw in (
        "{}",
        '{"temperature_c": 21.0, "pressure_hpa": 1013.0}',
        '{"temperature_c": 21.0, "pressure_hpa": 1013.0, "humidity_pct": null}',
        '{"temperature_c": 100.0, "pressure_hpa": 1013.0, "humidity_pct": 50.0}',
    ):
        with pytest.raises(ValidationError):
            PiTopics.ENVIRONMENT.parse(raw)


def test_spotify_account_command_rejects_missing_or_extra_fields() -> None:
    for raw in (
        '{"action": "set_client_id"}',
        '{"action": "finish_login", "state": "s"}',
        '{"action": "connect", "client_id": "app1"}',
        '{"action": "unknown"}',
    ):
        with pytest.raises(ValidationError):
            PcTopics.SPOTIFY_ACCOUNT_CMD.parse(raw)
