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
    RfidPayload,
    SpotifyCancelPendingCmd,
    SpotifyDeviceItem,
    SpotifyDevicesPayload,
    SpotifyMood,
    SpotifyPlaylistItem,
    SpotifyPlaylistSource,
    SpotifyPlaylistsPayload,
    SpotifyPlayPauseCmd,
    SpotifyPlayPlaylistCmd,
    SpotifySelectDeviceCmd,
    SpotifyStatePayload,
    SpotifyStatus,
    SpotifyVolumeDeltaCmd,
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


def test_environment_and_spotify_payload_roundtrips() -> None:
    env = EnvironmentPayload(temperature_c=18.5, pressure_hpa=1002.4, humidity_pct=55.0)
    assert PiTopics.ENVIRONMENT.parse(env.model_dump_json()) == env

    for cmd in (
        SpotifyPlayPauseCmd(),
        SpotifyVolumeDeltaCmd(delta=-2),
        SpotifyPlayPlaylistCmd(playlist_uri="spotify:playlist:abc123"),
        SpotifySelectDeviceCmd(device_id="dev-1"),
        SpotifyCancelPendingCmd(),
    ):
        assert PiTopics.SPOTIFY_CMD.parse(cmd.model_dump_json()) == cmd

    state = SpotifyStatePayload(
        status=SpotifyStatus.PLAYING,
        track_name="Nuvole Bianche",
        artist_name="Ludovico Einaudi",
        volume_percent=65,
        device_name="DESKTOP-PC",
        mood=SpotifyMood.COZY,
        temperature_c=18.5,
    )
    assert PcTopics.SPOTIFY_STATE.parse(state.model_dump_json()) == state

    playlists = SpotifyPlaylistsPayload(
        mood=SpotifyMood.COZY,
        items=(
            SpotifyPlaylistItem(
                uri="spotify:playlist:abc123",
                name="Cozy Rain",
                source=SpotifyPlaylistSource.DISCOVERED,
            ),
        ),
    )
    assert PcTopics.SPOTIFY_PLAYLISTS.parse(playlists.model_dump_json()) == playlists

    devices = SpotifyDevicesPayload(
        items=(SpotifyDeviceItem(id="dev-1", name="DESKTOP-PC", is_active=True),)
    )
    assert PcTopics.SPOTIFY_DEVICES.parse(devices.model_dump_json()) == devices


def test_environment_payload_requires_all_bme280_fields() -> None:
    for raw in (
        "{}",
        '{"temperature_c": 21.0, "pressure_hpa": 1013.0}',
        '{"temperature_c": 21.0, "pressure_hpa": 1013.0, "humidity_pct": null}',
        '{"temperature_c": 100.0, "pressure_hpa": 1013.0, "humidity_pct": 50.0}',
    ):
        with pytest.raises(ValidationError):
            PiTopics.ENVIRONMENT.parse(raw)


def test_spotify_command_rejects_missing_or_extra_fields() -> None:
    for raw in (
        '{"action": "play_playlist"}',
        '{"action": "select_device"}',
        '{"action": "volume_delta"}',
        '{"action": "play_pause", "delta": 5}',
        '{"action": "unknown"}',
    ):
        with pytest.raises(ValidationError):
            PiTopics.SPOTIFY_CMD.parse(raw)
