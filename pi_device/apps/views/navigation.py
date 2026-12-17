from collections.abc import Callable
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


@dataclass(frozen=True, slots=True)
class ChooseApp:
    """Show the system menu of apps."""


Navigation: TypeAlias = Open[ViewIdT] | Back | GoHome | ChooseApp


class Navigator(Generic[ViewIdT]):
    """Stack of open views with the app's home view at the bottom.

    on_change is called whenever a different view comes to the top.
    """

    def __init__(self, home: ViewIdT, on_change: Callable[[], None] = lambda: None) -> None:
        self._stack: tuple[ViewIdT, ...] = (home,)
        self._on_change = on_change

    @property
    def current(self) -> ViewIdT:
        return self._stack[-1]

    @property
    def at_home(self) -> bool:
        return len(self._stack) == 1

    def open(self, view: ViewIdT) -> bool:
        """Show the view; return False if it was already open and was only uncovered."""
        if view in self._stack:
            self._replace_stack(self._stack[: self._stack.index(view) + 1])
            return False
        self._replace_stack((*self._stack, view))
        return True

    def back(self) -> None:
        if not self.at_home:
            self._replace_stack(self._stack[:-1])

    def go_home(self) -> None:
        self._replace_stack(self._stack[:1])

    def set_home(self, view: ViewIdT) -> None:
        """Replace the home view, leaving views opened above it untouched."""
        self._replace_stack((view, *self._stack[1:]))

    def _replace_stack(self, stack: tuple[ViewIdT, ...]) -> None:
        changed = stack[-1] != self.current
        self._stack = stack
        if changed:
            self._on_change()
