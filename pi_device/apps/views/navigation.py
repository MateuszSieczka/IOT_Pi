from dataclasses import dataclass
from enum import StrEnum
from typing import Generic, TypeAlias, TypeVar

ViewIdT = TypeVar("ViewIdT", bound=StrEnum)


@dataclass(frozen=True, slots=True)
class Open(Generic[ViewIdT]):
    """Show a view on top of the current one."""

    view: ViewIdT


@dataclass(frozen=True, slots=True)
class Back:
    """Return to the view that was open before; does nothing on the home view."""


@dataclass(frozen=True, slots=True)
class GoHome:
    """Close everything above the home view."""


Navigation: TypeAlias = Open[ViewIdT] | Back | GoHome


class Navigator(Generic[ViewIdT]):
    """Stack of open views with the app's home view at the bottom."""

    def __init__(self, home: ViewIdT) -> None:
        self._stack = [home]

    @property
    def current(self) -> ViewIdT:
        return self._stack[-1]

    @property
    def at_home(self) -> bool:
        return len(self._stack) == 1

    def open(self, view: ViewIdT) -> bool:
        """Show the view; return False if it was already open and was only uncovered."""
        if view in self._stack:
            del self._stack[self._stack.index(view) + 1 :]
            return False
        self._stack.append(view)
        return True

    def back(self) -> None:
        if not self.at_home:
            self._stack.pop()

    def go_home(self) -> None:
        del self._stack[1:]

    def set_home(self, view: ViewIdT) -> None:
        """Replace the home view, leaving views opened above it untouched."""
        self._stack[0] = view
