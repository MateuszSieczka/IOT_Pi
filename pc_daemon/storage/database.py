from pc_daemon.models import ConfigSnapshot
from pc_daemon.paths import migrations_dir
from pc_daemon.storage.seed import seed_if_empty
from pc_daemon.storage.snapshot import load_snapshot
from shared.database import SqliteDatabase


class Database(SqliteDatabase):
    """Configuration of the PC: profiles, apps, mappings and automations."""

    def __init__(self, url: str) -> None:
        super().__init__(url, migrations_dir())

    def initialize(self) -> ConfigSnapshot:
        """Run pending migrations, seed if empty, and load the initial snapshot."""
        self.migrate()
        with self.transaction() as session:
            seed_if_empty(session)
        return self.reload_snapshot()

    def reload_snapshot(self) -> ConfigSnapshot:
        """Load a fresh immutable ConfigSnapshot from SQLite."""
        with self.session() as session:
            return load_snapshot(session)
