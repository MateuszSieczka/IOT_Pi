"""SpotifyApp on the screen driving SpotifyPlayer with a simulated Spotify."""

import pytest
from fake_apps import GREEN, RED, create_context

from pi_device.apps.spotify import SpotifyApp
from pi_device.apps.spotify.view import ViewId
from pi_device.climate import Climate
from pi_device.input_events import EncoderEvent, InputEvent
from pi_device.services import SpotifyPlayService
from pi_device.spotify.mock_client import MockSpotifyClient, SpotifyMockScenario
from pi_device.spotify.models import SpotifyCommand, SpotifyUpdate
from pi_device.spotify.player import SpotifyPlayer
from pi_device.storage import PiDatabase
from shared.protocol import EnvironmentPayload, Mood


class SpotifyOnGizmo:
    """Connects the app and the player directly, without the worker thread between them."""

    def __init__(self, database: PiDatabase, scenario: SpotifyMockScenario) -> None:
        self._now = 0.0
        self._ctx = create_context()
        self.client = MockSpotifyClient.for_scenario(scenario)
        self.app = SpotifyApp(self)
        self._player = SpotifyPlayer(
            plays=SpotifyPlayService(database),
            on_update=self._show,
            on_feedback=lambda _feedback: None,
            request_login=lambda: None,
            launch_on_pc=self.client.launch_on_pc,
            clock=lambda: self._now,
        )
        reading = EnvironmentPayload(temperature_c=21.0, pressure_hpa=1013.0, humidity_pct=50.0)
        self._player.set_climate(Climate(reading, Mood.CHILL))
        self._player.set_client(self.client)
        self.wait()

    def _show(self, update: SpotifyUpdate) -> None:
        self.app.show(update, self._ctx)

    def execute(self, command: SpotifyCommand) -> None:
        self._player.execute(command)

    def set_active(self, is_active: bool) -> None:
        self._player.set_active(is_active)

    def wait(self) -> None:
        """Let the player ask Spotify for news."""
        self._now += 20.0
        self._player.tick()

    def use(self, *events: InputEvent) -> ViewId:
        """Deliver input events and return the view they led to."""
        for event in events:
            self.app.on_input(event, self._ctx)
        return self.view()

    def view(self) -> ViewId:
        return self.app.current_view

    def playing_on(self) -> str | None:
        playback = self.client.get_playback()
        return playback.device_name if playback is not None and playback.is_playing else None


@pytest.mark.parametrize(
    ("scenario", "waiting_view", "device"),
    [
        (SpotifyMockScenario.IDLE_DEVICES, ViewId.DEVICES, "Phone"),
        (SpotifyMockScenario.NO_DEVICES, ViewId.NO_DEVICE, "Desktop PC"),
    ],
)
def test_chosen_playlist_waits_for_a_device(
    pi_database: PiDatabase, scenario: SpotifyMockScenario, waiting_view: ViewId, device: str
) -> None:
    gizmo = SpotifyOnGizmo(pi_database, scenario)
    assert gizmo.use(RED, GREEN) == waiting_view
    assert gizmo.playing_on() is None
    # Either the second device is chosen, or Spotify is started on the PC
    assert gizmo.use(EncoderEvent(delta=1), GREEN) == ViewId.NOW_PLAYING
    assert gizmo.playing_on() == device


def test_losing_internet_closes_lists_and_shows_why(pi_database: PiDatabase) -> None:
    gizmo = SpotifyOnGizmo(pi_database, SpotifyMockScenario.READY)
    assert gizmo.use(RED) == ViewId.PLAYLISTS
    gizmo.client.is_reachable = False
    gizmo.wait()
    assert gizmo.view() == ViewId.PLAYLISTS
    gizmo.wait()
    assert gizmo.view() == ViewId.OFFLINE

    gizmo.client.is_reachable = True
    gizmo.wait()
    assert gizmo.view() == ViewId.NOW_PLAYING
