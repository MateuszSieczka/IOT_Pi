from pc_daemon.plugins.audio import matches_media_session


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
