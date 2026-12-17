from typing import Any, cast

import comtypes
import psutil
import pytest
from pycaw.utils import AudioSession

from pc_daemon.plugins.audio import AudioPlugin, matches_media_session
from pc_daemon.plugins.base import ExecutionContext
from pc_daemon.steps import (
    ActiveAudioTarget,
    AudioSetMuteStep,
    AudioTarget,
    AudioTargetParams,
    AudioToggleMuteStep,
    AudioVolumeStep,
    ProcessAudioTarget,
    SetMuteParams,
)
from shared.protocol import FeedbackPayload

NO_AUDIO = FeedbackPayload(text="No audio", ok=False)


class FakeSession:
    """Sound of one process, playing the part of its process and volume control as well."""

    def __init__(self, name: str, *, is_gone: bool = False, is_stale: bool = False) -> None:
        self.Process = self
        self.SimpleAudioVolume = self
        self.muted = False
        self._name = name
        self._is_gone = is_gone
        self._is_stale = is_stale

    def name(self) -> str:
        if self._is_gone:
            raise psutil.NoSuchProcess(pid=999)
        return self._name

    def GetMute(self) -> int:
        return int(self.muted)

    def SetMute(self, muted: int, _ctx: Any) -> None:
        if self._is_stale:
            raise comtypes.COMError(-2004287484, "Device invalidated", (None, None, None, 0, None))
        self.muted = bool(muted)


class FakeAudio(AudioPlugin):
    """Audio plugin that gets the next list of sessions every time it asks Windows."""

    def __init__(self, *batches: list[FakeSession]) -> None:
        super().__init__()
        self._batches = list(batches)
        self.reads = 0

    def _enumerate_sessions(self) -> list[AudioSession]:
        self.reads += 1
        return cast(list[AudioSession], self._batches.pop(0))

    def _apply_master(self, step: AudioVolumeStep, delta: int | None) -> FeedbackPayload:
        return FeedbackPayload(text="Sys Mute")

    def toggle(self, target: AudioTarget, *, active: str = "*") -> FeedbackPayload | None:
        step = AudioToggleMuteStep(params=AudioTargetParams(target=target))
        return self.execute(step, ExecutionContext(active_process=active))


@pytest.mark.parametrize(
    ("process", "app_id", "matches"),
    [
        ("TIDALPlayer.exe", "com.squirrel.TIDAL.TIDAL", True),
        ("spotify.exe", "SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify", True),
        ("vlc.exe", r"C:\Program Files\VideoLAN\VLC\vlc.exe", True),
        ("commander.exe", "com.squirrel.TIDAL.TIDAL", False),
    ],
)
def test_media_session_is_matched_to_its_process(process: str, app_id: str, matches: bool) -> None:
    assert matches_media_session(process, app_id) is matches


def test_sessions_are_remembered_without_processes_that_ended() -> None:
    audio = FakeAudio([FakeSession("gone.exe", is_gone=True), FakeSession("Spotify.exe")])
    spotify = ProcessAudioTarget(process="spotify.exe")
    assert audio.toggle(spotify) == FeedbackPayload(text="Muted")
    assert audio.toggle(spotify) == FeedbackPayload(text="Unmuted")
    assert audio.reads == 1
    audio.close()


def test_newly_started_app_is_found() -> None:
    chrome, spotify = FakeSession("chrome.exe"), FakeSession("spotify.exe")
    audio = FakeAudio([chrome], [chrome, spotify])
    audio.toggle(ProcessAudioTarget(process="chrome.exe"))
    audio.toggle(ProcessAudioTarget(process="spotify.exe"))
    assert (spotify.muted, audio.reads) == (True, 2)
    audio.close()


def test_changed_audio_device_is_noticed() -> None:
    fresh = FakeSession("discord.exe")
    audio = FakeAudio([FakeSession("discord.exe", is_stale=True)], [fresh])
    target = ProcessAudioTarget(process="discord.exe")
    step = AudioSetMuteStep(params=SetMuteParams(target=target, muted=True))
    assert audio.execute(step, ExecutionContext("*")) == FeedbackPayload(text="Muted")
    assert fresh.muted
    audio.close()


def test_only_the_active_app_falls_back_to_the_system_volume() -> None:
    audio = FakeAudio([FakeSession("game.exe", is_stale=True)], [], [], [])
    assert audio.toggle(ActiveAudioTarget(), active="game.exe") == FeedbackPayload(text="Sys Mute")
    assert audio.toggle(ProcessAudioTarget(process="game.exe")) == NO_AUDIO
    audio.close()
