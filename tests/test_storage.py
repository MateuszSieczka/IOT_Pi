from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config as AlembicConfig
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError

from pc_daemon.models import GLOBAL_APP_PROCESS, MappingSlot, TriggerType
from pc_daemon.storage import Database
from pc_daemon.storage.database import ALEMBIC_INI_PATH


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
        assert cw_mapping.slot == MappingSlot.ENCODER_ROTATE_CW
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
        assert vol_mapping.slot == MappingSlot.ENCODER_ROTATE

        # Green short inherits global mapping when app has none
        discord = snapshot.resolve_app("discord.exe")
        inherited = snapshot.resolve_mapping(
            snapshot.default_profile.id,
            discord.id,
            MappingSlot.GREEN_SHORT,
        )
        assert inherited is not None
        assert inherited.label == "Play"

        # Work profile has profile:enter automation
        work = snapshot.profiles_by_uid["SIM-WORK"]
        autos = snapshot.resolve_automations(work.id, TriggerType.PROFILE_ENTER)
        assert len(autos) == 1
    finally:
        db.close()


def test_migration_0002_converts_slots_and_enforces_check_constraint(tmp_path: Path) -> None:
    db_url = f"sqlite:///{(tmp_path / 'mig.db').as_posix()}"
    cfg = AlembicConfig(str(ALEMBIC_INI_PATH))
    cfg.set_main_option("sqlalchemy.url", db_url)

    # Start at 0001_initial and populate a legacy (control, gesture) row
    command.upgrade(cfg, "0001_initial")
    engine = create_engine(db_url, future=True)
    try:
        with engine.begin() as conn:
            conn.execute(
                text("INSERT INTO profiles (id, name, is_default) VALUES (1, 'Default', 1)")
            )
            conn.execute(
                text("INSERT INTO apps (id, process_name, display_name) VALUES (1, '*', 'Desktop')")
            )
            conn.execute(
                text(
                    "INSERT INTO mappings (id, profile_id, app_id, control, gesture, label, steps_json) "
                    "VALUES (1, 1, 1, 'encoder', 'rotate_cw', 'Next', '[]')"
                )
            )

        # Upgrade to head (0002_mapping_slot)
        command.upgrade(cfg, "head")
        with engine.begin() as conn:
            slot = conn.execute(text("SELECT slot FROM mappings WHERE id = 1")).scalar_one()
            assert slot == "encoder:rotate_cw"

            # Physical CheckConstraint rejects impossible slots at the SQLite level
            with pytest.raises(IntegrityError):
                conn.execute(
                    text(
                        "INSERT INTO mappings (profile_id, app_id, slot, label, steps_json) "
                        "VALUES (1, 1, 'encoder:double', 'Bad', '[]')"
                    )
                )

        # Downgrade back to 0001_initial restores (control, gesture)
        command.downgrade(cfg, "0001_initial")
        with engine.begin() as conn:
            row = conn.execute(text("SELECT control, gesture FROM mappings WHERE id = 1")).one()
            assert tuple(row) == ("encoder", "rotate_cw")
    finally:
        engine.dispose()
