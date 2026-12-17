from collections.abc import Mapping
from enum import StrEnum
from typing import Any, Final

from pi_device.apps.views.navigation import ChooseApp, ViewIdT
from pi_device.apps.views.view import AvailableAction, CommandT, Controls, Reaction, View
from pi_device.ui.icons import InlineIcon
from pi_device.ui.layout import Element, ListBox, ListRow, Symbol
from pi_device.ui.selectable_list import SelectableList
from pi_device.ui.theme import COLOR_GREEN, COLOR_RED, COLOR_TEXT
from shared.controls import APP_MENU_SLOT, MappingSlot

# Opens the menu in every app made of views, so views cannot use this input themselves.
ACTION_MENU_SLOT: Final[MappingSlot] = MappingSlot.GREEN_LONG


class MenuAction(StrEnum):
    CONFIRM = "confirm"
    SCROLL = "scroll"
    CLOSE = "close"


_CONTROLS: Final[Controls[MenuAction]] = {
    MappingSlot.ENCODER_ROTATE: MenuAction.SCROLL,
    MappingSlot.GREEN_SHORT: MenuAction.CONFIRM,
    MappingSlot.GREEN_DOUBLE: MenuAction.CONFIRM,
    ACTION_MENU_SLOT: MenuAction.CLOSE,
    MappingSlot.RED_SHORT: MenuAction.CLOSE,
    MappingSlot.RED_DOUBLE: MenuAction.CLOSE,
}

# The color tells which button, the shape how: a dot is a press, a capsule is a hold.
_INPUT_SYMBOLS: Final[Mapping[MappingSlot, Symbol]] = {
    MappingSlot.GREEN_SHORT: Symbol(InlineIcon.PRESS, COLOR_GREEN),
    MappingSlot.GREEN_DOUBLE: Symbol(InlineIcon.DOUBLE_PRESS, COLOR_GREEN),
    MappingSlot.GREEN_LONG: Symbol(InlineIcon.HOLD, COLOR_GREEN),
    MappingSlot.RED_SHORT: Symbol(InlineIcon.PRESS, COLOR_RED),
    MappingSlot.RED_DOUBLE: Symbol(InlineIcon.DOUBLE_PRESS, COLOR_RED),
    MappingSlot.RED_LONG: Symbol(InlineIcon.HOLD, COLOR_RED),
    MappingSlot.ENCODER_ROTATE: Symbol(InlineIcon.TURN, COLOR_TEXT),
    MappingSlot.ENCODER_ROTATE_CW: Symbol(InlineIcon.TURN_RIGHT, COLOR_TEXT),
    MappingSlot.ENCODER_ROTATE_CCW: Symbol(InlineIcon.TURN_LEFT, COLOR_TEXT),
}


class SystemAction(StrEnum):
    CHOOSE_APP = "choose_app"


_CHOOSE_APP: Final[AvailableAction[SystemAction]] = AvailableAction(
    SystemAction.CHOOSE_APP, "Apps", APP_MENU_SLOT
)


class ActionMenu(View[MenuAction, ViewIdT, CommandT]):
    """List of everything that can be done in a view, with the input that does it directly."""

    def __init__(self) -> None:
        super().__init__(MenuAction, _CONTROLS)
        self._view: View[Any, ViewIdT, CommandT] | None = None
        self._items: SelectableList[AvailableAction[Any]] = SelectableList(
            key=lambda item: item.action
        )

    @property
    def is_open(self) -> bool:
        return self._view is not None

    def open(self, view: View[Any, ViewIdT, CommandT]) -> None:
        self._view = view
        self._list_actions(view)
        self._items.select_top()

    def close(self) -> None:
        self._view = None

    def _list_actions(self, view: View[Any, ViewIdT, CommandT]) -> None:
        self._items.replace_items((*view.available_actions(), _CHOOSE_APP))

    def perform(self, action: MenuAction, delta: int) -> Reaction[ViewIdT, CommandT]:
        match action:
            case MenuAction.CONFIRM:
                return self._perform_selected()
            case MenuAction.SCROLL:
                self._items.move(delta)
            case MenuAction.CLOSE:
                self.close()
        return Reaction()

    def _perform_selected(self) -> Reaction[ViewIdT, CommandT]:
        view, selected = self._view, self._items.selected
        self.close()
        if view is None or selected is None:
            return Reaction()
        if selected.action is SystemAction.CHOOSE_APP:
            return Reaction(navigate=ChooseApp())
        return view.perform(selected.action, 0)

    def label(self, action: MenuAction) -> str:
        match action:
            case MenuAction.CONFIRM:
                return "OK"
            case MenuAction.SCROLL:
                return "Scroll"
            case MenuAction.CLOSE:
                return "Back"

    def compose(self) -> Element:
        if self._view is not None:
            # The view may have changed meanwhile, e.g. Pause became Play.
            self._list_actions(self._view)
        return ListBox(
            title="Actions",
            rows=tuple(
                ListRow(item.label, symbol=_INPUT_SYMBOLS[item.slot] if item.slot else None)
                for item in self._items.items
            ),
            selected_index=self._items.selected_index,
        )
