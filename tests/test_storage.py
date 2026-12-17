from datetime import UTC, datetime
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config as AlembicConfig
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError

from pc_daemon.models import GLOBAL_APP_PROCESS, TriggerType
from pc_daemon.storage import Database, list_spotify_play_history, record_spotify_play
from pc_daemon.storage.database import ALEMBIC_INI_PATH
from pc_daemon.storage.orm import ProfileORM
from shared.controls import MappingSlot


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


def test_spotify_play_history_record_list_and_profile_set_null(tmp_path: Path) -> None:
    db = Database(f"sqlite:///{(tmp_path / 'spotify_hist.db').as_posix()}")
    try:
        snapshot = db.initialize()
        work = snapshot.profiles_by_uid["SIM-WORK"]
        t1 = datetime(2026, 12, 12, 10, 0, tzinfo=UTC)
        t2 = datetime(2026, 12, 12, 11, 0, tzinfo=UTC)

        with db.session() as session:
            first = record_spotify_play(
                session,
                spotify_user_id="user-a",
                profile_id=work.id,
                playlist_uri="spotify:playlist:cold",
                playlist_name="Cozy Mix",
                temperature_c=17.8,
                pressure_hpa=1001.5,
                humidity_pct=58.0,
                played_at=t1,
            )
            second = record_spotify_play(
                session,
                spotify_user_id="user-b",
                profile_id=snapshot.default_profile.id,
                playlist_uri="spotify:playlist:warm",
                playlist_name="Sunny Mix",
                temperature_c=25.2,
                pressure_hpa=1020.0,
                humidity_pct=42.0,
                played_at=t2,
            )

            all_rows = list_spotify_play_history(session)
            assert [r.id for r in all_rows] == [second.id, first.id]
            assert all_rows[1].spotify_user_id == "user-a"
            assert all_rows[1].temperature_c == pytest.approx(17.8)
            assert all_rows[1].pressure_hpa == pytest.approx(1001.5)
            assert all_rows[1].humidity_pct == pytest.approx(58.0)

            user_a_rows = list_spotify_play_history(session, spotify_user_id="user-a")
            assert [r.id for r in user_a_rows] == [first.id]

            work_rows = list_spotify_play_history(session, profile_id=work.id)
            assert [r.id for r in work_rows] == [first.id]

            # Deleting a profile preserves play history with profile_id = NULL.
            work_orm = session.get(ProfileORM, work.id)
            assert work_orm is not None
            session.delete(work_orm)
            session.commit()

            after_delete = list_spotify_play_history(session)
            preserved = next(r for r in after_delete if r.id == first.id)
            assert preserved.profile_id is None
    finally:
        db.close()


def test_migration_0004_enforces_non_null_environment_columns(tmp_path: Path) -> None:
    db_url = f"sqlite:///{(tmp_path / 'mig_env.db').as_posix()}"
    cfg = AlembicConfig(str(ALEMBIC_INI_PATH))
    cfg.set_main_option("sqlalchemy.url", db_url)

    command.upgrade(cfg, "0003_spotify_play_history")
    engine = create_engine(db_url, future=True)
    try:
        with engine.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO spotify_play_history "
                    "(played_at, playlist_uri, playlist_name, temperature_c, pressure_hpa, humidity_pct) "
                    "VALUES ('2026-12-12 10:00:00', 'spotify:playlist:ok', 'Full', 21.0, 1013.0, 50.0)"
                )
            )
            conn.execute(
                text(
                    "INSERT INTO spotify_play_history "
                    "(played_at, playlist_uri, playlist_name, temperature_c, pressure_hpa, humidity_pct) "
                    "VALUES ('2026-12-12 11:00:00', 'spotify:playlist:legacy', 'Partial', 20.0, NULL, NULL)"
                )
            )

        command.upgrade(cfg, "0004_spotify_history_required_env")
        with engine.begin() as conn:
            uris = conn.execute(text("SELECT playlist_uri FROM spotify_play_history")).scalars().all()
            assert uris == ["spotify:playlist:ok"]

            with pytest.raises(IntegrityError):
                conn.execute(
                    text(
                        "INSERT INTO spotify_play_history "
                        "(played_at, playlist_uri, playlist_name, temperature_c, pressure_hpa, humidity_pct) "
                        "VALUES ('2026-12-12 12:00:00', 'spotify:playlist:bad', 'Bad', 21.0, 1013.0, NULL)"
                    )
                )

        # Upgrade to head (0005) backfills legacy rows and enforces non-null spotify_user_id
        command.upgrade(cfg, "head")
        with engine.begin() as conn:
            user_ids = conn.execute(
                text("SELECT spotify_user_id FROM spotify_play_history")
            ).scalars().all()
            assert user_ids == ["legacy"]

            with pytest.raises(IntegrityError):
                conn.execute(
                    text(
                        "INSERT INTO spotify_play_history "
                        "(played_at, playlist_uri, playlist_name, temperature_c, pressure_hpa, humidity_pct) "
                        "VALUES ('2026-12-12 13:00:00', 'spotify:playlist:nouser', 'NoUser', 21.0, 1013.0, 50.0)"
                    )
                )

        command.downgrade(cfg, "0003_spotify_play_history")
        with engine.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO spotify_play_history "
                    "(played_at, playlist_uri, playlist_name, temperature_c, pressure_hpa, humidity_pct) "
                    "VALUES ('2026-12-12 12:00:00', 'spotify:playlist:null_ok', 'NullOk', 21.0, NULL, NULL)"
                )
            )
    finally:
        engine.dispose()
