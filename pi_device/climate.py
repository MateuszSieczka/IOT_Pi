from collections.abc import Callable
from dataclasses import dataclass

from pi_device.mood import MoodClassifier
from shared.mqtt_client import MqttPublisher
from shared.mqtt_topics import PiOwner, PiTopics
from shared.protocol import EnvironmentPayload, Mood


@dataclass(frozen=True, slots=True)
class Climate:
    """Surroundings of Gizmo: what the sensors measured and the mood it makes."""

    environment: EnvironmentPayload
    mood: Mood


class ClimateMonitor:
    """Turns sensor readings into the climate and tells the PC and the listener about it."""

    def __init__(
        self,
        publisher: MqttPublisher[PiOwner],
        on_change: Callable[[Climate], None],
        classifier: MoodClassifier | None = None,
    ) -> None:
        self._publisher = publisher
        self._on_change = on_change
        self._classifier = classifier or MoodClassifier()
        self._current: Climate | None = None

    def update(self, reading: EnvironmentPayload) -> None:
        assessment = self._classifier.update(reading)
        self._publisher.publish(PiTopics.ENVIRONMENT, reading)
        self._publisher.publish(PiTopics.MOOD, assessment)
        climate = Climate(reading, assessment.mood)
        if climate != self._current:
            self._current = climate
            self._on_change(climate)
