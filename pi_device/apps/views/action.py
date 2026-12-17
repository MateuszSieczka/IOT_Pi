from collections.abc import Callable, Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Generic, TypeAlias, TypeVar

from pi_device.apps.views.navigation import Navigation, ViewIdT

ActionIdT = TypeVar("ActionIdT", bound=StrEnum)
CommandT = TypeVar("CommandT")


@dataclass(frozen=True, slots=True)
class Reaction(Generic[ViewIdT, CommandT]):
    """What the app should do after the user performed an action."""

    command: CommandT | None = None
    navigate: Navigation[ViewIdT] | None = None


# Receives the encoder movement, which is 0 for a button and for the action menu.
Effect: TypeAlias = Callable[[int], Reaction[ViewIdT, CommandT]]


@dataclass(frozen=True, slots=True)
class Action(Generic[ViewIdT, CommandT]):
    """Something the user can do in a view: its name on the screen and what it does.

    A disabled action is not possible at the moment: it has no hint, is missing from the action
    menu and does nothing.
    """

    label: str
    effect: Effect[ViewIdT, CommandT]
    enabled: bool = True


Actions: TypeAlias = Mapping[ActionIdT, Action[ViewIdT, CommandT]]


def react(
    command: CommandT | None = None, navigate: Navigation[ViewIdT] | None = None
) -> Effect[ViewIdT, CommandT]:
    """Return the effect of an action that always causes the same reaction."""
    reaction = Reaction(command, navigate)
    return lambda _movement: reaction
