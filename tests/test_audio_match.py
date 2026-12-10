from pycaw.utils import AudioSession

from pc_daemon.plugins.audio import AudioPlugin, matches_media_session
from pc_daemon.plugins.base import ExecutionContext
from pc_daemon.steps import AudioSetMuteStep, AudioVolumeStep, ProcessAudioTarget, SetMuteParams
from shared.protocol import FeedbackPayload


class _StubAudioPlugin(AudioPlugin):
    def __init__(self) -> None:
        super().__init__()
        self.master_called = False

    def _find_process_sessions(self, process_name: str) -> list[AudioSession]:
        return []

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
    plugin = _StubAudioPlugin()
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
