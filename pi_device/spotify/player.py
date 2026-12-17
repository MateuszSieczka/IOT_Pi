import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import Final

from pi_device.climate import Climate
from pi_device.services import SpotifyPlayService
from pi_device.spotify.client import (
    SpotifyClient,
    SpotifyClientError,
    SpotifyPlayback,
    SpotifyPremiumRequiredError,
    SpotifyUnreachableError,
)
from pi_device.spotify.expected_playback import ExpectedPlayback
from pi_device.spotify.listening import ListeningRecorder
from pi_device.spotify.models import (
    VOLUME_STEP_PCT,
    SpotifyCancelPendingCmd,
    SpotifyCommand,
    SpotifyDevices,
    SpotifyLaunchOnPcCmd,
    SpotifyNextCmd,
    SpotifyOpenPlaylistsCmd,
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
from pi_device.spotify.playlist_feed import PlaylistFeed
from shared.protocol import FeedbackPayload

logger = logging.getLogger(__name__)

ACTIVE_POLL_INTERVAL_S: Final[float] = 2.5
BACKGROUND_POLL_INTERVAL_S: Final[float] = 15.0
# Spotify accepts a command without telling when it is carried out, so Gizmo asks until the
# result is visible. After the last check it believes Spotify: the command may have had no effect.
CONFIRMATION_INTERVAL_S: Final[float] = 1.0
CONFIRMATION_CHECKS: Final[int] = 3
# The playback state already names the active device, so the full list is read less often.
DEVICES_MAX_AGE_S: Final[float] = 10.0
VOLUME_DEBOUNCE_S: Final[float] = 0.20
# How long and how often to look for Spotify that is just starting on the PC.
LAUNCH_WAIT_S: Final[float] = 6.0
LAUNCH_POLL_INTERVAL_S: Final[float] = 0.5
# A single lost request does not replace the player with the "No internet" screen.
POLLS_UNTIL_OFFLINE: Final[int] = 2

COMMAND_FAILED_FEEDBACK: Final[FeedbackPayload] = FeedbackPayload(text="Spotify error", ok=False)
PREMIUM_REQUIRED_FEEDBACK: Final[FeedbackPayload] = FeedbackPayload(text="Needs Premium", ok=False)
OFFLINE_FEEDBACK: Final[FeedbackPayload] = FeedbackPayload(text="No internet", ok=False)
NO_DEVICE_FEEDBACK: Final[FeedbackPayload] = FeedbackPayload(text="No active dev", ok=False)
PC_OFFLINE_FEEDBACK: Final[FeedbackPayload] = FeedbackPayload(text="PC offline", ok=False)


@dataclass(frozen=True, slots=True)
class _PendingPlayback:
    """Playback waiting for a device; without a playlist it resumes the previous music."""

    playlist_uri: str | None


@dataclass(slots=True)
class _Session:
    """Work in progress with one account; another account starts with a new session."""

    client: SpotifyClient
    expected: ExpectedPlayback = field(default_factory=ExpectedPlayback)
    next_poll_at: float = 0.0
    checks_left: int = 0
    failed_polls: int = 0
    devices_read_at: float | None = None
    pending: _PendingPlayback | None = None
    launch_until: float | None = None
    volume_turns: int = 0
    volume_due_at: float | None = None


class SpotifyPlayer:
    """Controls music through a SpotifyClient and reports what Gizmo should show.

    It is not thread-safe: everything happens on the Spotify worker thread.
    """

    def __init__(
        self,
        *,
        plays: SpotifyPlayService,
        on_update: Callable[[SpotifyUpdate], None],
        on_feedback: Callable[[FeedbackPayload], None],
        request_login: Callable[[], None],
        launch_on_pc: Callable[[], bool],
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._on_update = on_update
        self._on_feedback = on_feedback
        self._request_login = request_login
        self._launch_on_pc = launch_on_pc
        self._clock = clock
        self._playlists = PlaylistFeed(plays, on_change=on_update)
        self._listening = ListeningRecorder(plays)

        self._session: _Session | None = None
        self._climate: Climate | None = None
        self._is_active = False
        self._state = SpotifyState()
        self._devices = SpotifyDevices()

    def set_client(self, client: SpotifyClient | None) -> None:
        """Start over with another account, or with none."""
        self._session = _Session(client) if client is not None else None
        self._listening.reset()
        self._playlists.clear()
        self._show_devices(SpotifyDevices())
        self._show_status(
            SpotifyStatus.CONNECTING if client is not None else SpotifyStatus.UNLINKED
        )

    def set_climate(self, climate: Climate) -> None:
        self._climate = climate
        self._show(
            replace(
                self._state,
                mood=climate.mood,
                temperature_c=climate.environment.temperature_c,
            )
        )

    def set_active(self, is_active: bool) -> None:
        """Follow the music closely while the user looks at it."""
        self._is_active = is_active
        if is_active and self._session is not None:
            self._session.next_poll_at = 0.0

    def tick(self) -> None:
        """Do what is due: apply collected volume turns and ask Spotify for news."""
        session = self._session
        if session is None:
            self._show_status(SpotifyStatus.UNLINKED)
            return
        now = self._clock()
        if session.volume_due_at is not None and now >= session.volume_due_at:
            self._apply_volume_turns(session)
        if now >= session.next_poll_at:
            if session.checks_left > 0:
                self._check_command(session)
            else:
                self.poll()

    def execute(self, command: SpotifyCommand) -> None:
        """Carry out a command of the user; a failure is reported as feedback."""
        if isinstance(command, SpotifyRequestLoginCmd):
            self._request_login()
            return
        session = self._session
        if session is None:
            return
        if isinstance(command, SpotifyVolumeDeltaCmd):
            session.volume_turns += command.delta
            session.volume_due_at = self._clock() + VOLUME_DEBOUNCE_S
            return

        try:
            self._control(session, command)
        except SpotifyClientError as exc:
            logger.warning("%s failed: %s", type(command).__name__, exc)
            self._on_feedback(_explain(exc))
            self.poll()
        except Exception:
            self._on_feedback(COMMAND_FAILED_FEEDBACK)
            raise
        # The screen may wait for an answer even when nothing has changed.
        self._on_update(self._state)

    def _control(self, session: _Session, command: SpotifyCommand) -> None:
        match command:
            case SpotifyPlayPauseCmd():
                self._play_or_pause(session)
            case SpotifyNextCmd():
                self._skip(session, session.client.next_track)
            case SpotifyPreviousCmd():
                self._skip(session, session.client.previous_track)
            case SpotifyPlayPlaylistCmd(playlist_uri=uri):
                self._play_or_choose_device(session, uri)
            case SpotifySelectDeviceCmd(device_id=device_id):
                self._use_device(session, device_id)
            case SpotifyCancelPendingCmd():
                session.pending = None
                self.poll()
            case SpotifyLaunchOnPcCmd():
                self._launch_spotify_on_pc(session)
            case SpotifyOpenPlaylistsCmd():
                if self._climate is not None:
                    self._playlists.refresh_old(session.client, self._climate, now=self._clock())
            case SpotifyRefreshPlaylistsCmd():
                if self._climate is not None:
                    self._playlists.refresh(session.client, self._climate, now=self._clock())

    def poll(self) -> None:
        """Ask Spotify what is playing and where, and show it."""
        session = self._session
        if session is None:
            return
        now = self._clock()
        session.next_poll_at = now + self._poll_interval(session, now)
        try:
            playback = self._read_playback(session)
            devices = self._read_devices(session, playback)
        except SpotifyUnreachableError as exc:
            self._handle_unreachable(session, exc)
            return
        except SpotifyClientError as exc:
            logger.warning("Spotify poll failed: %s", exc)
            return
        session.failed_polls = 0
        self._show_devices(devices)

        if devices.items and session.launch_until is not None:
            session.launch_until = None
            if session.pending is not None:
                self.execute(SpotifySelectDeviceCmd((devices.active or devices.items[0]).id))
                return
        if devices.active is not None:
            # The user already started playback elsewhere, so the postponed request is obsolete.
            session.pending = None

        self._listening.observe(session.client, playback, self._climate, now=now)
        self._show(self._describe(session, playback, devices))

    def _poll_interval(self, session: _Session, now: float) -> float:
        if session.launch_until is not None:
            if now < session.launch_until:
                return LAUNCH_POLL_INTERVAL_S
            session.launch_until = None
        return ACTIVE_POLL_INTERVAL_S if self._is_active else BACKGROUND_POLL_INTERVAL_S

    def _poll_after_command(self, session: _Session) -> None:
        self.poll()
        session.checks_left = CONFIRMATION_CHECKS
        session.next_poll_at = self._clock() + CONFIRMATION_INTERVAL_S

    def _check_command(self, session: _Session) -> None:
        """See whether Spotify already reports the result of the last command."""
        session.checks_left -= 1
        if session.checks_left == 0:
            session.expected = ExpectedPlayback()
        self.poll()
        if session.expected.is_confirmed:
            session.checks_left = 0
        else:
            session.next_poll_at = self._clock() + CONFIRMATION_INTERVAL_S

    def _handle_unreachable(self, session: _Session, error: SpotifyUnreachableError) -> None:
        session.failed_polls += 1
        if session.failed_polls == 1:
            logger.warning("%s", error)
        is_waiting = self._state.status == SpotifyStatus.CONNECTING
        if is_waiting or session.failed_polls >= POLLS_UNTIL_OFFLINE:
            self._show_status(SpotifyStatus.OFFLINE)

    def _read_playback(self, session: _Session) -> SpotifyPlayback | None:
        playback = session.client.get_playback()
        return session.expected.correct(playback) if playback is not None else None

    def _read_devices(self, session: _Session, playback: SpotifyPlayback | None) -> SpotifyDevices:
        """Return the devices, asking Spotify only when the known ones may be outdated."""
        known_active = self._devices.active
        still_valid = (
            playback is not None
            and known_active is not None
            and playback.device_id == known_active.id
            and session.devices_read_at is not None
            and self._clock() - session.devices_read_at < DEVICES_MAX_AGE_S
        )
        return self._devices if still_valid else self._fetch_devices(session)

    def _fetch_devices(self, session: _Session) -> SpotifyDevices:
        devices = SpotifyDevices(session.client.get_devices())
        session.devices_read_at = self._clock()
        return devices

    def _play_or_pause(self, session: _Session) -> None:
        playback = self._read_playback(session)
        if playback is None or not playback.is_playing:
            self._play_or_choose_device(session, playlist_uri=None)
            return
        session.client.pause(playback.device_id)
        session.expected.is_playing = False
        self._poll_after_command(session)

    def _skip(self, session: _Session, change_track: Callable[[str], None]) -> None:
        active = self._fetch_devices(session).active
        if active is None:
            self._on_feedback(NO_DEVICE_FEEDBACK)
            return
        change_track(active.id)
        session.expected.skipped_track = self._state.track_name
        self._poll_after_command(session)

    def _apply_volume_turns(self, session: _Session) -> None:
        turns, session.volume_turns = session.volume_turns, 0
        session.volume_due_at = None
        if turns != 0:
            try:
                self._change_volume(session, turns)
            except SpotifyClientError as exc:
                logger.warning("Spotify volume update failed: %s", exc)
                self._on_feedback(_explain(exc))
        self._poll_after_command(session)
        # The screen previews the new volume until a state arrives, so always send one.
        self._on_update(self._state)

    def _change_volume(self, session: _Session, turns: int) -> None:
        playback = self._read_playback(session)
        if playback is None or playback.volume_percent is None:
            return
        target = max(0, min(100, playback.volume_percent + turns * VOLUME_STEP_PCT))
        session.client.set_volume(target, playback.device_id)
        session.expected.volume_percent = target

    def _play_or_choose_device(self, session: _Session, playlist_uri: str | None) -> None:
        devices = self._fetch_devices(session)
        self._show_devices(devices)
        if devices.active is not None:
            self._start_playback(session, devices.active.id, playlist_uri)
            return
        session.pending = _PendingPlayback(playlist_uri)
        self._show(self._describe(session, None, devices))

    def _use_device(self, session: _Session, device_id: str) -> None:
        pending, session.pending = session.pending, None
        if pending is not None:
            self._start_playback(session, device_id, pending.playlist_uri)
            return
        is_playing = self._state.status == SpotifyStatus.PLAYING
        session.client.transfer_playback(device_id, play=is_playing)
        self._poll_after_command(session)

    def _start_playback(
        self, session: _Session, device_id: str, playlist_uri: str | None
    ) -> None:
        session.pending = None
        session.client.play(device_id, context_uri=playlist_uri)
        session.expected.is_playing = True
        self._poll_after_command(session)

    def _launch_spotify_on_pc(self, session: _Session) -> None:
        if not self._launch_on_pc():
            self._on_feedback(PC_OFFLINE_FEEDBACK)
            return
        session.launch_until = self._clock() + LAUNCH_WAIT_S
        self.poll()

    def _describe(
        self, session: _Session, playback: SpotifyPlayback | None, devices: SpotifyDevices
    ) -> SpotifyState:
        if not devices.items:
            return self._plain_state(SpotifyStatus.NO_DEVICES)
        if session.pending is not None and devices.active is None:
            return self._plain_state(SpotifyStatus.CHOOSE_DEVICE)
        if playback is None:
            idle = self._plain_state(SpotifyStatus.IDLE)
            return replace(idle, device_name=devices.active.name if devices.active else "")
        return replace(
            self._plain_state(
                SpotifyStatus.PLAYING if playback.is_playing else SpotifyStatus.PAUSED
            ),
            track_name=playback.track_name,
            artist_name=playback.artist_name,
            volume_percent=playback.volume_percent,
            device_name=playback.device_name,
        )

    def _plain_state(self, status: SpotifyStatus) -> SpotifyState:
        climate = self._climate
        return SpotifyState(
            status=status,
            mood=climate.mood if climate is not None else None,
            temperature_c=climate.environment.temperature_c if climate is not None else None,
        )

    def _show_status(self, status: SpotifyStatus) -> None:
        self._show(self._plain_state(status))

    def _show(self, state: SpotifyState) -> None:
        if state != self._state:
            self._state = state
            self._on_update(state)

    def _show_devices(self, devices: SpotifyDevices) -> None:
        if devices != self._devices:
            self._devices = devices
            self._on_update(devices)


def _explain(error: SpotifyClientError) -> FeedbackPayload:
    match error:
        case SpotifyPremiumRequiredError():
            return PREMIUM_REQUIRED_FEEDBACK
        case SpotifyUnreachableError():
            return OFFLINE_FEEDBACK
        case _:
            return COMMAND_FAILED_FEEDBACK
