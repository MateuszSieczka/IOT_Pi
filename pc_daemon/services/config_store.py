from collections.abc import Callable, Iterator
from contextlib import contextmanager

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from pc_daemon.services.errors import ConfigConflict, ConfigConflictError
from pc_daemon.storage import Database


class ConfigStore:
    """Gives services sessions over the stored configuration; every write() is a unit of work."""

    def __init__(self, database: Database, on_changed: Callable[[], None]) -> None:
        self._database = database
        self._on_changed = on_changed

    def read(self) -> Session:
        return self._database.session()

    @contextmanager
    def write(self, conflict: ConfigConflict | None = None) -> Iterator[Session]:
        """Commit and call on_changed() on success; roll everything back if the block raises.

        A violated database constraint is reported as the given conflict. Without one it is
        unexpected, so the original error propagates.
        """
        try:
            with self._database.transaction() as session:
                yield session
        except IntegrityError as exc:
            if conflict is None:
                raise
            raise ConfigConflictError(conflict) from exc
        self._on_changed()
