"""Stand-in for the MQTT client."""

from typing import Any, Generic

from shared.mqtt_client import MqttPublisher
from shared.mqtt_topics import OwnerT, PayloadT, TopicSpec


class RecordingPublisher(MqttPublisher[OwnerT], Generic[OwnerT]):
    """Remembers what one device would have sent."""

    def __init__(self) -> None:
        self.messages: list[tuple[TopicSpec[OwnerT, Any], Any]] = []

    def publish(self, topic: TopicSpec[OwnerT, PayloadT], payload: PayloadT) -> None:
        self.messages.append((topic, payload))

    def sent(self, topic: TopicSpec[OwnerT, PayloadT]) -> list[PayloadT]:
        return [payload for sent_topic, payload in self.messages if sent_topic == topic]
