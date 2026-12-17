from pathlib import Path

import pytest
from alembic import command
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError

from pc_daemon.models import GLOBAL_APP_PROCESS, TriggerType
from pc_daemon.paths import migrations_dir
from pc_daemon.storage import Database
from shared.controls import MappingSlot
from shared.database import alembic_config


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
    cfg = alembic_config(db_url, migrations_dir())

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
                    "INSERT INTO mappings "
                    "(id, profile_id, app_id, control, gesture, label, steps_json) "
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


def test_play_history_moves_out_of_the_pc_database(tmp_path: Path) -> None:
    db_url = f"sqlite:///{(tmp_path / 'history.db').as_posix()}"
    cfg = alembic_config(db_url, migrations_dir())
    engine = create_engine(db_url, future=True)

    def has_history() -> bool:
        return "spotify_play_history" in inspect(engine).get_table_names()

    try:
        command.upgrade(cfg, "0005_spotify_history_user_id")
        assert has_history()
        command.upgrade(cfg, "head")
        assert not has_history()
        command.downgrade(cfg, "0002_mapping_slot")
        command.upgrade(cfg, "head")
        assert not has_history()
    finally:
        engine.dispose()
