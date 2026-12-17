from pathlib import Path

from alembic import command
from sqlalchemy import create_engine, text

from pc_daemon.models import GLOBAL_APP_PROCESS, TriggerType
from pc_daemon.paths import migrations_dir
from pc_daemon.storage import Database
from shared.controls import MappingSlot
from shared.database import alembic_config
from shared.profile_seed import DEFAULT_SEED_PROFILE_ID, WORK_SEED_PROFILE_ID


def test_alembic_migrate_seed_and_snapshot(tmp_path: Path) -> None:
    db_file = tmp_path / "test_gizmo.db"
    db = Database(f"sqlite:///{db_file.as_posix()}")
    try:
        snapshot = db.initialize()

        assert GLOBAL_APP_PROCESS in snapshot.apps_by_process

        # Known app resolution
        chrome = snapshot.resolve_app("CHROME.EXE")
        assert chrome.display_name == "Chrome"
        cw_mapping = snapshot.resolve_encoder_mapping(
            DEFAULT_SEED_PROFILE_ID, chrome.id, delta=1
        )
        assert cw_mapping is not None
        assert cw_mapping.slot == MappingSlot.ENCODER_ROTATE_CW
        assert snapshot.resolve_hints(DEFAULT_SEED_PROFILE_ID, chrome.id) == (
            "NewTab",
            "Close",
            "Tabs",
        )

        # Unknown app falls back to '*'
        unknown = snapshot.resolve_app("notepad.exe")
        assert unknown.process_name == GLOBAL_APP_PROCESS
        vol_mapping = snapshot.resolve_encoder_mapping(
            DEFAULT_SEED_PROFILE_ID, unknown.id, delta=-2
        )
        assert vol_mapping is not None
        assert vol_mapping.slot == MappingSlot.ENCODER_ROTATE

        # Green short inherits global mapping when app has none
        discord = snapshot.resolve_app("discord.exe")
        inherited = snapshot.resolve_mapping(
            DEFAULT_SEED_PROFILE_ID,
            discord.id,
            MappingSlot.GREEN_SHORT,
        )
        assert inherited is not None
        assert inherited.label == "Play"

        # Work profile has profile:enter automation
        autos = snapshot.resolve_automations(WORK_SEED_PROFILE_ID, TriggerType.PROFILE_ENTER)
        assert len(autos) == 1
    finally:
        db.close()


def test_configuration_of_an_older_version_starts_afresh(tmp_path: Path) -> None:
    db_url = f"sqlite:///{(tmp_path / 'old.db').as_posix()}"
    command.upgrade(alembic_config(db_url, migrations_dir()), "0002_mapping_slot")
    engine = create_engine(db_url)
    with engine.begin() as conn:
        for row in (
            "profiles (id, name, is_default) VALUES (1, 'Mine', 1)",
            "apps (id, process_name, display_name) VALUES (1, '*', 'Mine')",
            "mappings (profile_id, app_id, slot, steps_json) VALUES (1, 1, 'red:short', '[]')",
        ):
            conn.execute(text(f"INSERT INTO {row}"))
    engine.dispose()

    db = Database(db_url)
    snapshot = db.initialize()
    assert snapshot.global_app.display_name == "Desktop"
    assert snapshot.resolve_hints(DEFAULT_SEED_PROFILE_ID, snapshot.global_app.id)[0] == "Play"
    db.close()
