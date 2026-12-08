from pathlib import Path
from typing import Any

from alembic import command
from alembic.config import Config as AlembicConfig
from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from pc_daemon.models import ConfigSnapshot
from pc_daemon.storage.repository import load_snapshot
from pc_daemon.storage.seed import seed_if_empty

ALEMBIC_INI_PATH = Path(__file__).resolve().parent.parent / "alembic.ini"


def _enable_sqlite_foreign_keys(dbapi_connection: Any, _connection_record: Any) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


class Database:
    """Manages SQLAlchemy engine, Alembic migrations, and snapshot loading."""

    def __init__(self, database_url: str) -> None:
        self._database_url = database_url
        self._engine: Engine = create_engine(database_url, future=True)
        event.listen(self._engine, "connect", _enable_sqlite_foreign_keys)
        self._session_factory = sessionmaker(bind=self._engine, expire_on_commit=False)

    def initialize(self) -> ConfigSnapshot:
        self.migrate()
        with self._session_factory() as session:
            seed_if_empty(session)
            return load_snapshot(session)

    def migrate(self) -> None:
        alembic_cfg = AlembicConfig(str(ALEMBIC_INI_PATH))
        alembic_cfg.set_main_option("sqlalchemy.url", self._database_url)
        command.upgrade(alembic_cfg, "head")

    def reload_snapshot(self) -> ConfigSnapshot:
        with self._session_factory() as session:
            return load_snapshot(session)

    def session(self) -> Session:
        return self._session_factory()

    def close(self) -> None:
        self._engine.dispose()
