from pathlib import Path

from pc_daemon.models import GLOBAL_APP_PROCESS, TriggerType
from pc_daemon.storage import Database
from shared.protocol import ControlType, GestureType


def test_alembic_migrate_seed_and_snapshot(tmp_path: Path) -> None:
    db_file = tmp_path / "test_gizmo.db"
    db = Database(f"sqlite:///{db_file.as_posix()}")
    try:
        snapshot = db.initialize()

        assert snapshot.default_profile.name == "Default"
        assert "SIM-WORK" in snapshot.profiles_by_uid
        assert GLOBAL_APP_PROCESS in snapshot.apps_by_process

        # Known app resolution
        chrome = snapshot.resolve_app("CHROME.EXE")
        assert chrome.display_name == "Chrome"
        cw_mapping = snapshot.resolve_encoder_mapping(
            snapshot.default_profile.id, chrome.id, delta=1
        )
        assert cw_mapping is not None
        assert cw_mapping.gesture == GestureType.ROTATE_CW
        assert snapshot.resolve_hints(snapshot.default_profile.id, chrome.id) == (
            "NewTab",
            "Close",
            "Tabs",
        )

        # Unknown app falls back to '*'
        unknown = snapshot.resolve_app("notepad.exe")
        assert unknown.process_name == GLOBAL_APP_PROCESS
        vol_mapping = snapshot.resolve_encoder_mapping(
            snapshot.default_profile.id, unknown.id, delta=-2
        )
        assert vol_mapping is not None
        assert vol_mapping.gesture == GestureType.ROTATE

        # Green short inherits global mapping when app has none
        discord = snapshot.resolve_app("discord.exe")
        inherited = snapshot.resolve_mapping(
            snapshot.default_profile.id,
            discord.id,
            ControlType.GREEN,
            GestureType.SHORT,
        )
        assert inherited is not None
        assert inherited.label == "Play"

        # Work profile has profile:enter automation
        work = snapshot.profiles_by_uid["SIM-WORK"]
        autos = snapshot.resolve_automations(work.id, TriggerType.PROFILE_ENTER)
        assert len(autos) == 1
    finally:
        db.close()
