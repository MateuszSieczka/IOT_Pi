from abc import ABC, abstractmethod
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Generic, TypeAlias, TypeVar

from pi_device.apps.base import MENU_HINT, Hints
from pi_device.apps.views.navigation import Navigation, ViewIdT
from pi_device.input_events import ButtonEvent, EncoderEvent, InputEvent
from pi_device.ui.layout import Element
from shared.controls import GREEN_HINT_SLOTS, RED_HINT_SLOTS, MappingSlot

ActionT = TypeVar("ActionT", bound=StrEnum)
CommandT = TypeVar("CommandT")

Controls: TypeAlias = Mapping[MappingSlot, ActionT]


@dataclass(frozen=True, slots=True)
class Reaction(Generic[ViewIdT, CommandT]):
    """What the app should do after a view performed an action."""

    command: CommandT | None = None
    navigate: Navigation[ViewIdT] | None = None


class View(ABC, Generic[ActionT, ViewIdT, CommandT]):
    """One screen of an app.

    A view knows its actions but not the buttons: controls bind input slots to actions, and
    the on-screen hints come from the same bindings.
    """

    def __init__(self, controls: Controls[ActionT]) -> None:
        self._controls = controls

    @abstractmethod
    def perform(self, action: ActionT, delta: int) -> Reaction[ViewIdT, CommandT]:
        """Perform the action; delta is the encoder movement, 0 for buttons."""

    @abstractmethod
    def label(self, action: ActionT) -> str:
        """Return the short name of what the action would do right now."""

    @abstractmethod
    def compose(self) -> Element: ...

    def on_open(self) -> None:
        """Prepare a newly opened view; not called when it is uncovered by going back."""

    def on_input(self, event: InputEvent) -> Reaction[ViewIdT, CommandT]:
        delta = 0
        slots: tuple[MappingSlot, ...] = ()
        match event:
            case ButtonEvent(button=button, gesture=gesture):
                slots = (MappingSlot.from_button(button, gesture),)
            case EncoderEvent(delta=delta):
                slots = MappingSlot.from_rotation(delta)
        action = self._find_action(slots)
        return self.perform(action, delta) if action is not None else Reaction()

    def get_hints(self) -> Hints:
        green = self._find_action(GREEN_HINT_SLOTS)
        red = self._find_action(RED_HINT_SLOTS)
        return Hints(
            green=self.label(green) if green is not None else "",
            red=self.label(red) if red is not None else MENU_HINT,
        )

    def _find_action(self, slots: Iterable[MappingSlot]) -> ActionT | None:
        return next((self._controls[slot] for slot in slots if slot in self._controls), None)
