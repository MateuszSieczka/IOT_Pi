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


Effect: TypeAlias = Callable[[], Reaction[ViewIdT, CommandT]]
RotaryEffect: TypeAlias = Callable[[int], Reaction[ViewIdT, CommandT]]


@dataclass(frozen=True, slots=True)
class Action(Generic[ViewIdT, CommandT]):
    """Discrete action triggered by a button, directional turn, or the action menu.

    A disabled action is not possible at the moment: it has no hint, is missing from the action
    menu and does nothing.
    """

    label: str
    effect: Effect[ViewIdT, CommandT]
    enabled: bool = True


@dataclass(frozen=True, slots=True)
class RotaryAction(Generic[ViewIdT, CommandT]):
    """Continuous action driven by encoder steps; shown as a hint in the action menu."""

    label: str
    effect: RotaryEffect[ViewIdT, CommandT]
    enabled: bool = True


ViewAction: TypeAlias = Action[ViewIdT, CommandT] | RotaryAction[ViewIdT, CommandT]
Actions: TypeAlias = Mapping[ActionIdT, ViewAction[ViewIdT, CommandT]]


def react(
    command: CommandT | None = None, navigate: Navigation[ViewIdT] | None = None
) -> Effect[ViewIdT, CommandT]:
    """Return the effect of an action that always causes the same reaction."""
    reaction = Reaction(command, navigate)
    return lambda: reaction
