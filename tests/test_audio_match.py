from typing import Any, cast

import comtypes
import psutil
from pycaw.utils import AudioSession

from pc_daemon.plugins.audio import AudioPlugin, matches_media_session
from pc_daemon.plugins.base import ExecutionContext
from pc_daemon.steps import (
    ActiveAudioTarget,
    AudioSetMuteStep,
    AudioTargetParams,
    AudioToggleMuteStep,
    AudioVolumeStep,
    ProcessAudioTarget,
    SetMuteParams,
)
from shared.protocol import FeedbackPayload


class _FakeProcess:
    def __init__(self, name: str | None = None, *, error: Exception | None = None) -> None:
        self._name = name
        self._error = error
        self.name_calls = 0

    def name(self) -> str:
        self.name_calls += 1
        if self._error is not None:
            raise self._error
        assert self._name is not None
        return self._name


class _FakeSimpleAudioVolume:
    def __init__(self, *, muted: bool = False, fail_with_com_error: bool = False) -> None:
        self.muted = muted
        self.volume = 0.5
        self._fail = fail_with_com_error

    def _maybe_fail(self) -> None:
        if self._fail:
            raise comtypes.COMError(-2004287484, "Device invalidated", (None, None, None, 0, None))

    def GetMasterVolume(self) -> float:
        self._maybe_fail()
        return self.volume

    def SetMasterVolume(self, level: float, _ctx: Any) -> None:
        self._maybe_fail()
        self.volume = level

    def GetMute(self) -> int:
        self._maybe_fail()
        return int(self.muted)

    def SetMute(self, muted: int, _ctx: Any) -> None:
        self._maybe_fail()
        self.muted = bool(muted)


class _FakeAudioSession:
    def __init__(
        self, process: _FakeProcess | None, volume: _FakeSimpleAudioVolume | None = None
    ) -> None:
        self.Process = process
        self.SimpleAudioVolume = volume or _FakeSimpleAudioVolume()


class _StubAudioPlugin(AudioPlugin):
    def __init__(self, batches: list[list[_FakeAudioSession]]) -> None:
        super().__init__()
        self._batches = list(batches)
        self.enumerate_calls = 0
        self.master_called = False

    def _enumerate_sessions(self) -> list[AudioSession]:
        self.enumerate_calls += 1
        batch = self._batches.pop(0) if self._batches else []
        return cast(list[AudioSession], batch)

    def _apply_master(self, step: AudioVolumeStep, delta: int | None) -> FeedbackPayload:
        self.master_called = True
        return FeedbackPayload(text="Sys Mute")


def test_matches_media_session_process_to_aumid() -> None:
    assert matches_media_session("TIDALPlayer.exe", "com.squirrel.TIDAL.TIDAL") is True
    assert (
        matches_media_session("spotify.exe", "SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify") is True
    )
    assert matches_media_session("chrome.exe", "Chrome") is True
    assert matches_media_session("zen.exe", "zen.exe") is True
    assert matches_media_session("vlc.exe", r"C:\Program Files\VideoLAN\VLC\vlc.exe") is True
    assert matches_media_session("discord.exe", "com.squirrel.TIDAL.TIDAL") is False
    assert matches_media_session("commander.exe", "com.squirrel.TIDAL.TIDAL") is False


def test_explicit_missing_process_does_not_fallback_to_master() -> None:
    plugin = _StubAudioPlugin([[]])
    try:
        step = AudioSetMuteStep(
            params=SetMuteParams(
                target=ProcessAudioTarget(process="nonexistent_app.exe"), muted=True
            )
        )
        result = plugin._run_in_com_thread(step, ExecutionContext(active_process="code.exe"))
        assert result == FeedbackPayload(text="No audio", ok=False)
        assert plugin.master_called is False
    finally:
        plugin.close()


def test_cache_snapshots_names_and_skips_dead_processes() -> None:
    dead_proc = _FakeProcess(error=psutil.NoSuchProcess(pid=999))
    live_proc = _FakeProcess("Spotify.exe")
    live_session = _FakeAudioSession(live_proc)
    plugin = _StubAudioPlugin([[_FakeAudioSession(dead_proc), live_session]])
    try:
        step = AudioToggleMuteStep(
            params=AudioTargetParams(target=ProcessAudioTarget(process="spotify.exe"))
        )
        first = plugin._run_in_com_thread(step, ExecutionContext(active_process="*"))
        second = plugin._run_in_com_thread(step, ExecutionContext(active_process="*"))

        assert first == FeedbackPayload(text="Muted")
        assert second == FeedbackPayload(text="Unmuted")
        # Process.name() was snapshotted once during cache build, never re-queried on lookups.
        assert plugin.enumerate_calls == 1
        assert live_proc.name_calls == 1
    finally:
        plugin.close()


def test_cache_miss_refreshes_once_for_newly_launched_app() -> None:
    initial_session = _FakeAudioSession(_FakeProcess("chrome.exe"))
    new_session = _FakeAudioSession(_FakeProcess("spotify.exe"))
    plugin = _StubAudioPlugin([[initial_session], [initial_session, new_session]])
    try:
        # Warm cache with chrome.exe
        chrome_step = AudioToggleMuteStep(
            params=AudioTargetParams(target=ProcessAudioTarget(process="chrome.exe"))
        )
        assert plugin._run_in_com_thread(chrome_step, ExecutionContext(active_process="*")) == (
            FeedbackPayload(text="Muted")
        )
        assert plugin.enumerate_calls == 1

        # Newly launched spotify.exe causes cache miss -> triggers one refresh and succeeds
        spotify_step = AudioSetMuteStep(
            params=SetMuteParams(target=ProcessAudioTarget(process="spotify.exe"), muted=True)
        )
        assert plugin._run_in_com_thread(spotify_step, ExecutionContext(active_process="*")) == (
            FeedbackPayload(text="Muted")
        )
        assert plugin.enumerate_calls == 2
        assert new_session.SimpleAudioVolume.muted is True
    finally:
        plugin.close()


def test_com_error_invalidates_cache_and_retries_once() -> None:
    stale_session = _FakeAudioSession(
        _FakeProcess("discord.exe"),
        _FakeSimpleAudioVolume(fail_with_com_error=True),
    )
    fresh_session = _FakeAudioSession(_FakeProcess("discord.exe"))
    plugin = _StubAudioPlugin([[stale_session], [fresh_session]])
    try:
        step = AudioSetMuteStep(
            params=SetMuteParams(target=ProcessAudioTarget(process="discord.exe"), muted=True)
        )
        result = plugin._run_in_com_thread(step, ExecutionContext(active_process="*"))
        assert result == FeedbackPayload(text="Muted")
        assert plugin.enumerate_calls == 2
        assert fresh_session.SimpleAudioVolume.muted is True
    finally:
        plugin.close()


def test_com_error_when_app_exited_respects_target_fallback_rules() -> None:
    stale_active = _FakeAudioSession(
        _FakeProcess("game.exe"),
        _FakeSimpleAudioVolume(fail_with_com_error=True),
    )
    plugin_active = _StubAudioPlugin([[stale_active], []])
    try:
        active_step = AudioToggleMuteStep(params=AudioTargetParams(target=ActiveAudioTarget()))
        res = plugin_active._run_in_com_thread(
            active_step, ExecutionContext(active_process="game.exe")
        )
        assert res == FeedbackPayload(text="Sys Mute")
        assert plugin_active.master_called is True
        assert plugin_active.enumerate_calls == 2
    finally:
        plugin_active.close()

    stale_explicit = _FakeAudioSession(
        _FakeProcess("game.exe"),
        _FakeSimpleAudioVolume(fail_with_com_error=True),
    )
    plugin_explicit = _StubAudioPlugin([[stale_explicit], []])
    try:
        explicit_step = AudioToggleMuteStep(
            params=AudioTargetParams(target=ProcessAudioTarget(process="game.exe"))
        )
        res = plugin_explicit._run_in_com_thread(
            explicit_step, ExecutionContext(active_process="code.exe")
        )
        assert res == FeedbackPayload(text="No audio", ok=False)
        assert plugin_explicit.master_called is False
        assert plugin_explicit.enumerate_calls == 2
    finally:
        plugin_explicit.close()
