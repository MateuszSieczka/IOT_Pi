from contextlib import AbstractContextManager
from pathlib import Path
from typing import Final

from alembic import command
from alembic.config import Config as AlembicConfig
from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.engine.interfaces import DBAPIConnection
from sqlalchemy.orm import Session, sessionmaker

from pc_daemon.models import ConfigSnapshot
from pc_daemon.paths import alembic_ini_path, migrations_dir
from pc_daemon.storage.seed import seed_if_empty
from pc_daemon.storage.snapshot import load_snapshot

ALEMBIC_INI_PATH: Final[Path] = alembic_ini_path()


def _enable_sqlite_foreign_keys(
    dbapi_connection: DBAPIConnection, _connection_record: object
) -> None:
    # SQLite disables foreign-key cascade enforcement unless enabled per connection.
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
        """Run pending Alembic migrations, seed if empty, and load initial snapshot."""
        self.migrate()
        with self.transaction() as session:
            seed_if_empty(session)
        return self.reload_snapshot()

    def migrate(self) -> None:
        """Apply all Alembic migrations up to head."""
        alembic_cfg = AlembicConfig(str(alembic_ini_path()))
        alembic_cfg.set_main_option("script_location", str(migrations_dir()))
        alembic_cfg.set_main_option("sqlalchemy.url", self._database_url)
        command.upgrade(alembic_cfg, "head")

    def reload_snapshot(self) -> ConfigSnapshot:
        """Load a fresh immutable ConfigSnapshot from SQLite."""
        with self.session() as session:
            return load_snapshot(session)

    def session(self) -> Session:
        """Open a session for reading; nothing is committed when it closes."""
        return self._session_factory()

    def transaction(self) -> AbstractContextManager[Session]:
        """Open a unit of work: commits when the block succeeds, rolls back when it raises."""
        return self._session_factory.begin()

    def close(self) -> None:
        self._engine.dispose()
