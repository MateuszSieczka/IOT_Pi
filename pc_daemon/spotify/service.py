import logging
import os
import queue
import sys
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from typing import Any, Final, TypeAlias

from pc_daemon.spotify.client import (
    SpotifyClient,
    SpotifyClientError,
    SpotifyPlayback,
    SpotifyPremiumRequiredError,
    SpotifyUser,
)
from pc_daemon.spotify.expected_playback import ExpectedPlayback
from pc_daemon.spotify.recommender import (
    DiscoveryCache,
    PlaybackHistoryTracker,
    PlaylistRecommender,
)
from pc_daemon.storage import Database, list_spotify_play_history, record_spotify_play
from shared.mqtt_client import MqttPublisher, MqttRoute
from shared.mqtt_topics import PcOwner, PcTopics, PiTopics
from shared.protocol import (
    SPOTIFY_VOLUME_STEP_PCT,
    AppMode,
    EnvironmentPayload,
    FeedbackPayload,
    SpotifyCancelPendingCmd,
    SpotifyCommand,
    SpotifyDeviceItem,
    SpotifyDevicesPayload,
    SpotifyMood,
    SpotifyNextCmd,
    SpotifyOpenPcAppCmd,
    SpotifyPlaylistItem,
    SpotifyPlaylistsPayload,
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

logger = logging.getLogger(__name__)

ACTIVE_POLL_INTERVAL_S: Final[float] = 2.5
BACKGROUND_POLL_INTERVAL_S: Final[float] = 15.0
# Spotify needs a moment to report the result of a command, e.g. the next track.
RECHECK_DELAY_S: Final[float] = 1.0
# The playback state already names the active device, so the full list is read less often.
DEVICES_MAX_AGE_S: Final[float] = 10.0
VOLUME_DEBOUNCE_S: Final[float] = 0.20
OPEN_PC_WAIT_S: Final[float] = 6.0
OPEN_PC_POLL_STEP_S: Final[float] = 0.5
WORKER_TICK_S: Final[float] = 0.1
COMMAND_FAILED_FEEDBACK: Final[FeedbackPayload] = FeedbackPayload(text="Spotify error", ok=False)
PREMIUM_REQUIRED_FEEDBACK: Final[FeedbackPayload] = FeedbackPayload(text="Needs Premium", ok=False)


@dataclass(frozen=True, slots=True)
class _PendingPlayAction:
    context_uri: str | None = None


@dataclass(frozen=True, slots=True)
class SpotifyContext:
    """Daemon state that SpotifyService reacts to, supplied by the application."""

    mqtt_connected: bool = False
    pi_online: bool = False
    pi_mode: AppMode = AppMode.APP
    profile_id: int | None = None
    environment: EnvironmentPayload | None = None
    mood: SpotifyMood | None = None


@dataclass(frozen=True, slots=True)
class _CommandEvent:
    command: SpotifyCommand


@dataclass(frozen=True, slots=True)
class _ContextEvent:
    context: SpotifyContext


@dataclass(frozen=True, slots=True)
class _SetClientEvent:
    client: SpotifyClient | None


@dataclass(frozen=True, slots=True)
class _StopEvent:
    pass


_ServiceEvent: TypeAlias = _CommandEvent | _ContextEvent | _SetClientEvent | _StopEvent
StateListener: TypeAlias = Callable[[SpotifyStatePayload], None]


def _default_launch_spotify_pc() -> bool:
    if sys.platform != "win32":
        return False
    try:
        os.startfile("spotify:")
        return True
    except OSError:
        logger.warning("Failed to launch Spotify desktop URI handler")
        return False


class SpotifyService:
    """Single-thread orchestrator bridging SpotifyClient, SQLite learning, and MQTT topics."""

    def __init__(
        self,
        *,
        database: Database,
        publisher: MqttPublisher[PcOwner],
        client: SpotifyClient | None = None,
        on_feedback: Callable[[FeedbackPayload], None] | None = None,
        on_state_change: StateListener | None = None,
        on_login_request: Callable[[], None] | None = None,
        launch_pc_app: Callable[[], bool] | None = None,
        discovery_cache: DiscoveryCache | None = None,
        recommender: PlaylistRecommender | None = None,
        history_tracker: PlaybackHistoryTracker | None = None,
        active_poll_interval_s: float = ACTIVE_POLL_INTERVAL_S,
        background_poll_interval_s: float = BACKGROUND_POLL_INTERVAL_S,
        volume_debounce_s: float = VOLUME_DEBOUNCE_S,
        open_pc_wait_s: float = OPEN_PC_WAIT_S,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._client = client
        self._database = database
        self._publisher = publisher
        self._on_feedback = on_feedback
        self._on_state_change = on_state_change
        self._on_login_request = on_login_request
        self._launch_pc_app = launch_pc_app
        self._discovery_cache = discovery_cache or DiscoveryCache(clock=clock)
        self._recommender = recommender or PlaylistRecommender()
        self._tracker = history_tracker or PlaybackHistoryTracker(clock=clock)
        self._active_poll_interval_s = active_poll_interval_s
        self._background_poll_interval_s = background_poll_interval_s
        self._volume_debounce_s = volume_debounce_s
        self._open_pc_wait_s = open_pc_wait_s
        self._clock = clock
        self._sleep = sleep

        self._context = SpotifyContext()
        self._pending_action: _PendingPlayAction | None = None
        self._pending_volume_delta: int = 0
        self._volume_flush_at: float | None = None
        self._rotation_step: int = 0
        self._last_poll_at: float = -1e9
        self._recheck_at: float | None = None
        self._devices_read_at: float = -1e9
        self._expected = ExpectedPlayback()
        self._user: SpotifyUser | None = None
        # None means "not fetched yet", as opposed to an account without any playlists.
        self._user_playlists_cache: tuple[SpotifyPlaylistItem, ...] | None = None

        self._state = SpotifyStatePayload()
        self._playlists = SpotifyPlaylistsPayload()
        self._devices = SpotifyDevicesPayload()
        self._published_state: SpotifyStatePayload | None = None
        self._published_playlists: SpotifyPlaylistsPayload | None = None
        self._published_devices: SpotifyDevicesPayload | None = None
        self._snapshot_lock = threading.Lock()

        self._queue: queue.Queue[_ServiceEvent] = queue.Queue()
        self._thread: threading.Thread | None = None

    def routes(self) -> tuple[MqttRoute[Any], ...]:
        """Return inbound MQTT routes handled by this service."""
        return (MqttRoute(PiTopics.SPOTIFY_CMD, self.post_command),)

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="gizmo-spotify", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._queue.put(_StopEvent())
        if self._thread is not None:
            self._thread.join(timeout=3.0)

    def post_command(self, cmd: SpotifyCommand) -> None:
        self._queue.put(_CommandEvent(cmd))

    def update_context(self, context: SpotifyContext) -> None:
        self._queue.put(_ContextEvent(context))

    def set_client(self, client: SpotifyClient | None) -> None:
        self._queue.put(_SetClientEvent(client))

    def get_state(self) -> SpotifyStatePayload:
        with self._snapshot_lock:
            return self._state

    def get_playlists(self) -> SpotifyPlaylistsPayload:
        with self._snapshot_lock:
            return self._playlists

    def get_devices(self) -> SpotifyDevicesPayload:
        with self._snapshot_lock:
            return self._devices

    def get_user(self) -> SpotifyUser | None:
        with self._snapshot_lock:
            return self._user

    def handle_event(self, event: _ServiceEvent, *, now: float | None = None) -> None:
        """Process one service event synchronously (used by worker thread and tests)."""
        ts = self._clock() if now is None else now
        match event:
            case _CommandEvent(command=cmd):
                self.execute_command(cmd, now=ts)
            case _ContextEvent(context=ctx):
                self._apply_context(ctx, now=ts)
            case _SetClientEvent(client=client):
                self._client = client
                self._pending_action = None
                self._pending_volume_delta = 0
                self._volume_flush_at = None
                self._expected.clear()
                self._devices_read_at = -1e9
                self._tracker.reset()
                self._discovery_cache.invalidate()
                self._forget_account()
                self.poll_once(now=ts, refresh_playlists=True, force_publish=True)

    def tick(self, *, now: float | None = None) -> None:
        """Flush debounced volume changes and run scheduled polling when due."""
        ts = self._clock() if now is None else now
        if self._volume_flush_at is not None and ts >= self._volume_flush_at:
            self._flush_volume(now=ts)

        if self._recheck_at is not None and ts >= self._recheck_at:
            self.poll_once(now=ts)

        interval = (
            self._active_poll_interval_s
            if self._context.pi_mode == AppMode.SPOTIFY
            else self._background_poll_interval_s
        )
        if (ts - self._last_poll_at) >= interval:
            self.poll_once(now=ts)

    def execute_command(self, cmd: SpotifyCommand, *, now: float | None = None) -> None:
        """Execute a single SpotifyCommand from RPi or Web UI."""
        ts = self._clock() if now is None else now
        if isinstance(cmd, SpotifyRequestLoginCmd):
            self._handle_request_login()
            return

        client = self._active_client()
        if client is None:
            self._set_unlinked_state()
            self._emit_feedback(FeedbackPayload(text="Spotify unlinked", ok=False))
            return

        if isinstance(cmd, SpotifyVolumeDeltaCmd):
            self._pending_volume_delta += cmd.delta
            self._volume_flush_at = ts + self._volume_debounce_s
            return

        # The Pi needs an answer to every command, even when the state stays the same.
        self._published_state = None
        try:
            match cmd:
                case SpotifyPlayPauseCmd():
                    self._handle_play_pause(client, now=ts)
                case SpotifyNextCmd():
                    self._handle_skip(client, forward=True, now=ts)
                case SpotifyPreviousCmd():
                    self._handle_skip(client, forward=False, now=ts)
                case SpotifyPlayPlaylistCmd(playlist_uri=uri):
                    self._play_or_choose_device(client, context_uri=uri, now=ts)
                case SpotifySelectDeviceCmd(device_id=device_id):
                    self._handle_select_device(client, device_id, now=ts)
                case SpotifyCancelPendingCmd():
                    self._pending_action = None
                    self.poll_once(now=ts)
                case SpotifyOpenPcAppCmd():
                    self._handle_open_pc_app(client, now=ts)
                case SpotifyRefreshCmd():
                    self._discovery_cache.invalidate()
                    self._rotation_step += 1
                    self._user_playlists_cache = None
                    self.poll_once(now=ts, refresh_playlists=True, force_publish=True)
        except SpotifyClientError as exc:
            logger.warning("Spotify command %s failed: %s", cmd.action.value, exc)
            self._report_failure(exc)
            self.poll_once(now=ts)
        if self._published_state is None:
            self._update_state(self._state)

    def poll_once(
        self,
        *,
        now: float | None = None,
        refresh_playlists: bool = False,
        force_publish: bool = False,
    ) -> None:
        """Poll Spotify playback/devices, record >30s listening habits, and publish MQTT diffs."""
        ts = self._clock() if now is None else now
        self._last_poll_at = ts
        self._recheck_at = None

        client = self._active_client()
        if client is None:
            self._tracker.reset()
            self._set_unlinked_state(force_publish=force_publish)
            return

        try:
            playback = self._read_playback(client, now=ts)
            devices = self._read_devices(client, playback, now=ts)
        except SpotifyClientError as exc:
            logger.warning("Spotify poll failed: %s", exc)
            return

        if any(d.is_active for d in devices):
            # The user already started playback elsewhere, so the postponed request is obsolete.
            self._pending_action = None

        recorded = self._track_listening_history(client, playback, now=ts)
        self._update_devices(SpotifyDevicesPayload(items=devices), force_publish=force_publish)
        self._update_state(
            self._build_state_payload(playback, devices),
            force_publish=force_publish,
        )

        should_refresh_lists = (
            refresh_playlists
            or recorded
            or self._playlists.mood != self._context.mood
            or self._user_playlists_cache is None
        )
        if should_refresh_lists:
            self._refresh_playlists(force_publish=force_publish)

    def _read_playback(self, client: SpotifyClient, *, now: float) -> SpotifyPlayback | None:
        playback = client.get_playback()
        return self._expected.correct(playback, now=now) if playback is not None else None

    def _read_devices(
        self, client: SpotifyClient, playback: SpotifyPlayback | None, *, now: float
    ) -> tuple[SpotifyDeviceItem, ...]:
        known_active = next((d.id for d in self._devices.items if d.is_active), None)
        still_valid = (
            playback is not None
            and playback.device_id is not None
            and playback.device_id == known_active
            and now - self._devices_read_at < DEVICES_MAX_AGE_S
        )
        return self._devices.items if still_valid else self._fetch_devices(client, now=now)

    def _fetch_devices(
        self, client: SpotifyClient, *, now: float
    ) -> tuple[SpotifyDeviceItem, ...]:
        devices = client.get_devices()
        self._devices_read_at = now
        return devices

    def _poll_after_command(self, *, now: float) -> None:
        self.poll_once(now=now)
        self._recheck_at = now + RECHECK_DELAY_S

    def _run(self) -> None:
        self._run_guarded(partial(self.poll_once, refresh_playlists=True, force_publish=True))
        while True:
            try:
                event = self._queue.get(timeout=WORKER_TICK_S)
            except queue.Empty:
                self._run_guarded(self.tick)
                continue
            if isinstance(event, _StopEvent):
                return
            handled = self._run_guarded(partial(self.handle_event, event))
            if not handled and isinstance(event, _CommandEvent):
                self._emit_feedback(COMMAND_FAILED_FEEDBACK)
            self._run_guarded(self.tick)

    def _run_guarded(self, step: Callable[[], None]) -> bool:
        """Run one worker step; an unexpected error is logged instead of ending the thread."""
        try:
            step()
        except Exception:
            logger.exception("Unexpected error in Spotify worker")
            return False
        return True

    def _apply_context(self, ctx: SpotifyContext, *, now: float) -> None:
        prev = self._context
        self._context = ctx

        link_restored = (ctx.mqtt_connected and not prev.mqtt_connected) or (
            ctx.pi_online and not prev.pi_online
        )
        entered_spotify = ctx.pi_mode == AppMode.SPOTIFY and prev.pi_mode != AppMode.SPOTIFY
        mood_changed = ctx.mood != prev.mood
        profile_changed = ctx.profile_id != prev.profile_id
        temp_changed = (
            ctx.environment.temperature_c if ctx.environment else None
        ) != (prev.environment.temperature_c if prev.environment else None)

        if link_restored:
            self._published_state = None
            self._published_playlists = None
            self._published_devices = None
            self._publish_all()

        if entered_spotify:
            self.poll_once(now=now, refresh_playlists=mood_changed or not self._playlists.items)
            return

        if mood_changed or profile_changed:
            self._refresh_playlists()

        if mood_changed or temp_changed:
            self._update_state(
                self._state.model_copy(
                    update={
                        "mood": ctx.mood,
                        "temperature_c": ctx.environment.temperature_c
                        if ctx.environment is not None
                        else None,
                    }
                )
            )

    def _active_client(self) -> SpotifyClient | None:
        if self._client is None or not self._client.is_authenticated():
            return None
        return self._client

    def _handle_request_login(self) -> None:
        if self._on_login_request is not None:
            self._on_login_request()
            return
        self._emit_feedback(FeedbackPayload(text="Link in Web UI", ok=False))

    def _handle_play_pause(self, client: SpotifyClient, *, now: float) -> None:
        playback = self._read_playback(client, now=now)
        if playback is not None and playback.is_playing:
            client.pause(playback.device_id)
            self._expected.expect(now=now, is_playing=False)
            self._poll_after_command(now=now)
            return
        self._play_or_choose_device(client, context_uri=None, now=now)

    def _handle_skip(self, client: SpotifyClient, *, forward: bool, now: float) -> None:
        devices = self._fetch_devices(client, now=now)
        active = next((d for d in devices if d.is_active), None)
        if active is None:
            self._emit_feedback(FeedbackPayload(text="No active dev", ok=False))
            return
        if forward:
            client.next_track(active.id)
        else:
            client.previous_track(active.id)
        self._poll_after_command(now=now)

    def _flush_volume(self, *, now: float) -> None:
        delta = self._pending_volume_delta
        self._pending_volume_delta = 0
        self._volume_flush_at = None
        client = self._active_client()
        if client is None:
            return

        if delta != 0:
            try:
                self._change_volume(client, delta, now=now)
            except SpotifyClientError as exc:
                logger.warning("Spotify volume update failed: %s", exc)
                self._report_failure(exc)

        # The Pi previews the new volume until a state message arrives, so always send one.
        self._published_state = None
        self._poll_after_command(now=now)

    def _change_volume(self, client: SpotifyClient, delta: int, *, now: float) -> None:
        playback = self._read_playback(client, now=now)
        base_vol = (
            playback.volume_percent
            if playback is not None and playback.volume_percent is not None
            else (self._state.volume_percent if self._state.volume_percent is not None else 50)
        )
        device_id = playback.device_id if playback is not None else None
        target = max(0, min(100, base_vol + delta * SPOTIFY_VOLUME_STEP_PCT))
        client.set_volume(target, device_id)
        self._expected.expect(now=now, volume_percent=target)

    def _play_or_choose_device(
        self, client: SpotifyClient, *, context_uri: str | None, now: float
    ) -> None:
        devices = self._fetch_devices(client, now=now)
        self._update_devices(SpotifyDevicesPayload(items=devices))

        active = next((d for d in devices if d.is_active), None)
        if active is not None:
            self._pending_action = None
            self._start_playback(client, active.id, context_uri, now=now)
            return

        self._pending_action = _PendingPlayAction(context_uri=context_uri)
        status = SpotifyStatus.CHOOSE_DEVICE if devices else SpotifyStatus.NO_DEVICES
        self._update_state(self._state.model_copy(update={"status": status}))

    def _handle_select_device(
        self, client: SpotifyClient, device_id: str, *, now: float
    ) -> None:
        pending = self._pending_action
        self._pending_action = None
        if pending is not None:
            self._start_playback(client, device_id, pending.context_uri, now=now)
            return
        client.transfer_playback(device_id, play=(self._state.status == SpotifyStatus.PLAYING))
        self._poll_after_command(now=now)

    def _start_playback(
        self, client: SpotifyClient, device_id: str, context_uri: str | None, *, now: float
    ) -> None:
        client.play(device_id, context_uri=context_uri)
        self._expected.expect(now=now, is_playing=True)
        self._poll_after_command(now=now)

    def _handle_open_pc_app(self, client: SpotifyClient, *, now: float) -> None:
        launcher = self._launch_pc_app or _default_launch_spotify_pc
        if not launcher():
            self._emit_feedback(FeedbackPayload(text="Open Spotify", ok=False))
            return

        deadline = self._clock() + self._open_pc_wait_s
        devices = self._fetch_devices(client, now=now)
        while not devices and self._clock() < deadline:
            self._sleep(OPEN_PC_POLL_STEP_S)
            devices = self._fetch_devices(client, now=now)

        self._update_devices(SpotifyDevicesPayload(items=devices))
        if devices and self._pending_action is not None:
            target = next((d for d in devices if d.is_active), devices[0])
            pending = self._pending_action
            self._pending_action = None
            self._start_playback(client, target.id, pending.context_uri, now=now)
        else:
            self.poll_once(now=now)

    def _set_user(self, user: SpotifyUser | None) -> None:
        with self._snapshot_lock:
            self._user = user

    def _forget_account(self) -> None:
        self._set_user(None)
        self._user_playlists_cache = None

    def _resolve_user(self, client: SpotifyClient) -> SpotifyUser:
        user = self._user
        if user is None:
            user = client.get_user()
            self._set_user(user)
        return user

    def _track_listening_history(
        self, client: SpotifyClient, playback: SpotifyPlayback | None, *, now: float
    ) -> bool:
        if playback is None:
            self._tracker.observe(None, is_playing=False, now=now)
            return False

        completed = self._tracker.observe(
            playback.playlist_uri,
            playback.playlist_name,
            is_playing=playback.is_playing,
            now=now,
        )
        if completed is None:
            return False

        env = self._context.environment
        if env is None:
            self._tracker.rearm()
            return False

        try:
            user = self._resolve_user(client)
        except SpotifyClientError as exc:
            logger.warning("Failed to resolve Spotify user: %s", exc)
            self._tracker.rearm()
            return False

        with self._database.transaction() as session:
            record_spotify_play(
                session,
                spotify_user_id=user.id,
                playlist_uri=completed.playlist_uri,
                playlist_name=completed.playlist_name,
                profile_id=self._context.profile_id,
                temperature_c=env.temperature_c,
                pressure_hpa=env.pressure_hpa,
                humidity_pct=env.humidity_pct,
            )
        logger.info("Recorded Spotify play habit (%s): %s", user.id, completed.playlist_name)
        return True

    def _refresh_playlists(self, *, force_publish: bool = False) -> None:
        client = self._active_client()
        mood = self._context.mood
        if client is None:
            return

        try:
            user = self._resolve_user(client)
            user_playlists = self._user_playlists_cache
            if user_playlists is None:
                user_playlists = client.get_user_playlists()
                self._user_playlists_cache = user_playlists
            # Discovery queries are mood-specific, so without sensors only user playlists remain.
            discovered = (
                self._discovery_cache.get_or_fetch(mood, client.search_playlists)
                if mood is not None
                else ()
            )
        except SpotifyClientError as exc:
            logger.warning("Spotify playlist refresh failed: %s", exc)
            return

        with self._database.session() as session:
            history = list_spotify_play_history(session, spotify_user_id=user.id)
        payload = self._recommender.recommend(
            mood=mood,
            environment=self._context.environment,
            history=history,
            discovered_pool=discovered,
            user_playlists=user_playlists,
            profile_id=self._context.profile_id,
            rotation_step=self._rotation_step,
        )
        self._update_playlists(payload, force_publish=force_publish)

    def _build_state_payload(
        self,
        playback: SpotifyPlayback | None,
        devices: tuple[SpotifyDeviceItem, ...],
    ) -> SpotifyStatePayload:
        temp_c = (
            self._context.environment.temperature_c
            if self._context.environment is not None
            else None
        )
        if not devices:
            return SpotifyStatePayload(
                status=SpotifyStatus.NO_DEVICES,
                mood=self._context.mood,
                temperature_c=temp_c,
            )

        if self._pending_action is not None and not any(d.is_active for d in devices):
            return SpotifyStatePayload(
                status=SpotifyStatus.CHOOSE_DEVICE,
                mood=self._context.mood,
                temperature_c=temp_c,
            )

        if playback is None:
            active = next((d for d in devices if d.is_active), None)
            return SpotifyStatePayload(
                status=SpotifyStatus.IDLE,
                device_name=active.name if active is not None else "",
                mood=self._context.mood,
                temperature_c=temp_c,
            )

        return SpotifyStatePayload(
            status=SpotifyStatus.PLAYING if playback.is_playing else SpotifyStatus.PAUSED,
            track_name=playback.track_name,
            artist_name=playback.artist_name,
            volume_percent=playback.volume_percent,
            device_name=playback.device_name,
            mood=self._context.mood,
            temperature_c=temp_c,
        )

    def _set_unlinked_state(self, *, force_publish: bool = False) -> None:
        self._forget_account()
        temp_c = (
            self._context.environment.temperature_c
            if self._context.environment is not None
            else None
        )
        self._update_state(
            SpotifyStatePayload(
                status=SpotifyStatus.UNLINKED,
                mood=self._context.mood,
                temperature_c=temp_c,
            ),
            force_publish=force_publish,
        )
        self._update_playlists(SpotifyPlaylistsPayload(), force_publish=force_publish)
        self._update_devices(SpotifyDevicesPayload(), force_publish=force_publish)

    def _update_state(
        self, payload: SpotifyStatePayload, *, force_publish: bool = False
    ) -> None:
        with self._snapshot_lock:
            self._state = payload
        if force_publish or payload != self._published_state:
            self._published_state = payload
            self._publisher.publish(PcTopics.SPOTIFY_STATE, payload)
            if self._on_state_change is not None:
                self._on_state_change(payload)

    def _update_playlists(
        self, payload: SpotifyPlaylistsPayload, *, force_publish: bool = False
    ) -> None:
        with self._snapshot_lock:
            self._playlists = payload
        if force_publish or payload != self._published_playlists:
            self._published_playlists = payload
            self._publisher.publish(PcTopics.SPOTIFY_PLAYLISTS, payload)

    def _update_devices(
        self, payload: SpotifyDevicesPayload, *, force_publish: bool = False
    ) -> None:
        with self._snapshot_lock:
            self._devices = payload
        if force_publish or payload != self._published_devices:
            self._published_devices = payload
            self._publisher.publish(PcTopics.SPOTIFY_DEVICES, payload)

    def _publish_all(self) -> None:
        self._update_state(self._state, force_publish=True)
        self._update_playlists(self._playlists, force_publish=True)
        self._update_devices(self._devices, force_publish=True)

    def _report_failure(self, error: SpotifyClientError) -> None:
        needs_premium = isinstance(error, SpotifyPremiumRequiredError)
        self._emit_feedback(PREMIUM_REQUIRED_FEEDBACK if needs_premium else COMMAND_FAILED_FEEDBACK)

    def _emit_feedback(self, feedback: FeedbackPayload) -> None:
        if self._on_feedback is not None:
            self._on_feedback(feedback)
