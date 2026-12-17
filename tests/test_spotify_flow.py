"""SpotifyApp on the Pi driving SpotifyService on the PC, linked by serialized MQTT payloads."""

from collections import deque
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any, Final

import pytest

from pc_daemon.models import SpotifyMockScenario
from pc_daemon.spotify import MockSpotifyClient, SpotifyContext, SpotifyService
from pc_daemon.storage import Database
from pi_device.apps.base import AppContext
from pi_device.apps.spotify import SpotifyApp
from pi_device.apps.spotify.view import ViewId
from pi_device.input_events import ButtonEvent, EncoderEvent, InputEvent
from shared.mqtt_client import MqttPublisher, MqttRouter
from shared.mqtt_topics import OwnerT, PayloadT, TopicSpec
from shared.protocol import (
    SPOTIFY_COMMAND_ADAPTER,
    AppMode,
    ButtonControl,
    ButtonGesture,
    EnvironmentPayload,
    SpotifyMood,
    SpotifyStatus,
)

CONTEXT: Final[SpotifyContext] = SpotifyContext(
    mqtt_connected=True,
    pi_online=True,
    pi_mode=AppMode.SPOTIFY,
    environment=EnvironmentPayload(temperature_c=21.0, pressure_hpa=1013.0, humidity_pct=50.0),
    mood=SpotifyMood.CHILL,
)


class QueuePublisher(MqttPublisher[OwnerT]):
    """Queues messages instead of delivering them inside publish(), like a real broker."""

    def __init__(self, queue: deque[Callable[[], Any]], deliver: Callable[[str, str], Any]) -> None:
        self._queue = queue
        self._deliver = deliver

    def publish(self, topic: TopicSpec[OwnerT, PayloadT], payload: PayloadT) -> None:
        raw = payload.model_dump_json()
        self._queue.append(lambda: self._deliver(topic.name, raw))


class SpotifyLink:
    def __init__(self, database: Database, scenario: SpotifyMockScenario) -> None:
        self.client = MockSpotifyClient.for_scenario(scenario)
        self._now = 0.0
        self._messages: deque[Callable[[], Any]] = deque()
        self._service = SpotifyService(
            client=self.client,
            database=database,
            publisher=QueuePublisher(
                self._messages, lambda name, raw: self._pi_router.dispatch(name, raw)
            ),
            on_login_request=lambda: self.client.set_authenticated(True),
            launch_pc_app=lambda: bool(self.client.spawn_pc_device()),
            open_pc_wait_s=0.0,
        )
        self.app = SpotifyApp()
        self._ctx = AppContext(
            publisher=QueuePublisher(self._messages, lambda _name, raw: self._execute(raw)),
            request_redraw=lambda: None,
            open_app_menu=lambda: None,
        )
        self._ctx.pc_online = True
        self._pi_router = MqttRouter(self.app.routes(self._ctx))
        self._service.update_context(CONTEXT)
        self._service.handle_event(self._service._queue.get_nowait(), now=self._now)
        self.wait()

    def _execute(self, raw_command: str) -> None:
        self._service.execute_command(
            SPOTIFY_COMMAND_ADAPTER.validate_json(raw_command), now=self._now
        )

    def wait(self, seconds: float = 20.0) -> None:
        """Let the PC poll Spotify and deliver all messages in both directions."""
        self._now += seconds
        self._service.tick(now=self._now)
        self._deliver_messages()

    def _deliver_messages(self) -> None:
        while self._messages:
            self._messages.popleft()()

    def press(self, button: ButtonControl, gesture: ButtonGesture = ButtonGesture.SHORT) -> None:
        self._input(ButtonEvent(button, gesture))

    def turn(self, delta: int) -> None:
        self._input(EncoderEvent(delta))

    def _input(self, event: InputEvent) -> None:
        self.app.on_input(event, self._ctx)
        self._deliver_messages()

    def view(self) -> ViewId:
        return self.app.current_view

    def second_playlist(self) -> str:
        return self._service.get_playlists().items[1].uri

    def playlist_uri(self) -> str | None:
        playback = self.client.get_playback()
        return playback.playlist_uri if playback is not None and playback.is_playing else None

    def status(self) -> SpotifyStatus:
        return self._service.get_state().status


@pytest.fixture
def db(tmp_path: Path) -> Iterator[Database]:
    database = Database(f"sqlite:///{(tmp_path / 'flow.db').as_posix()}")
    database.initialize()
    yield database
    database.close()


def _play_second_playlist(link: SpotifyLink) -> None:
    link.press(ButtonControl.RED)
    link.turn(1)
    link.press(ButtonControl.GREEN)


def test_playlist_waits_for_device_chosen_on_pi(db: Database) -> None:
    link = SpotifyLink(db, SpotifyMockScenario.IDLE_DEVICES)
    _play_second_playlist(link)
    assert link.view() == ViewId.DEVICES

    link.turn(1)
    link.press(ButtonControl.GREEN)
    assert link.view() == ViewId.NOW_PLAYING
    assert link.playlist_uri() == link.second_playlist()
    playback = link.client.get_playback()
    assert playback is not None and playback.device_name == "Phone"


def test_cancelled_device_choice_plays_nothing(db: Database) -> None:
    link = SpotifyLink(db, SpotifyMockScenario.IDLE_DEVICES)
    _play_second_playlist(link)
    link.press(ButtonControl.RED)
    link.wait()
    assert (link.view(), link.status()) == (ViewId.NOW_PLAYING, SpotifyStatus.IDLE)
    assert link.playlist_uri() is None


def test_playlist_starts_after_opening_spotify_on_pc(db: Database) -> None:
    link = SpotifyLink(db, SpotifyMockScenario.NO_DEVICES)
    _play_second_playlist(link)
    assert (link.view(), link.status()) == (ViewId.NO_DEVICE, SpotifyStatus.NO_DEVICES)

    link.press(ButtonControl.GREEN)
    assert (link.view(), link.status()) == (ViewId.NOW_PLAYING, SpotifyStatus.PLAYING)
    assert link.playlist_uri() == link.second_playlist()


def test_login_requested_on_pi_unlocks_player(db: Database) -> None:
    link = SpotifyLink(db, SpotifyMockScenario.UNLINKED)
    assert (link.view(), link.status()) == (ViewId.LINK_ACCOUNT, SpotifyStatus.UNLINKED)

    link.press(ButtonControl.GREEN)
    link.wait()
    assert link.status() == SpotifyStatus.IDLE
    _play_second_playlist(link)
    assert link.playlist_uri() == link.second_playlist()


def test_transport_and_volume(db: Database) -> None:
    link = SpotifyLink(db, SpotifyMockScenario.READY)
    _play_second_playlist(link)
    first = link.client.get_playback()
    assert first is not None and first.volume_percent is not None

    link.press(ButtonControl.GREEN, ButtonGesture.DOUBLE)
    link.turn(2)
    link.wait()
    changed = link.client.get_playback()
    assert changed is not None
    assert changed.track_name != first.track_name
    assert changed.volume_percent == first.volume_percent + 10

    link.press(ButtonControl.GREEN)
    assert link.status() == SpotifyStatus.PAUSED
