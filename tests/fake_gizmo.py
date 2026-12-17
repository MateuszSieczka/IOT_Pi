"""Stand-in for the other side of MQTT, for tests of the PC."""

from typing import Any

from pydantic import BaseModel

from pc_daemon.spotify.account import RemoteSpotifyAccount
from shared.mqtt_client import MqttPublisher
from shared.mqtt_topics import PayloadT, PcOwner, TopicSpec


class RecordingPublisher(MqttPublisher[PcOwner]):
    def __init__(self) -> None:
        self.messages: list[tuple[TopicSpec[PcOwner, Any], BaseModel]] = []

    def publish(self, topic: TopicSpec[PcOwner, PayloadT], payload: PayloadT) -> None:
        self.messages.append((topic, payload))


def offline_spotify_account() -> RemoteSpotifyAccount:
    """Return the account of a Gizmo that is turned off."""
    return RemoteSpotifyAccount(
        publisher=RecordingPublisher(),
        is_gizmo_online=lambda: False,
        redirect_uri="",
        open_browser=lambda _url: None,
        launch_spotify=lambda: None,
        on_change=lambda _account: None,
    )
