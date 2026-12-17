import os
import stat
from pathlib import Path

import pytest
from test_spotify_account import STORED

from pi_device.config import PiConfig, parse_args
from pi_device.files import write_private_file
from pi_device.settings import PiSettings, SettingsFile
from pi_device.spotify.credentials import FileCredentialStore
from pi_device.spotify.mock_client import SpotifyMockScenario


def test_settings_survive_restart_and_damage(tmp_path: Path) -> None:
    path = tmp_path / "new" / "settings.json"
    assert SettingsFile(path).load() == PiSettings()
    SettingsFile(path).save(PiSettings(spotify_client_id="app1"))
    assert SettingsFile(path).load() == PiSettings(spotify_client_id="app1")
    path.write_text("{", encoding="utf-8")
    assert SettingsFile(path).load() == PiSettings()


def test_login_survives_restart_until_it_is_deleted(tmp_path: Path) -> None:
    path = tmp_path / "spotify_login.json"
    store = FileCredentialStore(path)
    assert store.load() is None
    store.save(STORED)
    assert FileCredentialStore(path).load() == STORED
    store.delete()
    store.delete()
    assert store.load() is None
    path.write_text("not a login", encoding="utf-8")
    assert store.load() is None


def test_interrupted_write_leaves_the_previous_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "file"
    write_private_file(path, "old")

    def lose_power(_descriptor: int) -> None:
        raise OSError("power lost")

    with monkeypatch.context() as patched:
        patched.setattr(os, "fsync", lose_power)
        with pytest.raises(OSError, match="power lost"):
            write_private_file(path, "new")
    assert path.read_text(encoding="utf-8") == "old"
    write_private_file(path, "newer")
    assert path.read_text(encoding="utf-8") == "newer"
    assert list(tmp_path.iterdir()) == [path]


@pytest.mark.skipif(os.name != "posix", reason="Windows protects files with the user's profile")
def test_private_file_is_readable_only_by_its_owner(tmp_path: Path) -> None:
    write_private_file(tmp_path / "file", "secret")
    assert stat.S_IMODE((tmp_path / "file").stat().st_mode) == 0o600


def test_command_line(tmp_path: Path) -> None:
    default = parse_args([])
    assert (default.spotify_mock, default.data_dir) == (None, PiConfig().data_dir)
    assert parse_args(["--spotify-mock"]).spotify_mock == SpotifyMockScenario.READY
    chosen = parse_args(["--spotify-mock", "no-internet", "--data-dir", str(tmp_path)])
    assert chosen.spotify_mock == SpotifyMockScenario.NO_INTERNET
    assert chosen.database_path.parent == tmp_path
