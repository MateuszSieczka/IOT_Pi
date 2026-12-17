import threading
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel

from pc_daemon.__main__ import to_spotify_context
from pc_daemon.engine import RuntimeStatus
from pc_daemon.models import SpotifyMockScenario
from pc_daemon.mood import MoodAssessment, PressureTrend
from pc_daemon.spotify import (
    MockSpotifyClient,
    SpotifyClientError,
    SpotifyContext,
    SpotifyPlayback,
    SpotifyService,
    SpotifyUser,
)
from pc_daemon.spotify.client import SpotifyPremiumRequiredError
from pc_daemon.spotify.service import COMMAND_FAILED_FEEDBACK, PREMIUM_REQUIRED_FEEDBACK
from pc_daemon.storage import Database, list_spotify_play_history
from shared.mqtt_client import MqttPublisher
from shared.mqtt_topics import PayloadT, PcOwner, PcTopics, TopicSpec
from shared.protocol import (
    AppMode,
    EnvironmentPayload,
    FeedbackPayload,
    SpotifyCancelPendingCmd,
    SpotifyCommand,
    SpotifyDeviceItem,
    SpotifyNextCmd,
    SpotifyOpenPcAppCmd,
    SpotifyPlaylistItem,
    SpotifyPlaylistSource,
    SpotifyPlayPauseCmd,
    SpotifyPlayPlaylistCmd,
    SpotifyPreviousCmd,
    SpotifyRefreshCmd,
    SpotifyRequestLoginCmd,
    SpotifySelectDeviceCmd,
    SpotifyStatePayload,
    SpotifyStatus,
    SpotifyVolumeDeltaCmd,
)
from shared.protocol import SpotifyMood as Mood


class FakePublisher(MqttPublisher[PcOwner]):
    def __init__(self) -> None:
        self.messages: list[tuple[TopicSpec[PcOwner, Any], BaseModel]] = []

    def publish(self, topic: TopicSpec[PcOwner, PayloadT], payload: PayloadT) -> None:
        self.messages.append((topic, payload))


def _context(
    *,
    mode: AppMode = AppMode.SPOTIFY,
    profile_id: int = 1,
    mood: Mood = Mood.FOCUS,
) -> SpotifyContext:
    return SpotifyContext(
        mqtt_connected=True,
        pi_online=True,
        pi_mode=mode,
        profile_id=profile_id,
        environment=EnvironmentPayload(temperature_c=21.0, pressure_hpa=1013.0, humidity_pct=50.0),
        mood=mood,
    )


@pytest.fixture
def db(tmp_path: Path) -> Iterator[Database]:
    database = Database(f"sqlite:///{(tmp_path / 'spotify.db').as_posix()}")
    database.initialize()
    yield database
    database.close()


def _drain(service: SpotifyService, *, now: float) -> None:
    while not service._queue.empty():
        service.handle_event(service._queue.get_nowait(), now=now)


def test_unlinked_service_reports_unlinked_and_feedback_on_commands(tmp_path: Path) -> None:
    db = Database(f"sqlite:///{(tmp_path / 'unlinked.db').as_posix()}")
    db.initialize()
    pub = FakePublisher()
    feedbacks: list[FeedbackPayload] = []
    service = SpotifyService(
        database=db,
        publisher=pub,
        on_feedback=feedbacks.append,
    )

    try:
        service.poll_once(now=1.0, force_publish=True)
        assert service.get_state().status == SpotifyStatus.UNLINKED
        assert any(t == PcTopics.SPOTIFY_STATE for t, _ in pub.messages)

        service.execute_command(SpotifyPlayPauseCmd(), now=2.0)
        assert feedbacks[-1].ok is False

        service.execute_command(SpotifyRequestLoginCmd(), now=3.0)
        assert feedbacks[-1].text == "Link in Web UI"
    finally:
        db.close()


def test_mock_service_playback_debounced_volume_and_sqlite_learning(tmp_path: Path) -> None:
    db = Database(f"sqlite:///{(tmp_path / 'spot.db').as_posix()}")
    snapshot = db.initialize()
    pub = FakePublisher()
    now = 10.0
    client = MockSpotifyClient(initial_volume=50)
    service = SpotifyService(
        client=client,
        database=db,
        publisher=pub,
        volume_debounce_s=0.2,
        clock=lambda: now,
    )

    try:
        service.update_context(_context(profile_id=snapshot.default_profile.id, mood=Mood.FOCUS))
        _drain(service, now=now)

        # Playlists generated for FOCUS mood (discovered + user)
        playlists = service.get_playlists()
        assert playlists.mood == Mood.FOCUS
        assert any(p.source == SpotifyPlaylistSource.DISCOVERED for p in playlists.items)
        assert any(p.source == SpotifyPlaylistSource.USER for p in playlists.items)
        chosen = playlists.items[0]

        # Play playlist -> transitions to PLAYING
        service.execute_command(SpotifyPlayPlaylistCmd(playlist_uri=chosen.uri), now=now)
        state = service.get_state()
        assert state.status == SpotifyStatus.PLAYING
        assert state.device_name == "Desktop PC"
        first_track = state.track_name

        # Next / Previous track
        service.execute_command(SpotifyNextCmd(), now=11.0)
        assert service.get_state().track_name != first_track
        service.execute_command(SpotifyPreviousCmd(), now=12.0)
        assert service.get_state().track_name == first_track

        # Rapid encoder volume ticks are debounced into one volume update (+3 * 5% = +15%)
        service.execute_command(SpotifyVolumeDeltaCmd(delta=1), now=12.0)
        service.execute_command(SpotifyVolumeDeltaCmd(delta=2), now=12.05)
        now = 12.15
        service.tick(now=now)
        assert service.get_state().volume_percent == 50  # still waiting for debounce

        now = 12.26
        service.tick(now=now)
        assert service.get_state().volume_percent == 65

        # Polling across 30s of active playback records habit to SQLite and promotes to LEARNED
        now = 45.0
        service.poll_once(now=now)
        with db.session() as session:
            rows = list_spotify_play_history(session)
        assert len(rows) == 1
        assert rows[0].spotify_user_id == "mock"
        assert rows[0].playlist_uri == chosen.uri
        assert rows[0].temperature_c == 21.0
        assert any(
            p.uri == chosen.uri and p.source == SpotifyPlaylistSource.LEARNED
            for p in service.get_playlists().items
        )

        # Switching to another Spotify account isolates learned history
        service.set_client(MockSpotifyClient(user_id="other-account", display_name="Other"))
        _drain(service, now=46.0)
        assert service.get_user() == SpotifyUser(id="other-account", display_name="Other")
        assert not any(
            p.source == SpotifyPlaylistSource.LEARNED for p in service.get_playlists().items
        )

        # Switching back restores the original account's learned recommendations
        service.set_client(client)
        _drain(service, now=47.0)
        assert service.get_user() == SpotifyUser(id="mock", display_name="Mock User")
        assert any(
            p.uri == chosen.uri and p.source == SpotifyPlaylistSource.LEARNED
            for p in service.get_playlists().items
        )

        # Pause & Refresh
        service.execute_command(SpotifyPlayPauseCmd(), now=48.0)
        assert service.get_state().status == SpotifyStatus.PAUSED
        service.execute_command(SpotifyRefreshCmd(), now=49.0)
        assert service.get_playlists().mood == Mood.FOCUS
    finally:
        db.close()


def test_choose_device_and_open_pc_app_pending_action_flows(tmp_path: Path) -> None:
    db = Database(f"sqlite:///{(tmp_path / 'devflow.db').as_posix()}")
    db.initialize()
    pub = FakePublisher()

    # Flow 1: devices exist, none active -> CHOOSE_DEVICE -> SELECT_DEVICE executes pending play
    inactive_client = MockSpotifyClient(
        devices=(
            SpotifyDeviceItem(id="dev-pc", name="Desktop PC", is_active=False),
            SpotifyDeviceItem(id="dev-phone", name="Phone", is_active=False),
        )
    )
    svc_choose = SpotifyService(
        client=inactive_client,
        database=db,
        publisher=pub,
        open_pc_wait_s=0.0,
    )
    target_uri = "spotify:playlist:mock-cozy-1"

    try:
        svc_choose.execute_command(SpotifyPlayPlaylistCmd(playlist_uri=target_uri), now=1.0)
        assert svc_choose.get_state().status == SpotifyStatus.CHOOSE_DEVICE
        assert len(svc_choose.get_devices().items) == 2

        svc_choose.execute_command(SpotifySelectDeviceCmd(device_id="dev-phone"), now=2.0)
        assert svc_choose.get_state().status == SpotifyStatus.PLAYING
        assert svc_choose.get_state().device_name == "Phone"

        # Flow 2: no devices -> NO_DEVICES -> OPEN_PC_APP spawns PC device and plays pending action
        empty_client = MockSpotifyClient(devices=())
        svc_empty = SpotifyService(
            client=empty_client,
            database=db,
            publisher=pub,
            launch_pc_app=lambda: bool(empty_client.spawn_pc_device()),
            open_pc_wait_s=0.0,
        )
        svc_empty.execute_command(SpotifyPlayPlaylistCmd(playlist_uri=target_uri), now=1.0)
        assert svc_empty.get_state().status == SpotifyStatus.NO_DEVICES

        svc_empty.execute_command(SpotifyOpenPcAppCmd(), now=2.0)
        assert svc_empty.get_state().status == SpotifyStatus.PLAYING
        assert svc_empty.get_state().device_name == "Desktop PC"
    finally:
        db.close()


def _inactive_devices_client() -> MockSpotifyClient:
    return MockSpotifyClient(
        devices=(
            SpotifyDeviceItem(id="dev-pc", name="Desktop PC"),
            SpotifyDeviceItem(id="dev-phone", name="Phone"),
        )
    )


def test_cancel_pending_leaves_device_choice_and_drops_postponed_playlist(db: Database) -> None:
    client = _inactive_devices_client()
    service = SpotifyService(client=client, database=db, publisher=FakePublisher())
    service.execute_command(
        SpotifyPlayPlaylistCmd(playlist_uri="spotify:playlist:mock-cozy-1"), now=1.0
    )
    assert service.get_state().status == SpotifyStatus.CHOOSE_DEVICE

    service.execute_command(SpotifyCancelPendingCmd(), now=2.0)
    assert service.get_state().status == SpotifyStatus.IDLE

    service.execute_command(SpotifySelectDeviceCmd(device_id="dev-pc"), now=3.0)
    assert client.get_playback() is None


def test_playback_started_elsewhere_drops_postponed_playlist(db: Database) -> None:
    client = _inactive_devices_client()
    service = SpotifyService(client=client, database=db, publisher=FakePublisher())
    service.execute_command(
        SpotifyPlayPlaylistCmd(playlist_uri="spotify:playlist:mock-cozy-1"), now=1.0
    )

    client.play("dev-phone", "spotify:playlist:mock-night-1")
    service.poll_once(now=5.0)
    service.execute_command(SpotifySelectDeviceCmd(device_id="dev-pc"), now=6.0)

    playback = client.get_playback()
    assert playback is not None
    assert playback.device_name == "Desktop PC"
    assert playback.playlist_uri == "spotify:playlist:mock-night-1"


def test_user_playlists_are_available_without_sensor_readings(db: Database) -> None:
    service = SpotifyService(client=MockSpotifyClient(), database=db, publisher=FakePublisher())
    service.poll_once(now=1.0)
    playlists = service.get_playlists()
    assert playlists.mood is None
    assert playlists.items
    assert all(p.source == SpotifyPlaylistSource.USER for p in playlists.items)

    # The first sensor reading adds mood-based recommendations
    service.update_context(_context(mood=Mood.COZY))
    _drain(service, now=2.0)
    assert service.get_playlists().mood == Mood.COZY
    assert any(p.source == SpotifyPlaylistSource.DISCOVERED for p in service.get_playlists().items)


def test_account_without_playlists_is_not_refetched_on_every_poll(db: Database) -> None:
    class EmptyAccountClient(MockSpotifyClient):
        fetches = 0

        def get_user_playlists(self) -> tuple[SpotifyPlaylistItem, ...]:
            self.fetches += 1
            return ()

    client = EmptyAccountClient()
    service = SpotifyService(client=client, database=db, publisher=FakePublisher())
    for now in (1.0, 2.0, 3.0):
        service.poll_once(now=now)
    assert client.fetches == 1


def test_play_is_recorded_once_sensor_reading_arrives_after_threshold(db: Database) -> None:
    client = MockSpotifyClient()
    service = SpotifyService(client=client, database=db, publisher=FakePublisher())
    client.play("mock-pc", "spotify:playlist:mock-cozy-1")

    def recorded() -> int:
        with db.session() as session:
            return len(list_spotify_play_history(session))

    for now in (0.0, 31.0, 40.0):
        service.poll_once(now=now)
    assert recorded() == 0

    service.update_context(_context(mode=AppMode.APP))
    _drain(service, now=41.0)
    for now in (45.0, 50.0):
        service.poll_once(now=now)
    assert recorded() == 1


def test_every_volume_change_is_answered_with_state(db: Database) -> None:
    class FixedVolumeClient(MockSpotifyClient):
        def set_volume(self, volume_percent: int, device_id: str | None = None) -> None:
            raise SpotifyClientError("Device does not support volume", status_code=403)

    def states_after_turns(client: MockSpotifyClient, *deltas: int) -> list[int | None]:
        client.play("mock-pc")
        publisher = FakePublisher()
        service = SpotifyService(
            client=client,
            database=db,
            publisher=publisher,
            on_feedback=feedbacks.append,
            volume_debounce_s=0.0,
        )
        service.poll_once(now=1.0)
        publisher.messages.clear()
        for delta in deltas:
            service.execute_command(SpotifyVolumeDeltaCmd(delta=delta), now=2.0)
        service.tick(now=2.0)
        return [
            payload.volume_percent
            for _topic, payload in publisher.messages
            if isinstance(payload, SpotifyStatePayload)
        ]

    feedbacks: list[FeedbackPayload] = []
    assert states_after_turns(MockSpotifyClient(initial_volume=50), 1) == [55]
    # Nothing changes here, but the Pi still has to drop its preview
    assert states_after_turns(MockSpotifyClient(initial_volume=100), 1) == [100]
    assert states_after_turns(MockSpotifyClient(initial_volume=50), 1, -1) == [50]
    assert feedbacks == []

    assert states_after_turns(FixedVolumeClient(initial_volume=50), 1) == [50]
    assert feedbacks == [COMMAND_FAILED_FEEDBACK]


def test_every_playback_command_is_answered_with_state(db: Database) -> None:
    class UnreachableDeviceClient(MockSpotifyClient):
        def play(self, device_id: str, context_uri: str | None = None) -> None:
            raise SpotifyClientError("Device not found", status_code=404)

    publisher = FakePublisher()
    service = SpotifyService(
        client=UnreachableDeviceClient.for_scenario(SpotifyMockScenario.IDLE_DEVICES),
        database=db,
        publisher=publisher,
    )

    def answer(command: SpotifyCommand) -> list[SpotifyStatus]:
        publisher.messages.clear()
        service.execute_command(command, now=1.0)
        return [p.status for _topic, p in publisher.messages if isinstance(p, SpotifyStatePayload)]

    choose_device = [SpotifyStatus.CHOOSE_DEVICE]
    assert answer(SpotifyPlayPauseCmd()) == choose_device
    assert answer(SpotifyPlayPauseCmd()) == choose_device
    # A failed choice ends the waiting instead of leaving the Pi on the device list
    assert answer(SpotifySelectDeviceCmd(device_id="mock-phone")) == [SpotifyStatus.IDLE]
    assert answer(SpotifyCancelPendingCmd()) == [SpotifyStatus.IDLE]


class SlowlyReportingClient(MockSpotifyClient):
    """Like Spotify, keeps reporting the previous state for a moment after a command."""

    def __init__(self) -> None:
        super().__init__(initial_volume=50)
        self.play("mock-pc", "spotify:playlist:mock-cozy-1")
        self.device_reads = 0
        self._reported = super().get_playback()

    def catch_up(self) -> None:
        self._reported = super().get_playback()

    def get_playback(self) -> SpotifyPlayback | None:
        return self._reported

    def get_devices(self) -> tuple[SpotifyDeviceItem, ...]:
        self.device_reads += 1
        return super().get_devices()

    def real_volume(self) -> int | None:
        playback = super().get_playback()
        return playback.volume_percent if playback is not None else None


def test_commands_are_visible_before_spotify_reports_them(db: Database) -> None:
    client = SlowlyReportingClient()
    service = SpotifyService(
        client=client, database=db, publisher=FakePublisher(), volume_debounce_s=0.0
    )
    service.poll_once(now=0.0)

    # Every turn starts from the volume set before, not from the outdated report
    for now in (1.0, 1.4, 1.8):
        service.execute_command(SpotifyVolumeDeltaCmd(delta=1), now=now)
        service.tick(now=now)
    assert (client.real_volume(), service.get_state().volume_percent) == (65, 65)

    service.execute_command(SpotifyPlayPauseCmd(), now=2.0)
    assert service.get_state().status == SpotifyStatus.PAUSED
    service.execute_command(SpotifyPlayPauseCmd(), now=2.2)
    assert service.get_state().status == SpotifyStatus.PLAYING

    # If Spotify never confirms a change, its own report wins in the end
    service.execute_command(SpotifyPlayPauseCmd(), now=3.0)
    service.poll_once(now=20.0)
    assert service.get_state().status == SpotifyStatus.PLAYING
    assert service.get_state().volume_percent == 50


def test_result_of_command_is_checked_again_soon(db: Database) -> None:
    client = SlowlyReportingClient()
    service = SpotifyService(client=client, database=db, publisher=FakePublisher())
    service.poll_once(now=0.0)
    first_track = service.get_state().track_name

    service.execute_command(SpotifyNextCmd(), now=1.0)
    assert service.get_state().track_name == first_track
    client.catch_up()
    service.tick(now=1.5)
    assert service.get_state().track_name == first_track
    service.tick(now=2.0)
    assert service.get_state().track_name != first_track


def test_devices_are_read_less_often_than_playback(db: Database) -> None:
    client = SlowlyReportingClient()
    service = SpotifyService(client=client, database=db, publisher=FakePublisher())
    for now in (0.0, 2.5, 5.0, 7.5):
        service.poll_once(now=now)
    assert client.device_reads == 1
    service.poll_once(now=10.0)
    assert client.device_reads == 2

    # Music moved to another device, so the known list is outdated
    client.transfer_playback("mock-phone", play=True)
    client.catch_up()
    service.poll_once(now=11.0)
    assert client.device_reads == 3
    assert service.get_devices().items[1].is_active


def test_missing_premium_is_explained_on_the_pi(db: Database) -> None:
    class FreeAccountClient(MockSpotifyClient):
        def next_track(self, device_id: str | None = None) -> None:
            raise SpotifyPremiumRequiredError("Premium required", status_code=403)

    feedbacks: list[FeedbackPayload] = []
    service = SpotifyService(
        client=FreeAccountClient(),
        database=db,
        publisher=FakePublisher(),
        on_feedback=feedbacks.append,
    )
    service.execute_command(SpotifyNextCmd(), now=1.0)
    assert feedbacks == [PREMIUM_REQUIRED_FEEDBACK]


def test_worker_survives_unexpected_errors_and_reports_failed_command(db: Database) -> None:
    class BrokenNextClient(MockSpotifyClient):
        def next_track(self, device_id: str | None = None) -> None:
            raise ValueError("unexpected payload")

    feedbacks: list[FeedbackPayload] = []
    failed = threading.Event()
    paused = threading.Event()

    def on_feedback(feedback: FeedbackPayload) -> None:
        feedbacks.append(feedback)
        failed.set()

    def on_state(state: SpotifyStatePayload) -> None:
        if state.status == SpotifyStatus.PAUSED:
            paused.set()

    client = BrokenNextClient()
    client.play("mock-pc", "spotify:playlist:mock-cozy-1")
    service = SpotifyService(
        client=client,
        database=db,
        publisher=FakePublisher(),
        on_feedback=on_feedback,
        on_state_change=on_state,
    )
    service.start()
    try:
        service.post_command(SpotifyNextCmd())
        assert failed.wait(timeout=5.0)
        assert feedbacks == [COMMAND_FAILED_FEEDBACK]

        service.post_command(SpotifyPlayPauseCmd())
        assert paused.wait(timeout=5.0)
    finally:
        service.stop()


def test_engine_status_is_translated_to_spotify_context() -> None:
    environment = EnvironmentPayload(temperature_c=18.5, pressure_hpa=998.0, humidity_pct=70.0)
    status = RuntimeStatus(
        mqtt_connected=True,
        pi_online=True,
        pi_mode=AppMode.SPOTIFY,
        active_profile_id=7,
        active_profile="Work",
        active_app="Desktop",
        active_process="*",
        last_rfid_uid=None,
        environment=environment,
        vibe=MoodAssessment(
            mood=Mood.COZY,
            pressure_trend=PressureTrend.FALLING,
            pressure_delta_hpa=-2.0,
            reason="low pressure",
        ),
    )
    assert to_spotify_context(status) == SpotifyContext(
        mqtt_connected=True,
        pi_online=True,
        pi_mode=AppMode.SPOTIFY,
        profile_id=7,
        environment=environment,
        mood=Mood.COZY,
    )
    assert to_spotify_context(replace(status, vibe=None)).mood is None
