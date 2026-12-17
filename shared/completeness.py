from collections.abc import Container, Iterable
from enum import StrEnum


def require_all(table: Container[StrEnum], members: Iterable[StrEnum], what: str) -> None:
    """Raise if the table lacks any of the members.

    Called at startup, so an entry forgotten after extending an enum is noticed at once.
    """
    missing = [member.value for member in members if member not in table]
    if missing:
        raise ValueError(f"Missing {what}: {', '.join(missing)}")
