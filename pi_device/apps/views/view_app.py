from abc import abstractmethod
from collections.abc import Mapping
from typing import Any, Generic

from pi_device.apps.base import AppContext, GizmoApp, Hints
from pi_device.apps.views.action import CommandT, Reaction
from pi_device.apps.views.action_menu import ACTION_MENU_SLOT, ActionMenu
from pi_device.apps.views.navigation import Back, ChooseApp, GoHome, Navigator, Open, ViewIdT
from pi_device.apps.views.view import View
from pi_device.input_events import ButtonEvent, InputEvent
from pi_device.ui.layout import Element
from shared.controls import MappingSlot


class ViewApp(GizmoApp, Generic[ViewIdT, CommandT]):
    """App made of several views, showing one at a time or the menu of its actions."""

    def __init__(
        self, views: Mapping[ViewIdT, View[Any, ViewIdT, CommandT]], home: ViewIdT
    ) -> None:
        self._views = views
        self._menu: ActionMenu[ViewIdT, CommandT] = ActionMenu()
        # The menu describes one view, so it must not stay above another.
        self._navigator = Navigator(home, on_change=self._menu.close)
        for view in (*views.values(), self._menu):
            view.require_all_actions()

    @abstractmethod
    def send(self, command: CommandT, ctx: AppContext) -> None:
        """Carry out a command requested by an action."""

    @property
    def current_view(self) -> ViewIdT:
        return self._navigator.current

    def open_view(self, view: ViewIdT) -> None:
        if self._navigator.open(view):
            self._views[view].on_open()

    @property
    def _visible(self) -> View[Any, ViewIdT, CommandT]:
        return self._menu if self._menu.is_open else self._views[self.current_view]

    def on_enter(self, ctx: AppContext) -> None:
        self._menu.close()
        self._navigator.go_home()

    def on_input(self, event: InputEvent, ctx: AppContext) -> None:
        if _opens_menu(event) and not self._menu.is_open:
            self._menu.open(self._views[self.current_view])
        else:
            self._react(self._visible.on_input(event), ctx)
        ctx.request_redraw()

    def _react(self, reaction: Reaction[ViewIdT, CommandT], ctx: AppContext) -> None:
        match reaction.navigate:
            case Open(view=view):
                self.open_view(view)
            case Back():
                self._navigator.back()
            case GoHome():
                self._navigator.go_home()
            case ChooseApp():
                ctx.open_app_menu()
        if reaction.command is not None:
            self.send(reaction.command, ctx)

    def compose(self, ctx: AppContext) -> Element:
        return self._visible.compose()

    def get_hints(self, ctx: AppContext) -> Hints:
        return self._visible.get_hints()


def _opens_menu(event: InputEvent) -> bool:
    return (
        isinstance(event, ButtonEvent)
        and MappingSlot.from_button(event.button, event.gesture) == ACTION_MENU_SLOT
    )
