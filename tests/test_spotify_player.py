from collections.abc import Iterator
from pathlib import Path
from typing import Final

import pytest

from pi_device.climate import Climate
from pi_device.spotify.client import (
    SpotifyClient,
    SpotifyClientError,
    SpotifyPlayback,
    SpotifyPremiumRequiredError,
)
from pi_device.spotify.mock_client import MockSpotifyClient, SpotifyMockScenario
from pi_device.spotify.models import (
    SpotifyCancelPendingCmd,
    SpotifyCommand,
    SpotifyDevice,
    SpotifyDevices,
    SpotifyLaunchOnPcCmd,
    SpotifyNextCmd,
    SpotifyOpenPlaylistsCmd,
    SpotifyPlaylist,
    SpotifyPlaylists,
    SpotifyPlayPauseCmd,
    SpotifyPlayPlaylistCmd,
    SpotifyPreviousCmd,
    SpotifyRefreshPlaylistsCmd,
    SpotifyRequestLoginCmd,
    SpotifySelectDeviceCmd,
    SpotifyState,
    SpotifyStatus,
    SpotifyUpdate,
    SpotifyVolumeDeltaCmd,
)
from pi_device.spotify.player import (
    ACTIVE_POLL_INTERVAL_S,
    BACKGROUND_POLL_INTERVAL_S,
    COMMAND_FAILED_FEEDBACK,
    CONFIRMATION_CHECKS,
    CONFIRMATION_INTERVAL_S,
    LAUNCH_WAIT_S,
    OFFLINE_FEEDBACK,
    PC_OFFLINE_FEEDBACK,
    PREMIUM_REQUIRED_FEEDBACK,
    SpotifyPlayer,
)
from pi_device.spotify.playlist_feed import PLAYLISTS_MAX_AGE_S
from pi_device.storage import PiDatabase, list_spotify_plays
from shared.protocol import EnvironmentPayload, FeedbackPayload, Mood

COZY_PLAYLIST: Final[str] = "spotify:playlist:mock-cozy-1"


def climate(mood: Mood = Mood.FOCUS) -> Climate:
    environment = EnvironmentPayload(temperature_c=21.0, pressure_hpa=1013.0, humidity_pct=50.0)
    return Climate(environment, mood)


class PlayerHarness:
    """Player with a controlled clock and the last news it gave to the screen."""

    def __init__(self, db: PiDatabase) -> None:
        self.now = 0.0
        self.states: list[SpotifyState] = []
        self.playlists = SpotifyPlaylists()
        self.all_playlists: list[SpotifyPlaylists] = []
        self.devices = SpotifyDevices()
        self.feedback: list[FeedbackPayload] = []
        self.login_requests = 0
        self.launched = 0
        self.has_pc = True
        self.player = SpotifyPlayer(
            database=db,
            on_update=self._show,
            on_feedback=self.feedback.append,
            request_login=self._request_login,
            launch_on_pc=self._launch,
            clock=lambda: self.now,
        )

    def _show(self, update: SpotifyUpdate) -> None:
        match update:
            case SpotifyState():
                self.states.append(update)
            case SpotifyPlaylists():
                self.playlists = update
                self.all_playlists.append(update)
            case SpotifyDevices():
                self.devices = update

    def _request_login(self) -> None:
        self.login_requests += 1

    def _launch(self) -> bool:
        self.launched += 1
        return self.has_pc

    @property
    def state(self) -> SpotifyState:
        return self.states[-1] if self.states else SpotifyState()

    def use(self, client: SpotifyClient | None, *, mood: Mood | None = Mood.FOCUS) -> None:
        self.player.set_client(client)
        if mood is not None:
            self.player.set_climate(climate(mood))
        self.player.tick()

    def execute(self, command: SpotifyCommand, *, at: float | None = None) -> None:
        self.now = self.now if at is None else at
        self.player.execute(command)

    def poll(self, *, at: float) -> None:
        self.now = at
        self.player.poll()

    def tick(self, *, at: float) -> None:
        self.now = at
        self.player.tick()

    def turn_volume(self, *deltas: int) -> None:
        for delta in deltas:
            self.player.execute(SpotifyVolumeDeltaCmd(delta))
        self.tick(at=self.now + 0.25)

    def open_playlists(self, *, at: float) -> SpotifyPlaylists:
        self.execute(SpotifyOpenPlaylistsCmd(), at=at)
        return self.playlists


@pytest.fixture
def db(tmp_path: Path) -> Iterator[PiDatabase]:
    database = PiDatabase(tmp_path / "gizmo.db")
    database.migrate()
    yield database
    database.close()


@pytest.fixture
def harness(db: PiDatabase) -> PlayerHarness:
    return PlayerHarness(db)


def idle_devices_client() -> MockSpotifyClient:
    return MockSpotifyClient.for_scenario(SpotifyMockScenario.IDLE_DEVICES)


def test_player_without_account_only_offers_login(harness: PlayerHarness) -> None:
    assert harness.state.status == SpotifyStatus.CONNECTING
    harness.tick(at=0.0)
    assert harness.state.status == SpotifyStatus.UNLINKED

    harness.execute(SpotifyPlayPauseCmd())
    assert harness.state.status == SpotifyStatus.UNLINKED
    harness.execute(SpotifyRequestLoginCmd())
    assert harness.login_requests == 1


def test_losing_the_account_clears_what_belonged_to_it(harness: PlayerHarness) -> None:
    harness.use(MockSpotifyClient())
    harness.open_playlists(at=1.0)
    harness.execute(SpotifyPlayPlaylistCmd(COZY_PLAYLIST))
    assert harness.devices.items and harness.playlists.items

    harness.player.set_client(None)
    assert harness.state == SpotifyState(
        SpotifyStatus.UNLINKED, mood=Mood.FOCUS, temperature_c=21.0
    )
    assert (harness.devices.items, harness.playlists.items) == ((), ())


def test_transport_and_debounced_volume(harness: PlayerHarness) -> None:
    harness.use(MockSpotifyClient(initial_volume=50))
    harness.execute(SpotifyPlayPlaylistCmd(COZY_PLAYLIST))
    assert (harness.state.status, harness.state.device_name) == (
        SpotifyStatus.PLAYING,
        "Desktop PC",
    )
    first_track = harness.state.track_name
    harness.execute(SpotifyNextCmd())
    assert harness.state.track_name != first_track
    harness.execute(SpotifyPreviousCmd())
    assert harness.state.track_name == first_track

    # Quick encoder turns are collected into one change
    harness.execute(SpotifyVolumeDeltaCmd(1), at=2.0)
    harness.execute(SpotifyVolumeDeltaCmd(2), at=2.05)
    harness.tick(at=2.15)
    assert harness.state.volume_percent == 50
    harness.tick(at=2.26)
    assert harness.state.volume_percent == 65

    harness.execute(SpotifyPlayPauseCmd())
    assert harness.state.status == SpotifyStatus.PAUSED


def test_listening_teaches_gizmo_separately_for_each_account(
    harness: PlayerHarness, db: PiDatabase
) -> None:
    client = MockSpotifyClient()
    harness.use(client)
    chosen = "spotify:playlist:mock-upbeat-2"
    harness.execute(SpotifyPlayPlaylistCmd(chosen), at=1.0)
    harness.poll(at=29.0)
    with db.session() as session:
        assert list_spotify_plays(session, user_id="mock") == ()
    harness.poll(at=32.0)
    with db.session() as session:
        (play,) = list_spotify_plays(session, user_id="mock")
    assert (play.playlist_uri, play.playlist_name) == (chosen, "Morning Groove & Funk")
    assert play.environment == climate().environment
    assert [p.uri for p in harness.open_playlists(at=33.0).learned] == [chosen]

    harness.use(MockSpotifyClient(user_id="other"))
    assert harness.open_playlists(at=34.0).learned == ()
    harness.use(client)
    assert [p.uri for p in harness.open_playlists(at=35.0).learned] == [chosen]


def test_play_is_learned_once_the_climate_is_known(harness: PlayerHarness, db: PiDatabase) -> None:
    client = MockSpotifyClient()
    client.play("mock-pc", COZY_PLAYLIST)

    def learned() -> int:
        with db.session() as session:
            return len(list_spotify_plays(session, user_id="mock"))

    harness.use(client, mood=None)
    harness.poll(at=31.0)
    harness.poll(at=40.0)
    assert learned() == 0
    harness.player.set_climate(climate())
    harness.poll(at=45.0)
    harness.poll(at=50.0)
    assert learned() == 1


def test_playback_waits_for_the_chosen_device(harness: PlayerHarness) -> None:
    harness.use(idle_devices_client())
    harness.execute(SpotifyPlayPlaylistCmd(COZY_PLAYLIST))
    assert harness.state.status == SpotifyStatus.CHOOSE_DEVICE
    assert len(harness.devices.items) == 2

    harness.execute(SpotifySelectDeviceCmd("mock-phone"))
    assert (harness.state.status, harness.state.device_name) == (SpotifyStatus.PLAYING, "Phone")


def test_cancelled_playback_is_forgotten(harness: PlayerHarness) -> None:
    client = idle_devices_client()
    harness.use(client)
    harness.execute(SpotifyPlayPlaylistCmd(COZY_PLAYLIST))
    harness.execute(SpotifyCancelPendingCmd())
    assert harness.state.status == SpotifyStatus.IDLE
    harness.execute(SpotifySelectDeviceCmd("mock-phone"))
    assert harness.state.status == SpotifyStatus.IDLE
    assert client.get_playback() is None


def test_playback_started_elsewhere_replaces_the_waiting_one(harness: PlayerHarness) -> None:
    client = idle_devices_client()
    harness.use(client)
    harness.execute(SpotifyPlayPlaylistCmd(COZY_PLAYLIST))
    client.play("mock-phone", "spotify:playlist:mock-night-1")
    harness.poll(at=5.0)
    assert harness.state.status == SpotifyStatus.PLAYING

    harness.execute(SpotifySelectDeviceCmd("mock-pc"))
    playback = client.get_playback()
    assert playback is not None
    assert (playback.device_name, playback.playlist_uri) == (
        "Desktop PC",
        "spotify:playlist:mock-night-1",
    )


def test_spotify_started_on_the_pc_plays_what_was_waiting(harness: PlayerHarness) -> None:
    client = MockSpotifyClient(devices=())
    harness.use(client)
    harness.execute(SpotifyPlayPlaylistCmd(COZY_PLAYLIST), at=1.0)
    assert harness.state.status == SpotifyStatus.NO_DEVICES

    harness.execute(SpotifyLaunchOnPcCmd(), at=2.0)
    assert harness.launched == 1
    harness.tick(at=2.6)
    assert harness.state.status == SpotifyStatus.NO_DEVICES
    client.launch_on_pc()
    harness.tick(at=3.2)
    assert (harness.state.status, harness.state.device_name) == (
        SpotifyStatus.PLAYING,
        "Desktop PC",
    )


def test_spotify_that_does_not_start_is_not_looked_for_forever(harness: PlayerHarness) -> None:
    harness.use(MockSpotifyClient(devices=()))
    harness.player.set_active(True)
    harness.execute(SpotifyLaunchOnPcCmd(), at=1.0)
    for step in range(20):
        harness.tick(at=1.0 + step * 0.5)
    polled_at = 1.0 + LAUNCH_WAIT_S + 4.0
    harness.poll(at=polled_at)
    reads = harness.player._devices_read_at
    harness.tick(at=polled_at + ACTIVE_POLL_INTERVAL_S - 0.1)
    assert harness.player._devices_read_at == reads


def test_launching_needs_the_pc(harness: PlayerHarness) -> None:
    harness.has_pc = False
    harness.use(MockSpotifyClient(devices=()))
    harness.execute(SpotifyLaunchOnPcCmd())
    assert harness.feedback == [PC_OFFLINE_FEEDBACK]


def test_polling_is_frequent_only_while_the_app_is_open(harness: PlayerHarness) -> None:
    client = MockSpotifyClient()
    harness.use(client)
    client.play("mock-pc", COZY_PLAYLIST)
    harness.tick(at=BACKGROUND_POLL_INTERVAL_S - 0.1)
    assert harness.state.status == SpotifyStatus.IDLE
    harness.player.set_active(True)
    harness.tick(at=BACKGROUND_POLL_INTERVAL_S - 0.05)
    assert harness.state.status == SpotifyStatus.PLAYING

    client.pause()
    harness.tick(at=BACKGROUND_POLL_INTERVAL_S + ACTIVE_POLL_INTERVAL_S)
    assert harness.state.status == SpotifyStatus.PAUSED


def test_lack_of_internet_replaces_the_player_until_it_is_back(harness: PlayerHarness) -> None:
    client = MockSpotifyClient()
    harness.use(client)
    client.is_reachable = False
    harness.poll(at=1.0)
    assert harness.state.status == SpotifyStatus.IDLE  # one lost request is not a problem yet
    harness.poll(at=2.0)
    assert harness.state.status == SpotifyStatus.OFFLINE

    harness.execute(SpotifyNextCmd())
    assert harness.feedback == [OFFLINE_FEEDBACK]
    client.is_reachable = True
    harness.poll(at=3.0)
    assert harness.state.status == SpotifyStatus.IDLE


def test_lack_of_internet_is_shown_at_once_after_start(harness: PlayerHarness) -> None:
    harness.use(MockSpotifyClient(is_reachable=False))
    assert harness.state.status == SpotifyStatus.OFFLINE


class SearchClient(MockSpotifyClient):
    """Counts searches, which can be made to fail."""

    def __init__(self) -> None:
        super().__init__()
        self.searches = 0
        self.fails = False

    def search_playlists(self, query: str, limit: int = 10) -> tuple[SpotifyPlaylist, ...]:
        self.searches += 1
        if self.fails:
            raise SpotifyClientError("Spotify is down", status_code=503)
        return super().search_playlists(query, limit)


def test_playlists_are_replaced_only_when_opened_after_a_break(harness: PlayerHarness) -> None:
    client = SearchClient()
    harness.use(client)
    first = harness.open_playlists(at=10.0)
    assert first.discovered and not first.loading

    # Neither a quick return nor polling changes what the user saw
    almost = 10.0 + PLAYLISTS_MAX_AGE_S - 1.0
    harness.poll(at=almost)
    assert harness.open_playlists(at=almost) == first
    assert client.searches == 1

    # Time passes from the last replacement, not from the last visit
    assert harness.open_playlists(at=10.0 + PLAYLISTS_MAX_AGE_S) != first
    assert client.searches == 2


def test_user_can_ask_for_other_playlists_before_the_break_is_over(
    harness: PlayerHarness,
) -> None:
    client = SearchClient()
    harness.use(client)
    first = harness.open_playlists(at=10.0)
    harness.execute(SpotifyRefreshPlaylistsCmd(), at=20.0)
    refreshed = harness.playlists
    assert refreshed != first and not refreshed.loading

    # The break is counted anew
    almost = 20.0 + PLAYLISTS_MAX_AGE_S - 1.0
    assert harness.open_playlists(at=almost) == refreshed
    assert client.searches == 2


def test_playlists_follow_the_mood_when_opened(harness: PlayerHarness) -> None:
    harness.use(MockSpotifyClient())
    focus = harness.open_playlists(at=10.0)
    harness.player.set_climate(climate(Mood.COZY))
    assert harness.playlists == focus
    assert harness.open_playlists(at=20.0).mood == Mood.COZY


def test_searching_for_playlists_is_announced(harness: PlayerHarness) -> None:
    harness.use(MockSpotifyClient())
    harness.all_playlists.clear()
    found = harness.open_playlists(at=10.0)
    assert harness.all_playlists == [SpotifyPlaylists(mood=Mood.FOCUS, loading=True), found]


def test_failed_search_brings_back_previous_playlists(harness: PlayerHarness) -> None:
    client = SearchClient()
    harness.use(client)
    before = harness.open_playlists(at=10.0)
    later = 10.0 + PLAYLISTS_MAX_AGE_S
    client.fails = True
    assert harness.open_playlists(at=later) == before
    assert harness.feedback == [COMMAND_FAILED_FEEDBACK]

    # The next visit tries again without waiting
    client.fails = False
    assert harness.open_playlists(at=later + 1.0) != before


def test_every_volume_change_is_answered_with_state(db: PiDatabase) -> None:
    class FixedVolumeClient(MockSpotifyClient):
        def set_volume(self, volume_percent: int, device_id: str | None = None) -> None:
            raise SpotifyClientError("Device does not support volume", status_code=403)

    def volumes_after_turns(client: MockSpotifyClient, *deltas: int) -> list[int | None]:
        client.play("mock-pc")
        harness = PlayerHarness(db)
        harness.use(client)
        harness.states.clear()
        harness.turn_volume(*deltas)
        feedback.extend(harness.feedback)
        return [state.volume_percent for state in harness.states]

    feedback: list[FeedbackPayload] = []
    assert volumes_after_turns(MockSpotifyClient(initial_volume=50), 1)[-1] == 55
    # Nothing changes here, but the screen still has to drop its preview
    assert volumes_after_turns(MockSpotifyClient(initial_volume=100), 1) == [100]
    assert volumes_after_turns(MockSpotifyClient(initial_volume=50), 1, -1) == [50]
    assert feedback == []

    assert volumes_after_turns(FixedVolumeClient(initial_volume=50), 1) == [50]
    assert feedback == [COMMAND_FAILED_FEEDBACK]


def test_every_playback_command_is_answered_with_state(harness: PlayerHarness) -> None:
    class UnreachableDeviceClient(MockSpotifyClient):
        def play(self, device_id: str, context_uri: str | None = None) -> None:
            raise SpotifyClientError("Device not found", status_code=404)

    harness.use(UnreachableDeviceClient.for_scenario(SpotifyMockScenario.IDLE_DEVICES))

    def answer(command: SpotifyCommand) -> SpotifyStatus:
        harness.states.clear()
        harness.execute(command)
        assert harness.states
        return harness.state.status

    assert answer(SpotifyPlayPauseCmd()) == SpotifyStatus.CHOOSE_DEVICE
    assert answer(SpotifyPlayPauseCmd()) == SpotifyStatus.CHOOSE_DEVICE
    # A failed choice ends the waiting instead of leaving the user on the device list
    assert answer(SpotifySelectDeviceCmd("mock-phone")) == SpotifyStatus.IDLE
    assert answer(SpotifyCancelPendingCmd()) == SpotifyStatus.IDLE


class SlowlyReportingClient(MockSpotifyClient):
    """Like Spotify, keeps reporting the previous state for a moment after a command."""

    def __init__(self) -> None:
        super().__init__(initial_volume=50)
        self.play("mock-pc", COZY_PLAYLIST)
        self.device_reads = 0
        self.playback_reads = 0
        self._reported = super().get_playback()

    def catch_up(self) -> None:
        self._reported = super().get_playback()

    def get_playback(self) -> SpotifyPlayback | None:
        self.playback_reads += 1
        return self._reported

    def get_devices(self) -> tuple[SpotifyDevice, ...]:
        self.device_reads += 1
        return super().get_devices()

    def real_volume(self) -> int | None:
        playback = super().get_playback()
        return playback.volume_percent if playback is not None else None


def test_commands_are_visible_before_spotify_reports_them(harness: PlayerHarness) -> None:
    client = SlowlyReportingClient()
    harness.use(client)

    # Every turn starts from the volume set before, not from the outdated report
    for _ in range(3):
        harness.turn_volume(1)
    assert (client.real_volume(), harness.state.volume_percent) == (65, 65)

    harness.execute(SpotifyPlayPauseCmd(), at=2.0)
    assert harness.state.status == SpotifyStatus.PAUSED
    harness.execute(SpotifyPlayPauseCmd(), at=2.2)
    assert harness.state.status == SpotifyStatus.PLAYING

    # If Spotify never confirms a change, its own report wins in the end
    harness.execute(SpotifyPlayPauseCmd(), at=3.0)
    for check in range(1, CONFIRMATION_CHECKS):
        harness.tick(at=3.0 + check * CONFIRMATION_INTERVAL_S)
        assert (harness.state.status, harness.state.volume_percent) == (SpotifyStatus.PAUSED, 65)
    harness.tick(at=3.0 + CONFIRMATION_CHECKS * CONFIRMATION_INTERVAL_S)
    assert (harness.state.status, harness.state.volume_percent) == (SpotifyStatus.PLAYING, 50)


def test_command_is_checked_until_spotify_reports_its_result(harness: PlayerHarness) -> None:
    client = SlowlyReportingClient()
    harness.use(client)
    harness.player.set_active(True)
    first_track = harness.state.track_name
    harness.execute(SpotifyNextCmd(), at=1.0)
    harness.tick(at=2.0)
    assert harness.state.track_name == first_track
    client.catch_up()
    harness.tick(at=2.5)
    assert harness.state.track_name == first_track
    harness.tick(at=3.0)
    assert harness.state.track_name != first_track

    # Once confirmed, polling goes back to its usual pace
    reads = client.playback_reads
    harness.tick(at=3.0 + CONFIRMATION_INTERVAL_S)
    assert client.playback_reads == reads
    harness.tick(at=3.0 + ACTIVE_POLL_INTERVAL_S)
    assert client.playback_reads == reads + 1


def test_devices_are_read_less_often_than_playback(harness: PlayerHarness) -> None:
    client = SlowlyReportingClient()
    harness.use(client)
    for now in (2.5, 5.0, 7.5):
        harness.poll(at=now)
    assert client.device_reads == 1
    harness.poll(at=10.0)
    assert client.device_reads == 2

    # Music moved to another device, so the known list is outdated
    client.transfer_playback("mock-phone", play=True)
    client.catch_up()
    harness.poll(at=11.0)
    assert client.device_reads == 3
    assert harness.devices.items[1].is_active


def test_missing_premium_is_explained(harness: PlayerHarness) -> None:
    class FreeAccountClient(MockSpotifyClient):
        def next_track(self, device_id: str | None = None) -> None:
            raise SpotifyPremiumRequiredError("Premium required", status_code=403)

    harness.use(FreeAccountClient())
    harness.execute(SpotifyNextCmd())
    assert harness.feedback == [PREMIUM_REQUIRED_FEEDBACK]


def test_unexpected_error_in_command_is_reported(harness: PlayerHarness) -> None:
    class BrokenClient(MockSpotifyClient):
        def next_track(self, device_id: str | None = None) -> None:
            raise ValueError("unexpected")

    harness.use(BrokenClient())
    with pytest.raises(ValueError, match="unexpected"):
        harness.execute(SpotifyNextCmd())
    assert harness.feedback == [COMMAND_FAILED_FEEDBACK]
