"""SQLite with Alembic migrations, used by each device for its own data."""

from contextlib import AbstractContextManager
from pathlib import Path

from alembic import command
from alembic.config import Config as AlembicConfig
from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.engine.interfaces import DBAPIConnection
from sqlalchemy.orm import Session, sessionmaker


def _enable_sqlite_foreign_keys(
    dbapi_connection: DBAPIConnection, _connection_record: object
) -> None:
    # SQLite disables foreign-key cascade enforcement unless enabled per connection.
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


class SqliteDatabase:
    def __init__(self, url: str, migrations: Path) -> None:
        self._url = url
        self._migrations = migrations
        self._engine: Engine = create_engine(url, future=True)
        event.listen(self._engine, "connect", _enable_sqlite_foreign_keys)
        self._session_factory = sessionmaker(bind=self._engine, expire_on_commit=False)

    def migrate(self) -> None:
        """Apply all Alembic migrations up to head."""
        command.upgrade(alembic_config(self._url, self._migrations), "head")

    def session(self) -> Session:
        """Open a session for reading; nothing is committed when it closes."""
        return self._session_factory()

    def transaction(self) -> AbstractContextManager[Session]:
        """Open a unit of work: commits when the block succeeds, rolls back when it raises."""
        return self._session_factory.begin()

    def close(self) -> None:
        self._engine.dispose()


def alembic_config(url: str, migrations: Path) -> AlembicConfig:
    config = AlembicConfig()
    config.set_main_option("script_location", str(migrations))
    config.set_main_option("sqlalchemy.url", url)
    return config
