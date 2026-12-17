import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Final

from pi_device.climate import Climate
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
    SpotifyDevice,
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
from pi_device.storage import PiDatabase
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


class SpotifyPlayer:
    """Controls music through a SpotifyClient and reports what Gizmo should show.

    It is not thread-safe: everything happens on the Spotify worker thread.
    """

    def __init__(
        self,
        *,
        database: PiDatabase,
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
        self._playlists = PlaylistFeed(database, on_change=on_update)
        self._listening = ListeningRecorder(database)

        self._client: SpotifyClient | None = None
        self._climate: Climate | None = None
        self._is_active = False
        self._state = SpotifyState()
        self._devices = SpotifyDevices()
        self._expected = ExpectedPlayback()

        self._next_poll_at = 0.0
        self._checks_left = 0
        self._failed_polls = 0
        self._devices_read_at: float | None = None
        self._pending: _PendingPlayback | None = None
        self._launch_until: float | None = None
        self._volume_delta = 0
        self._volume_due_at: float | None = None

    def set_client(self, client: SpotifyClient | None) -> None:
        """Start over with another account, or with none."""
        self._client = client
        self._expected = ExpectedPlayback()
        self._checks_left = 0
        self._listening.reset()
        self._playlists.clear()
        self._show_devices(())
        self._failed_polls = 0
        self._devices_read_at = None
        self._pending = None
        self._launch_until = None
        self._volume_delta = 0
        self._volume_due_at = None
        self._next_poll_at = 0.0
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
        if is_active:
            self._next_poll_at = 0.0

    def tick(self) -> None:
        """Do what is due: apply collected volume turns and ask Spotify for news."""
        now = self._clock()
        if self._volume_due_at is not None and now >= self._volume_due_at:
            self._apply_volume_turns()
        if now >= self._next_poll_at:
            if self._checks_left > 0:
                self._check_command()
            else:
                self.poll()

    def execute(self, command: SpotifyCommand) -> None:
        """Carry out a command of the user; a failure is reported as feedback."""
        if isinstance(command, SpotifyRequestLoginCmd):
            self._request_login()
            return
        client = self._client
        if client is None:
            return
        if isinstance(command, SpotifyVolumeDeltaCmd):
            self._volume_delta += command.delta
            self._volume_due_at = self._clock() + VOLUME_DEBOUNCE_S
            return

        try:
            self._control(client, command)
        except SpotifyClientError as exc:
            logger.warning("%s failed: %s", type(command).__name__, exc)
            self._on_feedback(_explain(exc))
            self.poll()
        except Exception:
            self._on_feedback(COMMAND_FAILED_FEEDBACK)
            raise
        # The screen may wait for an answer even when nothing has changed.
        self._on_update(self._state)

    def _control(self, client: SpotifyClient, command: SpotifyCommand) -> None:
        match command:
            case SpotifyPlayPauseCmd():
                self._play_or_pause(client)
            case SpotifyNextCmd():
                self._skip(client, client.next_track)
            case SpotifyPreviousCmd():
                self._skip(client, client.previous_track)
            case SpotifyPlayPlaylistCmd(playlist_uri=uri):
                self._play_or_choose_device(client, uri)
            case SpotifySelectDeviceCmd(device_id=device_id):
                self._use_device(client, device_id)
            case SpotifyCancelPendingCmd():
                self._pending = None
                self.poll()
            case SpotifyLaunchOnPcCmd():
                self._launch_spotify_on_pc()
            case SpotifyOpenPlaylistsCmd():
                if self._climate is not None:
                    self._playlists.refresh_old(client, self._climate, now=self._clock())
            case SpotifyRefreshPlaylistsCmd():
                if self._climate is not None:
                    self._playlists.refresh(client, self._climate, now=self._clock())

    def poll(self) -> None:
        """Ask Spotify what is playing and where, and show it."""
        now = self._clock()
        self._next_poll_at = now + self._poll_interval(now)
        client = self._client
        if client is None:
            self._show_status(SpotifyStatus.UNLINKED)
            return

        try:
            playback = self._read_playback(client)
            devices = self._read_devices(client, playback)
        except SpotifyUnreachableError as exc:
            self._handle_unreachable(exc)
            return
        except SpotifyClientError as exc:
            logger.warning("Spotify poll failed: %s", exc)
            return
        self._failed_polls = 0
        self._show_devices(devices)

        active = next((d for d in devices if d.is_active), None)
        if devices and self._launch_until is not None:
            self._launch_until = None
            if self._pending is not None:
                self.execute(SpotifySelectDeviceCmd((active or devices[0]).id))
                return
        if active is not None:
            # The user already started playback elsewhere, so the postponed request is obsolete.
            self._pending = None

        self._listening.observe(client, playback, self._climate, now=now)
        self._show(self._describe(playback, devices))

    def _poll_interval(self, now: float) -> float:
        if self._launch_until is not None:
            if now < self._launch_until:
                return LAUNCH_POLL_INTERVAL_S
            self._launch_until = None
        return ACTIVE_POLL_INTERVAL_S if self._is_active else BACKGROUND_POLL_INTERVAL_S

    def _poll_after_command(self) -> None:
        self.poll()
        self._checks_left = CONFIRMATION_CHECKS
        self._next_poll_at = self._clock() + CONFIRMATION_INTERVAL_S

    def _check_command(self) -> None:
        """See whether Spotify already reports the result of the last command."""
        self._checks_left -= 1
        if self._checks_left == 0:
            self._expected = ExpectedPlayback()
        self.poll()
        if self._expected.is_confirmed:
            self._checks_left = 0
        else:
            self._next_poll_at = self._clock() + CONFIRMATION_INTERVAL_S

    def _handle_unreachable(self, error: SpotifyUnreachableError) -> None:
        self._failed_polls += 1
        if self._failed_polls == 1:
            logger.warning("%s", error)
        is_waiting = self._state.status == SpotifyStatus.CONNECTING
        if is_waiting or self._failed_polls >= POLLS_UNTIL_OFFLINE:
            self._show_status(SpotifyStatus.OFFLINE)

    def _read_playback(self, client: SpotifyClient) -> SpotifyPlayback | None:
        playback = client.get_playback()
        if playback is None:
            return None
        return self._expected.correct(playback)

    def _read_devices(
        self, client: SpotifyClient, playback: SpotifyPlayback | None
    ) -> tuple[SpotifyDevice, ...]:
        known_active = next((d.id for d in self._devices.items if d.is_active), None)
        still_valid = (
            playback is not None
            and playback.device_id is not None
            and playback.device_id == known_active
            and self._devices_read_at is not None
            and self._clock() - self._devices_read_at < DEVICES_MAX_AGE_S
        )
        return self._devices.items if still_valid else self._fetch_devices(client)

    def _fetch_devices(self, client: SpotifyClient) -> tuple[SpotifyDevice, ...]:
        devices = client.get_devices()
        self._devices_read_at = self._clock()
        return devices

    def _play_or_pause(self, client: SpotifyClient) -> None:
        playback = self._read_playback(client)
        if playback is None or not playback.is_playing:
            self._play_or_choose_device(client, playlist_uri=None)
            return
        client.pause(playback.device_id)
        self._expected.is_playing = False
        self._poll_after_command()

    def _skip(self, client: SpotifyClient, change_track: Callable[[str], None]) -> None:
        active = next((d for d in self._fetch_devices(client) if d.is_active), None)
        if active is None:
            self._on_feedback(NO_DEVICE_FEEDBACK)
            return
        change_track(active.id)
        self._expected.skipped_track = self._state.track_name
        self._poll_after_command()

    def _apply_volume_turns(self) -> None:
        delta, self._volume_delta = self._volume_delta, 0
        self._volume_due_at = None
        client = self._client
        if client is None:
            return
        if delta != 0:
            try:
                self._change_volume(client, delta)
            except SpotifyClientError as exc:
                logger.warning("Spotify volume update failed: %s", exc)
                self._on_feedback(_explain(exc))
        self._poll_after_command()
        # The screen previews the new volume until a state arrives, so always send one.
        self._on_update(self._state)

    def _change_volume(self, client: SpotifyClient, delta: int) -> None:
        playback = self._read_playback(client)
        if playback is None or playback.volume_percent is None:
            return
        target = max(0, min(100, playback.volume_percent + delta * VOLUME_STEP_PCT))
        client.set_volume(target, playback.device_id)
        self._expected.volume_percent = target

    def _play_or_choose_device(self, client: SpotifyClient, playlist_uri: str | None) -> None:
        devices = self._fetch_devices(client)
        self._show_devices(devices)
        active = next((d for d in devices if d.is_active), None)
        if active is not None:
            self._start_playback(client, active.id, playlist_uri)
            return
        self._pending = _PendingPlayback(playlist_uri)
        self._show(self._describe(None, devices))

    def _use_device(self, client: SpotifyClient, device_id: str) -> None:
        pending, self._pending = self._pending, None
        if pending is not None:
            self._start_playback(client, device_id, pending.playlist_uri)
            return
        client.transfer_playback(device_id, play=self._state.status == SpotifyStatus.PLAYING)
        self._poll_after_command()

    def _start_playback(
        self, client: SpotifyClient, device_id: str, playlist_uri: str | None
    ) -> None:
        self._pending = None
        client.play(device_id, context_uri=playlist_uri)
        self._expected.is_playing = True
        self._poll_after_command()

    def _launch_spotify_on_pc(self) -> None:
        if not self._launch_on_pc():
            self._on_feedback(PC_OFFLINE_FEEDBACK)
            return
        self._launch_until = self._clock() + LAUNCH_WAIT_S
        self.poll()

    def _describe(
        self, playback: SpotifyPlayback | None, devices: tuple[SpotifyDevice, ...]
    ) -> SpotifyState:
        active = next((d for d in devices if d.is_active), None)
        if not devices:
            return self._plain_state(SpotifyStatus.NO_DEVICES)
        if self._pending is not None and active is None:
            return self._plain_state(SpotifyStatus.CHOOSE_DEVICE)
        if playback is None:
            idle = self._plain_state(SpotifyStatus.IDLE)
            return replace(idle, device_name=active.name if active is not None else "")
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

    def _show_devices(self, devices: tuple[SpotifyDevice, ...]) -> None:
        if devices != self._devices.items:
            self._devices = SpotifyDevices(devices)
            self._on_update(self._devices)


def _explain(error: SpotifyClientError) -> FeedbackPayload:
    match error:
        case SpotifyPremiumRequiredError():
            return PREMIUM_REQUIRED_FEEDBACK
        case SpotifyUnreachableError():
            return OFFLINE_FEEDBACK
        case _:
            return COMMAND_FAILED_FEEDBACK
