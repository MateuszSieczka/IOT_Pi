from collections.abc import Callable
from typing import Generic, TypeVar

ItemT = TypeVar("ItemT")


class SelectableList(Generic[ItemT]):
    """List that keeps its selection on the same item when the content changes.

    An empty list has no selected item, so ask for it only when is_empty is false.
    """

    def __init__(self, key: Callable[[ItemT], str]) -> None:
        self._key = key
        self._items: tuple[ItemT, ...] = ()
        self._index = 0

    @property
    def items(self) -> tuple[ItemT, ...]:
        return self._items

    @property
    def selected_index(self) -> int:
        return self._index

    @property
    def is_empty(self) -> bool:
        return not self._items

    @property
    def selected(self) -> ItemT:
        return self._items[self._index]

    def replace_items(self, items: tuple[ItemT, ...]) -> None:
        previous = None if self.is_empty else self._key(self.selected)
        self._items = items
        self._index = max(0, min(self._index, len(items) - 1))
        self.select_first(lambda item: self._key(item) == previous)

    def select_first(self, matches: Callable[[ItemT], bool]) -> bool:
        """Select the first matching item; leave the selection unchanged when there is none."""
        for index, item in enumerate(self._items):
            if matches(item):
                self._index = index
                return True
        return False

    def select_top(self) -> None:
        self._index = 0

    def move(self, delta: int) -> None:
        """Move the selection, stopping at both ends."""
        self._index = max(0, min(self._index + delta, len(self._items) - 1))
