"""SpotifyApp on the screen driving SpotifyPlayer with a simulated Spotify."""

from collections.abc import Iterator
from pathlib import Path

import pytest

from pi_device.apps.base import AppContext
from pi_device.apps.spotify import SpotifyApp
from pi_device.apps.spotify.view import ViewId
from pi_device.climate import Climate
from pi_device.input_events import ButtonEvent, EncoderEvent, InputEvent
from pi_device.spotify.mock_client import MockSpotifyClient, SpotifyMockScenario
from pi_device.spotify.models import SpotifyCommand, SpotifyStatus, SpotifyUpdate
from pi_device.spotify.player import SpotifyPlayer
from pi_device.storage import PiDatabase
from shared.mqtt_client import MqttPublisher
from shared.mqtt_topics import PayloadT, PiOwner, TopicSpec
from shared.protocol import ButtonControl, ButtonGesture, EnvironmentPayload, Mood


class NullPublisher(MqttPublisher[PiOwner]):
    def publish(self, topic: TopicSpec[PiOwner, PayloadT], payload: PayloadT) -> None:
        raise AssertionError("Music does not need MQTT")


class SpotifyOnGizmo:
    """Connects the app and the player directly, without the worker thread between them."""

    def __init__(self, database: PiDatabase, scenario: SpotifyMockScenario) -> None:
        self._now = 0.0
        self.client = MockSpotifyClient.for_scenario(scenario)
        self.app = SpotifyApp(self)
        self._ctx = AppContext(
            publisher=NullPublisher(), request_redraw=lambda: None, open_app_menu=lambda: None
        )
        self._player = SpotifyPlayer(
            database=database,
            on_update=self._show,
            on_feedback=lambda _feedback: None,
            request_login=lambda: self._player.set_client(self.client),
            launch_on_pc=self.client.launch_on_pc,
            clock=lambda: self._now,
        )
        reading = EnvironmentPayload(temperature_c=21.0, pressure_hpa=1013.0, humidity_pct=50.0)
        self._player.set_climate(Climate(reading, Mood.CHILL))
        if scenario != SpotifyMockScenario.UNLINKED:
            self._player.set_client(self.client)
        self.wait()

    def _show(self, update: SpotifyUpdate) -> None:
        self.app.show(update, self._ctx)

    def execute(self, command: SpotifyCommand) -> None:
        self._player.execute(command)

    def set_active(self, is_active: bool) -> None:
        self._player.set_active(is_active)

    def wait(self, seconds: float = 20.0) -> None:
        self._now += seconds
        self._player.tick()

    def press(self, button: ButtonControl, gesture: ButtonGesture = ButtonGesture.SHORT) -> None:
        self._input(ButtonEvent(button, gesture))

    def turn(self, delta: int) -> None:
        self._input(EncoderEvent(delta))

    def _input(self, event: InputEvent) -> None:
        self.app.on_input(event, self._ctx)

    def view(self) -> ViewId:
        return self.app.current_view

    def second_playlist(self) -> str:
        return self.app._playlists._playlists.items[1].uri

    def playlist_uri(self) -> str | None:
        playback = self.client.get_playback()
        return playback.playlist_uri if playback is not None and playback.is_playing else None

    def status(self) -> SpotifyStatus:
        return self.app._state.status


@pytest.fixture
def db(tmp_path: Path) -> Iterator[PiDatabase]:
    database = PiDatabase(tmp_path / "flow.db")
    database.migrate()
    yield database
    database.close()


def _play_second_playlist(gizmo: SpotifyOnGizmo) -> None:
    gizmo.press(ButtonControl.RED)
    gizmo.turn(1)
    gizmo.press(ButtonControl.GREEN)


def test_playlist_waits_for_device_chosen_by_the_user(db: PiDatabase) -> None:
    gizmo = SpotifyOnGizmo(db, SpotifyMockScenario.IDLE_DEVICES)
    _play_second_playlist(gizmo)
    assert gizmo.view() == ViewId.DEVICES

    gizmo.turn(1)
    gizmo.press(ButtonControl.GREEN)
    assert gizmo.view() == ViewId.NOW_PLAYING
    assert gizmo.playlist_uri() == gizmo.second_playlist()
    playback = gizmo.client.get_playback()
    assert playback is not None and playback.device_name == "Phone"


def test_cancelled_device_choice_plays_nothing(db: PiDatabase) -> None:
    gizmo = SpotifyOnGizmo(db, SpotifyMockScenario.IDLE_DEVICES)
    _play_second_playlist(gizmo)
    gizmo.press(ButtonControl.RED)
    gizmo.wait()
    assert (gizmo.view(), gizmo.status()) == (ViewId.NOW_PLAYING, SpotifyStatus.IDLE)
    assert gizmo.playlist_uri() is None


def test_playlist_starts_after_opening_spotify_on_pc(db: PiDatabase) -> None:
    gizmo = SpotifyOnGizmo(db, SpotifyMockScenario.NO_DEVICES)
    _play_second_playlist(gizmo)
    assert (gizmo.view(), gizmo.status()) == (ViewId.NO_DEVICE, SpotifyStatus.NO_DEVICES)

    gizmo.press(ButtonControl.GREEN)
    assert (gizmo.view(), gizmo.status()) == (ViewId.NOW_PLAYING, SpotifyStatus.PLAYING)
    assert gizmo.playlist_uri() == gizmo.second_playlist()


def test_login_requested_on_gizmo_unlocks_the_player(db: PiDatabase) -> None:
    gizmo = SpotifyOnGizmo(db, SpotifyMockScenario.UNLINKED)
    assert (gizmo.view(), gizmo.status()) == (ViewId.LINK_ACCOUNT, SpotifyStatus.UNLINKED)

    gizmo.press(ButtonControl.GREEN)
    assert gizmo.view() == ViewId.CONNECTING
    gizmo.wait()
    assert gizmo.status() == SpotifyStatus.IDLE
    _play_second_playlist(gizmo)
    assert gizmo.playlist_uri() == gizmo.second_playlist()


def test_losing_internet_closes_lists_and_shows_why(db: PiDatabase) -> None:
    gizmo = SpotifyOnGizmo(db, SpotifyMockScenario.READY)
    gizmo.press(ButtonControl.RED)
    gizmo.client.is_reachable = False
    gizmo.wait()
    assert gizmo.view() == ViewId.PLAYLISTS
    gizmo.wait()
    assert (gizmo.view(), gizmo.status()) == (ViewId.OFFLINE, SpotifyStatus.OFFLINE)

    gizmo.client.is_reachable = True
    gizmo.wait()
    assert gizmo.view() == ViewId.NOW_PLAYING


def test_transport_and_volume(db: PiDatabase) -> None:
    gizmo = SpotifyOnGizmo(db, SpotifyMockScenario.READY)
    _play_second_playlist(gizmo)
    first = gizmo.client.get_playback()
    assert first is not None and first.volume_percent is not None

    gizmo.press(ButtonControl.GREEN, ButtonGesture.DOUBLE)
    gizmo.turn(2)
    gizmo.wait()
    changed = gizmo.client.get_playback()
    assert changed is not None
    assert changed.track_name != first.track_name
    assert changed.volume_percent == first.volume_percent + 10

    gizmo.press(ButtonControl.GREEN)
    assert gizmo.status() == SpotifyStatus.PAUSED
