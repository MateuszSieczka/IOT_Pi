import pytest
from pydantic import ValidationError

from shared.mqtt_client import MqttRoute, MqttRouter
from shared.mqtt_topics import PcTopics, PiTopics
from shared.protocol import FeedbackPayload, RfidPayload
from shared.spotify_protocol import SpotifyFinishLoginCmd


def test_router_delivers_known_messages_and_ignores_the_rest() -> None:
    cards: list[RfidPayload] = []
    feedback: list[FeedbackPayload] = []
    router = MqttRouter(
        (MqttRoute(PiTopics.RFID, cards.append), MqttRoute(PcTopics.FEEDBACK, feedback.append))
    )
    assert router.topics == (PiTopics.RFID, PcTopics.FEEDBACK)
    assert router.dispatch(PiTopics.RFID.name, '{"uid": "AA-BB"}')
    assert router.dispatch(PcTopics.FEEDBACK.name, '{"text": "OK"}')
    assert not router.dispatch("gizmo/unknown", "{}")
    assert not router.dispatch(PiTopics.RFID.name, "not-json")
    assert (cards, feedback) == ([RfidPayload(uid="AA-BB")], [FeedbackPayload(text="OK")])


def test_topic_has_only_one_handler() -> None:
    route = MqttRoute(PiTopics.RFID, lambda _card: None)
    with pytest.raises(ValueError, match="Duplicate MQTT route"):
        MqttRouter((route, route))


@pytest.mark.parametrize(
    "raw",
    [
        '{"temperature_c": 21.0, "pressure_hpa": 1013.0}',
        '{"temperature_c": 100.0, "pressure_hpa": 1013.0, "humidity_pct": 50.0}',
    ],
)
def test_impossible_sensor_reading_is_rejected(raw: str) -> None:
    with pytest.raises(ValidationError):
        PiTopics.ENVIRONMENT.parse(raw)


def test_account_command_has_exactly_the_fields_of_its_action() -> None:
    for raw in ('{"action": "finish_login", "state": "s"}', '{"action": "connect", "state": "s"}'):
        with pytest.raises(ValidationError):
            PcTopics.SPOTIFY_ACCOUNT_CMD.parse(raw)


def test_login_code_does_not_reach_logs() -> None:
    assert "secret" not in repr(SpotifyFinishLoginCmd(state="s", redirect_uri="u", code="secret"))
