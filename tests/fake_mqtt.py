"""Stand-ins for the MQTT client."""

from collections.abc import Callable
from typing import Any, Generic

from shared.mqtt_client import MqttPublisher, MqttRoute, MqttRouter
from shared.mqtt_topics import OwnerT, PayloadT, TopicSpec


class RecordingPublisher(MqttPublisher[OwnerT], Generic[OwnerT]):
    """Remembers what one device would have sent."""

    def __init__(self) -> None:
        self.messages: list[tuple[TopicSpec[OwnerT, Any], Any]] = []

    def publish(self, topic: TopicSpec[OwnerT, PayloadT], payload: PayloadT) -> None:
        self.messages.append((topic, payload))

    def sent(self, topic: TopicSpec[OwnerT, PayloadT]) -> list[PayloadT]:
        return [payload for sent_topic, payload in self.messages if sent_topic == topic]


class Wire(RecordingPublisher[OwnerT]):
    """Delivers messages of one device to the routes of the other, before publish() returns."""

    def __init__(self, routes: Callable[[], tuple[MqttRoute[Any], ...]]) -> None:
        super().__init__()
        self._routes = routes

    def publish(self, topic: TopicSpec[OwnerT, PayloadT], payload: PayloadT) -> None:
        super().publish(topic, payload)
        assert MqttRouter(self._routes()).dispatch(topic.name, payload.model_dump_json())
