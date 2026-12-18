from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Final, Generic

from pi_device.apps.base import INPUT_SYMBOLS
from pi_device.apps.views.action import (
    Action,
    ActionIdT,
    Actions,
    CommandT,
    Reaction,
    RotaryAction,
)
from pi_device.apps.views.menu import MenuAction
from pi_device.apps.views.navigation import ChooseApp, ViewIdT
from pi_device.apps.views.view import Controls, View
from pi_device.ui.layout import Element, ListBox, ListRow
from pi_device.ui.selectable_list import SelectableList
from shared.controls import APP_MENU_SLOT, MappingSlot

# Opens the menu in every app made of views, so views cannot use this input themselves.
ACTION_MENU_SLOT: Final[MappingSlot] = MappingSlot.GREEN_LONG


_CONTROLS: Final[Controls[MenuAction]] = {
    MappingSlot.ENCODER_ROTATE: MenuAction.SCROLL,
    MappingSlot.GREEN_SHORT: MenuAction.CONFIRM,
    MappingSlot.GREEN_DOUBLE: MenuAction.CONFIRM,
    ACTION_MENU_SLOT: MenuAction.CLOSE,
    MappingSlot.RED_SHORT: MenuAction.CLOSE,
    MappingSlot.RED_DOUBLE: MenuAction.CLOSE,
}


class SystemAction(StrEnum):
    CHOOSE_APP = "choose_app"


@dataclass(frozen=True, slots=True)
class _MenuItem(Generic[ActionIdT]):
    action_id: ActionIdT | SystemAction
    label: str
    slot: MappingSlot | None


class ActionMenu(View[MenuAction, ViewIdT, CommandT]):
    """List of everything that can be done in a view, with the input that does it directly."""

    def __init__(self) -> None:
        super().__init__(MenuAction, _CONTROLS)
        self._view: View[Any, ViewIdT, CommandT] | None = None
        self._items: SelectableList[_MenuItem[Any]] = SelectableList(
            key=lambda item: item.action_id
        )

    @property
    def is_open(self) -> bool:
        return self._view is not None

    def open(self, view: View[Any, ViewIdT, CommandT]) -> None:
        self._view = view
        self._items.replace_items(_list_items(view))
        self._items.select_top()

    def close(self) -> None:
        self._view = None

    def actions(self) -> Actions[MenuAction, ViewIdT, CommandT]:
        return {
            MenuAction.CONFIRM: Action("OK", self._perform_selected),
            MenuAction.SCROLL: RotaryAction("Scroll", self._scroll),
            MenuAction.CLOSE: Action("Back", self._close),
        }

    def _perform_selected(self) -> Reaction[ViewIdT, CommandT]:
        view, selected = self._view, self._items.selected
        self.close()
        if selected.action_id is SystemAction.CHOOSE_APP:
            return Reaction(navigate=ChooseApp())
        return view.perform(selected.action_id) if view is not None else Reaction()

    def _scroll(self, movement: int) -> Reaction[ViewIdT, CommandT]:
        self._items.move(movement)
        return Reaction()

    def _close(self) -> Reaction[ViewIdT, CommandT]:
        self.close()
        return Reaction()

    def compose(self) -> Element:
        if self._view is not None:
            # The view may have changed meanwhile, e.g. Pause became Play.
            self._items.replace_items(_list_items(self._view))
        return ListBox(
            title="Actions",
            rows=tuple(
                ListRow(item.label, symbol=INPUT_SYMBOLS[item.slot] if item.slot else None)
                for item in self._items.items
            ),
            selected_index=self._items.selected_index,
        )


def _list_items(view: View[ActionIdT, Any, Any]) -> tuple[_MenuItem[ActionIdT], ...]:
    """Return what is possible in the order of inputs, then without an input, then the apps."""
    slots = tuple(MappingSlot)
    own = [
        _MenuItem(action_id, action.label, view.input_of(action_id))
        for action_id, action in view.actions().items()
        if action.enabled
    ]
    own.sort(key=lambda item: slots.index(item.slot) if item.slot is not None else len(slots))
    return (*own, _MenuItem(SystemAction.CHOOSE_APP, "Apps", APP_MENU_SLOT))
