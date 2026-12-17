from pathlib import Path
from typing import Final

from shared.database import SqliteDatabase

MIGRATIONS_DIR: Final[Path] = Path(__file__).resolve().parent / "migrations"


class PiDatabase(SqliteDatabase):
    """What Gizmo remembers between restarts."""

    def __init__(self, path: Path) -> None:
        super().__init__(f"sqlite:///{path.resolve().as_posix()}", MIGRATIONS_DIR)
