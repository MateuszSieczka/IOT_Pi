from typing import Final, Never

from pi_device.apps.base import GizmoApp
from pi_device.apps.views import (
    Action,
    Actions,
    Controls,
    MenuAction,
    Reaction,
    RotaryAction,
    View,
)
from pi_device.ui.layout import Align, Carousel, Column, Element, Overflow, Text, Tile
from shared.controls import MappingSlot
from shared.protocol import AppMode

_CONTROLS: Final[Controls[MenuAction]] = {
    MappingSlot.ENCODER_ROTATE: MenuAction.SCROLL,
    MappingSlot.GREEN_SHORT: MenuAction.CONFIRM,
    MappingSlot.GREEN_LONG: MenuAction.CONFIRM,
    MappingSlot.GREEN_DOUBLE: MenuAction.CONFIRM,
    MappingSlot.RED_SHORT: MenuAction.CLOSE,
    MappingSlot.RED_LONG: MenuAction.CLOSE,
    MappingSlot.RED_DOUBLE: MenuAction.CLOSE,
}


class AppSwitcher(View[MenuAction, Never, AppMode]):
    """Menu of all apps, drawn over the active one; its command is the app to switch to."""

    def __init__(self, apps: tuple[GizmoApp, ...]) -> None:
        super().__init__(MenuAction, _CONTROLS)
        self._apps = apps
        self._open = False
        self._selected_index = 0
        self.require_all_actions()

    @property
    def is_open(self) -> bool:
        return self._open

    @property
    def selected_mode(self) -> AppMode:
        return self._apps[self._selected_index].mode

    def open(self, current_mode: AppMode) -> None:
        self._selected_index = [app.mode for app in self._apps].index(current_mode)
        self._open = True

    def actions(self) -> Actions[MenuAction, Never, AppMode]:
        return {
            MenuAction.CONFIRM: Action("OK", self._choose_selected),
            MenuAction.SCROLL: RotaryAction("Scroll", self._scroll),
            MenuAction.CLOSE: Action("Back", self._close),
        }

    def _choose_selected(self) -> Reaction[Never, AppMode]:
        self._open = False
        return Reaction(command=self.selected_mode)

    def _scroll(self, movement: int) -> Reaction[Never, AppMode]:
        """Move by one app, however fast the encoder turns, and go round at both ends."""
        step = (movement > 0) - (movement < 0)
        self._selected_index = (self._selected_index + step) % len(self._apps)
        return Reaction()

    def _close(self) -> Reaction[Never, AppMode]:
        self._open = False
        return Reaction()

    def compose(self) -> Element:
        tiles = tuple(Tile(app.icon, app.accent) for app in self._apps)
        name = Text(
            self._apps[self._selected_index].title, overflow=Overflow.SCROLL, align=Align.CENTER
        )
        return Column((Carousel(tiles, self._selected_index), name), top=0, bottom=2, margin=0)
