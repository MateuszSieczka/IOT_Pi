from collections.abc import Iterable, Mapping
from collections.abc import Set as AbstractSet
from typing import TypeVar

T = TypeVar("T")


def require_all(
    table: Mapping[T, object] | AbstractSet[T], members: Iterable[T], what: str
) -> None:
    """Raise if the table lacks any of the members.

    Called at startup, so an entry forgotten after extending an enum is noticed at once.
    """
    missing = [str(member) for member in members if member not in table]
    if missing:
        raise ValueError(f"Missing {what}: {', '.join(missing)}")
