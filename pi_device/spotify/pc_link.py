from collections.abc import Callable

from shared.mqtt_client import MqttPublisher
from shared.mqtt_topics import PiOwner, PiTopics
from shared.spotify_protocol import (
    SpotifyAccountPayload,
    SpotifyLaunchPayload,
    SpotifyLoginPagePayload,
    SpotifyLoginResultPayload,
)


class SpotifyPcLink:
    """Tells the PC about the account and asks it for what only a computer can do."""

    def __init__(
        self, publisher: MqttPublisher[PiOwner], is_pc_online: Callable[[], bool]
    ) -> None:
        self._publisher = publisher
        self._is_pc_online = is_pc_online

    def announce_account(self, account: SpotifyAccountPayload) -> None:
        self._publisher.publish(PiTopics.SPOTIFY_ACCOUNT, account)

    def open_login_page(self, page: SpotifyLoginPagePayload) -> bool:
        """Return False if there is no PC to open the page."""
        if not self._is_pc_online():
            return False
        self._publisher.publish(PiTopics.SPOTIFY_LOGIN_PAGE, page)
        return True

    def report_login(self, result: SpotifyLoginResultPayload) -> None:
        self._publisher.publish(PiTopics.SPOTIFY_LOGIN_RESULT, result)

    def launch_spotify(self) -> bool:
        """Return False if there is no PC to start Spotify on."""
        if not self._is_pc_online():
            return False
        self._publisher.publish(PiTopics.SPOTIFY_LAUNCH, SpotifyLaunchPayload())
        return True
