from pathlib import Path
from typing import Any

from pydantic import BaseModel

from pc_daemon.engine import RuntimeStatus
from pc_daemon.spotify import (
    MockSpotifyClient,
    MoodAssessment,
    PressureTrend,
    SpotifyService,
    SpotifyUser,
)
from pc_daemon.storage import Database, list_spotify_play_history
from shared.mqtt_client import MqttPublisher
from shared.mqtt_topics import PayloadT, PcOwner, PcTopics, TopicSpec
from shared.protocol import (
    AppMode,
    EnvironmentPayload,
    FeedbackPayload,
    SpotifyDeviceItem,
    SpotifyNextCmd,
    SpotifyOpenPcAppCmd,
    SpotifyPlaylistSource,
    SpotifyPlayPauseCmd,
    SpotifyPlayPlaylistCmd,
    SpotifyPreviousCmd,
    SpotifyRefreshCmd,
    SpotifyRequestLoginCmd,
    SpotifySelectDeviceCmd,
    SpotifyStatus,
    SpotifyVolumeDeltaCmd,
)
from shared.protocol import SpotifyMood as Mood


class FakePublisher(MqttPublisher[PcOwner]):
    def __init__(self) -> None:
        self.messages: list[tuple[TopicSpec[PcOwner, Any], BaseModel]] = []

    def publish(self, topic: TopicSpec[PcOwner, PayloadT], payload: PayloadT) -> None:
        self.messages.append((topic, payload))


def _status(
    *,
    mode: AppMode = AppMode.SPOTIFY,
    profile_id: int = 1,
    mood: Mood = Mood.FOCUS,
    temp: float = 21.0,
) -> RuntimeStatus:
    return RuntimeStatus(
        mqtt_connected=True,
        pi_online=True,
        pi_mode=mode,
        active_profile_id=profile_id,
        active_profile="Default",
        active_app="Desktop",
        active_process="*",
        last_rfid_uid=None,
        environment=EnvironmentPayload(temperature_c=temp, pressure_hpa=1013.0, humidity_pct=50.0),
        vibe=MoodAssessment(
            mood=mood,
            pressure_trend=PressureTrend.STABLE,
            pressure_delta_hpa=0.0,
            reason="workday",
        ),
    )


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
        volume_step_pct=5,
        clock=lambda: now,
    )

    try:
        service.update_context(_status(profile_id=snapshot.default_profile.id, mood=Mood.FOCUS))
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
