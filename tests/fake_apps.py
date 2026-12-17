from pi_device.apps import AppRegistry, SpotifyApp, create_registry
from pi_device.spotify.models import SpotifyCommand


class RecordingSpotify:
    """Spotify that only remembers what the app asked for."""

    def __init__(self) -> None:
        self.commands: list[SpotifyCommand] = []
        self.is_active = False

    def execute(self, command: SpotifyCommand) -> None:
        self.commands.append(command)

    def set_active(self, is_active: bool) -> None:
        self.is_active = is_active


def create_test_registry() -> AppRegistry:
    return create_registry(SpotifyApp(RecordingSpotify()))
