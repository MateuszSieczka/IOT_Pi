from abc import ABC, abstractmethod
from collections.abc import Iterable, Mapping
from typing import Final, Generic, TypeAlias

from pi_device.apps.base import APP_MENU_HINT, Hint, Hints
from pi_device.apps.views.action import ActionIdT, Actions, CommandT, Reaction
from pi_device.apps.views.navigation import ViewIdT
from pi_device.input_events import ButtonEvent, EncoderEvent, InputEvent
from pi_device.ui.icons import InlineIcon
from pi_device.ui.layout import Element
from shared.completeness import require_all
from shared.controls import GREEN_HINT_SLOTS, RED_HINT_SLOTS, MappingSlot

Controls: TypeAlias = Mapping[MappingSlot, ActionIdT]

_SLOT_ICONS: Final[Mapping[MappingSlot, InlineIcon]] = {
    MappingSlot.GREEN_SHORT: InlineIcon.PRESS,
    MappingSlot.GREEN_DOUBLE: InlineIcon.DOUBLE_PRESS,
    MappingSlot.GREEN_LONG: InlineIcon.HOLD,
    MappingSlot.RED_SHORT: InlineIcon.PRESS,
    MappingSlot.RED_DOUBLE: InlineIcon.DOUBLE_PRESS,
    MappingSlot.RED_LONG: InlineIcon.HOLD,
}


class View(ABC, Generic[ActionIdT, ViewIdT, CommandT]):
    """One screen of an app.

    compose() describes what it looks like and actions() what can be done in it at this moment.
    Neither knows the buttons: controls bind inputs to actions, and the hints on the screen come
    from the same bindings. Actions without an input are reachable from the action menu.
    """

    def __init__(self, action_ids: Iterable[ActionIdT], controls: Controls[ActionIdT]) -> None:
        self._action_ids = tuple(action_ids)
        self._controls = controls

    @abstractmethod
    def actions(self) -> Actions[ActionIdT, ViewIdT, CommandT]:
        """Return all actions of the view, also those disabled at the moment."""

    @abstractmethod
    def compose(self) -> Element: ...

    def on_open(self) -> None:
        """Prepare a newly opened view; not called when it is uncovered by going back."""

    def require_all_actions(self) -> None:
        """Raise if actions() lacks an action that the view was declared with."""
        require_all(self.actions(), self._action_ids, f"actions in {type(self).__name__}")

    def on_input(self, event: InputEvent) -> Reaction[ViewIdT, CommandT]:
        movement = 0
        slots: tuple[MappingSlot, ...] = ()
        match event:
            case ButtonEvent(button=button, gesture=gesture):
                slots = (MappingSlot.from_button(button, gesture),)
            case EncoderEvent(delta=movement):
                slots = MappingSlot.from_rotation(movement)
        action_id = self._bound_to(slots)
        return self.perform(action_id, movement) if action_id is not None else Reaction()

    def perform(self, action_id: ActionIdT, movement: int = 0) -> Reaction[ViewIdT, CommandT]:
        action = self.actions()[action_id]
        return action.effect(movement) if action.enabled else Reaction()

    def get_hints(self) -> Hints:
        return Hints(
            green=self._hint(GREEN_HINT_SLOTS), red=self._hint(RED_HINT_SLOTS) or APP_MENU_HINT
        )

    def input_of(self, action_id: ActionIdT) -> MappingSlot | None:
        """Return the input that performs the action directly, if there is one."""
        return next((slot for slot in MappingSlot if self._controls.get(slot) == action_id), None)

    def _hint(self, slots: Iterable[MappingSlot]) -> Hint | None:
        slot = next((slot for slot in slots if slot in self._controls), None)
        if slot is None:
            return None
        action = self.actions()[self._controls[slot]]
        return Hint(action.label, _SLOT_ICONS[slot]) if action.enabled else None

    def _bound_to(self, slots: Iterable[MappingSlot]) -> ActionIdT | None:
        return next((self._controls[slot] for slot in slots if slot in self._controls), None)
